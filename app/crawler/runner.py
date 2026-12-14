"""수집 1회 실행 (D05 "처리 순서").

1. crawl_run에 running 행을 만든다.
2. 목록: 페이지마다 카드를 파싱해 listing에 upsert, 카드 HTML은 listing_raw(LIST)에 저장.
   새 매물 키가 하나도 없는 페이지가 나오면 목록 끝으로 보고 멈춘다.
3. 상세 대상: detail_fetched_at이 없거나 가격이 바뀐 매물을 오래된 순으로 max_details만큼.
4. 상세: 옵션·사진·차량 상태를 하위 테이블에 통째로 교체, 상세 HTML은 listing_raw(DETAIL).
5. 판매 종료: 목록을 끝까지 돈 success 실행에서만 판정. max_pages로 자른 실행은 partial.
6. crawl_run에 건수와 상태를 기록한다.

403·429·캡차는 즉시 중단(failed). 구조 변경(키·차명·가격 누락, 목록 건수 50% 넘게 감소)도 failed.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Engine

from app.crawler import store
from app.crawler.base import (
    CrawlBlockedError,
    FetchFailedError,
    SiteCrawler,
    StructureChangedError,
)
from app.crawler.http import RequestBudgetExceededError

logger = logging.getLogger("app.crawler")

DROP_THRESHOLD = 0.5


@dataclass(frozen=True)
class RunResult:
    run_id: int
    status: str
    stop_reason: str | None
    counters: store.RunCounters
    pages_fetched: int
    details_requested: int


def decide_status(*, reached_end: bool, failed_reason: str | None) -> str:
    if failed_reason:
        return "failed"
    return "success" if reached_end else "partial"


def list_dropped(current: int, previous_success: int | None) -> bool:
    """직전 성공 실행보다 목록 건수가 50% 넘게 줄었는지."""
    return bool(previous_success) and current < previous_success * (1 - DROP_THRESHOLD)


def run_once(
    engine: Engine,
    crawler: SiteCrawler,
    *,
    max_pages: int | None,
    max_details: int,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> RunResult:
    source = crawler.source
    c = store.RunCounters()
    with engine.begin() as conn:
        run_id = store.start_run(conn, source, clock())
        previous = store.last_success_list_count(conn, source)
    logger.info(
        "run started",
        extra={
            "event": "run_started",
            "run_id": run_id,
            "source": source,
            "max_pages": max_pages,
            "max_details": max_details,
        },
    )

    seen: set[str] = set()
    price_changed: set[str] = set()
    reached_end = False
    failed: str | None = None
    stopped_note: str | None = None
    pages = 0
    details_requested = 0

    # 2. 목록
    page = 1
    try:
        while max_pages is None or page <= max_pages:
            lp = crawler.fetch_list(page)
            pages += 1
            new_keys = [i for i in lp.items if i.source_key not in seen]
            if not new_keys:
                if page == 1:
                    raise StructureChangedError("1페이지에 매물 카드가 없음")
                reached_end = True
                break
            with engine.begin() as conn:
                price_changed |= store.upsert_list_items(conn, source, new_keys, clock(), c)
            seen.update(i.source_key for i in new_keys)
            c.list_count = len(seen)
            logger.info(
                "list page",
                extra={
                    "event": "list_page",
                    "run_id": run_id,
                    "page": page,
                    "cards": lp.raw_card_count,
                    "unique_new": len(new_keys),
                },
            )
            page += 1
        if reached_end and list_dropped(len(seen), previous):
            raise StructureChangedError(
                f"목록 건수 {len(seen)}건이 직전 성공 실행 {previous}건보다 50% 넘게 감소"
            )
    except CrawlBlockedError as exc:
        failed = f"blocked: {exc}"
    except StructureChangedError as exc:
        failed = f"structure: {exc}"
    except (FetchFailedError, RequestBudgetExceededError) as exc:
        failed = f"list fetch: {exc}"
    except Exception as exc:  # DB 오류 등: crawl_run을 failed로 닫고 종료
        logger.exception("list error", extra={"event": "error", "run_id": run_id})
        failed = f"error: {type(exc).__name__}"

    # 3~4. 상세
    if failed is None:
        with engine.begin() as conn:
            targets = store.select_detail_targets(conn, source, price_changed, max_details)
        for key in targets:
            details_requested += 1
            try:
                detail = crawler.fetch_detail(key)
            except CrawlBlockedError as exc:
                failed = f"blocked: {exc}"
                break
            except StructureChangedError as exc:
                failed = f"structure: {exc}"
                break
            except RequestBudgetExceededError as exc:
                stopped_note = f"request budget: {exc}"
                break
            except FetchFailedError as exc:
                c.error_count += 1
                with engine.begin() as conn:
                    store.mark_detail_failed(conn, source, key, clock())
                logger.warning(
                    "detail failed",
                    extra={
                        "event": "detail_failed",
                        "run_id": run_id,
                        "source_key": key,
                        "reason": str(exc),
                    },
                )
                continue
            try:
                with engine.begin() as conn:
                    stats = store.apply_detail(conn, source, detail, clock(), c)
            except Exception as exc:
                logger.exception(
                    "detail store error",
                    extra={"event": "error", "run_id": run_id, "source_key": key},
                )
                failed = f"error: {type(exc).__name__} (source_key={key})"
                break
            c.detail_count += 1
            logger.info(
                "detail",
                extra={
                    "event": "detail",
                    "run_id": run_id,
                    "source_key": key,
                    **stats,
                    "notes": detail.notes or None,
                },
            )

    # 5. 판매 종료 판정 (목록을 끝까지 돈 success 실행에서만)
    status = decide_status(reached_end=reached_end, failed_reason=failed)
    if status == "success":
        with engine.begin() as conn:
            c.sold_count = store.apply_missing(conn, source, seen, clock())

    reason = (
        failed or stopped_note or (None if reached_end else f"max_pages={max_pages}로 목록을 자름")
    )
    with engine.begin() as conn:
        store.finish_run(conn, run_id, status, c, clock(), reason)
    logger.info(
        "run finished",
        extra={
            "event": "run_finished",
            "run_id": run_id,
            "status": status,
            "stop_reason": reason,
            "list_count": c.list_count,
            "detail_count": c.detail_count,
            "new_count": c.new_count,
            "sold_count": c.sold_count,
            "error_count": c.error_count,
            "null_price": len(set(c.null_price_keys)),
            "pages": pages,
            "details_requested": details_requested,
        },
    )
    return RunResult(run_id, status, reason, c, pages, details_requested)
