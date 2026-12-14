"""수집 결과 DB 반영 (movi_ingestion 권한: 테이블 생성 없음, DELETE는 하위 항목 교체에만).

D05 "처리 순서"와 "값 변환"의 DB 쪽 규칙을 담당한다.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Connection, bindparam, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.crawler.base import Detail, ListItem
from app.crawler.normalize import parse_model_year, split_model
from app.db.tables import (
    crawl_run,
    inspection_panel,
    listing,
    listing_inspection,
    listing_option,
    listing_photo,
    listing_price_history,
    listing_raw,
    model_alias,
    option_alias,
    unmapped_option,
)


@dataclass
class RunCounters:
    list_count: int = 0
    detail_count: int = 0
    new_count: int = 0
    sold_count: int = 0
    error_count: int = 0
    null_price_keys: list[str] = field(default_factory=list)


def start_run(conn: Connection, source: str, now: datetime) -> int:
    return conn.execute(
        insert(crawl_run)
        .values(source=source, started_at=now, status="running")
        .returning(crawl_run.c.id)
    ).scalar_one()


def finish_run(
    conn: Connection, run_id: int, status: str, c: RunCounters, now: datetime, reason: str | None
) -> None:
    conn.execute(
        update(crawl_run)
        .where(crawl_run.c.id == run_id)
        .values(
            finished_at=now,
            status=status,
            list_count=c.list_count,
            detail_count=c.detail_count,
            new_count=c.new_count,
            sold_count=c.sold_count,
            error_count=c.error_count,
            stop_reason=reason,
        )
    )


def last_success_list_count(conn: Connection, source: str) -> int | None:
    return conn.execute(
        select(crawl_run.c.list_count)
        .where(crawl_run.c.source == source, crawl_run.c.status == "success")
        .order_by(crawl_run.c.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _model_id(conn: Connection, source: str, maker: str, model: str) -> int | None:
    return conn.execute(
        select(model_alias.c.model_id).where(
            model_alias.c.source == source, model_alias.c.source_name == f"{maker} {model}"
        )
    ).scalar_one_or_none()


def _save_raw(conn: Connection, source: str, key: str, kind: str, html: str, now: datetime) -> None:
    stmt = pg_insert(listing_raw).values(
        source=source, source_key=key, kind=kind, payload={"html": html}, fetched_at=now
    )
    conn.execute(
        stmt.on_conflict_do_update(
            index_elements=[listing_raw.c.source, listing_raw.c.source_key, listing_raw.c.kind],
            set_={"payload": stmt.excluded.payload, "fetched_at": stmt.excluded.fetched_at},
        )
    )


def _apply_price(
    conn: Connection, row: dict, new_price: int | None, now: datetime
) -> dict[str, object]:
    """가격이 바뀌면 이력을 남기고 version+1. 저장된 확인 시각보다 이른 값은 반영하지 않는다."""
    checked = row["source_checked_at"]
    if checked is not None and now < checked:
        return {}
    if row["price_won"] == new_price:
        return {}
    conn.execute(
        insert(listing_price_history).values(
            listing_id=row["id"], price_won=new_price, checked_at=now
        )
    )
    return {"price_won": new_price, "version": row["version"] + 1}


def upsert_list_items(
    conn: Connection, source: str, items: Iterable[ListItem], now: datetime, c: RunCounters
) -> set[str]:
    """목록 카드를 listing에 upsert하고 카드 HTML을 listing_raw(LIST)에 저장한다.

    반환: 가격이 바뀐 매물 키 (상세 재수집 대상)
    """
    items = list(items)
    keys = [i.source_key for i in items]
    existing = {
        r["source_key"]: r
        for r in conn.execute(
            select(
                listing.c.id,
                listing.c.source_key,
                listing.c.price_won,
                listing.c.version,
                listing.c.source_checked_at,
                listing.c.detail_fetched_at,
            ).where(listing.c.source == source, listing.c.source_key.in_(keys))
        ).mappings()
    }
    price_changed: set[str] = set()
    for item in items:
        maker, model, trim = split_model(item.title, None)
        if item.price_won is None:
            c.null_price_keys.append(item.source_key)
        row = existing.get(item.source_key)
        common = {
            "source_url": item.source_url,
            "mileage_km": item.mileage_km,
            "thumbnail_url": item.thumbnail_url,
            "sale_status": "ON_SALE",
            "missing_count": 0,
            "updated_at": now,
        }
        if row is None:
            listing_id = conn.execute(
                insert(listing)
                .values(
                    source=source,
                    source_key=item.source_key,
                    manufacturer=maker,
                    model_name=model,
                    trim_name=trim,
                    model_id=_model_id(conn, source, maker, model),
                    model_year=parse_model_year(item.year_text),
                    price_won=item.price_won,
                    source_checked_at=now,
                    created_at=now,
                    **common,
                )
                .returning(listing.c.id)
            ).scalar_one()
            conn.execute(
                insert(listing_price_history).values(
                    listing_id=listing_id, price_won=item.price_won, checked_at=now
                )
            )
            c.new_count += 1
        else:
            values: dict[str, object] = dict(common)
            if row["detail_fetched_at"] is None:  # 상세의 값이 있으면 목록 값으로 덮지 않는다
                values.update(
                    manufacturer=maker,
                    model_name=model,
                    trim_name=trim,
                    model_year=parse_model_year(item.year_text),
                )
            price_values = _apply_price(conn, dict(row), item.price_won, now)
            if price_values:
                price_changed.add(item.source_key)
            values.update(price_values)
            if row["source_checked_at"] is None or now >= row["source_checked_at"]:
                values["source_checked_at"] = now
            conn.execute(update(listing).where(listing.c.id == row["id"]).values(**values))
        _save_raw(conn, source, item.source_key, "LIST", item.card_html, now)
    return price_changed


def select_detail_targets(
    conn: Connection, source: str, price_changed: set[str], limit: int
) -> list[str]:
    """상세 대상: detail_fetched_at이 없거나 가격이 바뀐 매물, 오래된 순으로 limit개."""
    if limit <= 0:
        return []
    cond = listing.c.detail_fetched_at.is_(None)
    if price_changed:
        cond = or_(cond, listing.c.source_key.in_(sorted(price_changed)))
    rows = conn.execute(
        select(listing.c.source_key)
        .where(listing.c.source == source, listing.c.sale_status != "SOLD", cond)
        .order_by(
            func.coalesce(listing.c.detail_fetched_at, listing.c.created_at).asc(),
            listing.c.id.asc(),
        )
        .limit(limit)
    )
    return [r[0] for r in rows]


def apply_detail(
    conn: Connection, source: str, d: Detail, now: datetime, c: RunCounters
) -> dict[str, int]:
    """상세 결과 반영: listing 갱신, 옵션·사진·점검 하위 테이블 통째로 교체, 원본 저장."""
    row = (
        conn.execute(
            select(
                listing.c.id,
                listing.c.price_won,
                listing.c.version,
                listing.c.source_checked_at,
            ).where(listing.c.source == source, listing.c.source_key == d.source_key)
        )
        .mappings()
        .one()
    )
    lid = row["id"]
    values: dict[str, object] = {
        "manufacturer": d.manufacturer,
        "model_name": d.model_name,
        "trim_name": d.trim_name,
        "model_id": _model_id(conn, source, d.manufacturer or "", d.model_name or ""),
        "model_year": d.model_year,
        "mileage_km": d.mileage_km,
        "fuel": d.fuel,
        "transmission": d.transmission,
        "color": d.color,
        "detail_fetched_at": now,
        "refresh_failed": False,
        "updated_at": now,
    }
    values.update(_apply_price(conn, dict(row), d.price_won, now))
    if d.price_won is None:
        c.null_price_keys.append(d.source_key)
    conn.execute(update(listing).where(listing.c.id == lid).values(**values))

    # 옵션: option_alias로 매핑, 없으면 unmapped_option에 누적
    aliases = dict(
        conn.execute(
            select(option_alias.c.source_name, option_alias.c.option_id).where(
                option_alias.c.source == source
            )
        ).all()
    )
    option_ids = sorted({aliases[n] for n in d.options if n in aliases})
    unmapped = [n for n in d.options if n not in aliases]
    conn.execute(listing_option.delete().where(listing_option.c.listing_id == lid))
    if option_ids:
        conn.execute(
            insert(listing_option), [{"listing_id": lid, "option_id": o} for o in option_ids]
        )
    for name in unmapped:
        stmt = pg_insert(unmapped_option).values(
            source=source, source_name=name[:100], seen_count=1, first_seen=now
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[unmapped_option.c.source, unmapped_option.c.source_name],
                set_={"seen_count": unmapped_option.c.seen_count + 1},
            )
        )

    conn.execute(listing_photo.delete().where(listing_photo.c.listing_id == lid))
    if d.photos:
        conn.execute(
            insert(listing_photo),
            [
                {"listing_id": lid, "url": p.url, "kind": p.kind, "sort_order": p.sort_order}
                for p in d.photos
            ],
        )

    insp = d.inspection
    stmt = pg_insert(listing_inspection).values(
        listing_id=lid,
        frame_status=insp.frame_status,
        accident_count=insp.accident_count,
        my_damage_count=insp.my_damage_count,
        other_damage_count=insp.other_damage_count,
        inspected_at=insp.inspected_at,
    )
    conn.execute(
        stmt.on_conflict_do_update(
            index_elements=[listing_inspection.c.listing_id],
            set_={
                k: stmt.excluded[k]
                for k in (
                    "frame_status",
                    "accident_count",
                    "my_damage_count",
                    "other_damage_count",
                    "inspected_at",
                )
            },
        )
    )
    conn.execute(inspection_panel.delete().where(inspection_panel.c.listing_id == lid))

    _save_raw(conn, source, d.source_key, "DETAIL", d.html, now)
    return {"options": len(option_ids), "unmapped": len(unmapped), "photos": len(d.photos)}


def mark_detail_failed(conn: Connection, source: str, key: str, now: datetime) -> None:
    conn.execute(
        update(listing)
        .where(listing.c.source == source, listing.c.source_key == key)
        .values(refresh_failed=True, updated_at=now)
    )


SOLD_THRESHOLD = 2


def missing_transition(missing_count: int) -> tuple[int, str]:
    """목록에 보이지 않은 매물의 다음 상태: 연속 누락 횟수 +1, 2 이상이면 SOLD."""
    n = missing_count + 1
    return n, ("SOLD" if n >= SOLD_THRESHOLD else "ON_SALE")


def apply_missing(conn: Connection, source: str, seen: set[str], now: datetime) -> int:
    """목록을 끝까지 돈 success 실행에서만 호출한다. 반환: 이번에 SOLD가 된 건수.

    다시 보인 매물은 upsert_list_items에서 missing_count=0, ON_SALE로 되돌린다.
    """
    rows = conn.execute(
        select(listing.c.id, listing.c.source_key, listing.c.missing_count).where(
            listing.c.source == source, listing.c.sale_status != "SOLD"
        )
    ).all()
    params = []
    sold = 0
    for lid, key, missing in rows:
        if key in seen:
            continue
        n, status = missing_transition(missing)
        sold += status == "SOLD"
        params.append({"b_id": lid, "b_missing": n, "b_status": status})
    if params:
        conn.execute(
            update(listing)
            .where(listing.c.id == bindparam("b_id"))
            .values(
                missing_count=bindparam("b_missing"),
                sale_status=bindparam("b_status"),
                updated_at=now,
            ),
            params,
        )
    return sold
