"""요청 규칙 (D05 "요청 규칙").

- 간격 1.5~3초 무작위, 동시 요청 1개 (이 클라이언트는 동기 단일 연결로만 요청)
- 403·429·캡차 화면: 즉시 CrawlBlockedError. 우회하지 않는다.
- 5xx·시간 초과: 30초, 2분, 5분 간격으로 최대 3번 재시도 후 FetchFailedError
- 금지 경로(robots.txt)는 요청하지 않는다.
- 요청 수 상한(max_requests)을 넘는 요청은 보내지 않는다.
"""

import logging
import random
import re
import time
from collections.abc import Callable, Sequence

import httpx2 as httpx

from app.crawler.base import CrawlBlockedError, FetchFailedError

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0 Safari/537.36"
)
RETRY_DELAYS = (30.0, 120.0, 300.0)
CAPTCHA_MARKERS = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "자동입력 방지",
    "보안문자",
    "비정상적인 접근",
)


TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)


def find_captcha_marker(text: str) -> str | None:
    """차단·캡차 화면 표시어. 정상 목록·상세 페이지에는 이 단어들이 없다(2026-12-15 확인)."""
    lowered = text[:200_000].lower()
    return next((m for m in CAPTCHA_MARKERS if m in lowered), None)


def page_title(text: str) -> str:
    m = TITLE_RE.search(text[:50_000])
    return " ".join(m.group(1).split())[:80] if m else ""


class RequestBudgetExceededError(Exception):
    """설정한 요청 수 상한을 넘으려 할 때. 요청은 보내지 않는다."""


class PoliteClient:
    def __init__(
        self,
        *,
        base_url: str,
        referer: str,
        disallowed_prefixes: Sequence[str] = (),
        min_delay: float = 1.5,
        max_delay: float = 3.0,
        retry_delays: Sequence[float] = RETRY_DELAYS,
        timeout: float = 20.0,
        max_requests: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            headers={"User-Agent": USER_AGENT, "Referer": referer},
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
        )
        self._disallowed = tuple(disallowed_prefixes)
        self._min_delay, self._max_delay = min_delay, max_delay
        self._retry_delays = tuple(retry_delays)
        self._sleep = sleep
        self._max_requests = max_requests
        self.request_count = 0
        self._last_request_at: float | None = None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _wait_turn(self) -> None:
        if self._last_request_at is not None:
            self._sleep(random.uniform(self._min_delay, self._max_delay))

    def get_text(self, path: str, *, params: dict[str, str | int] | None = None) -> str:
        if any(path.startswith(prefix) for prefix in self._disallowed):
            raise ValueError(f"robots.txt 금지 경로는 요청하지 않습니다: {path}")
        attempts = len(self._retry_delays) + 1
        for attempt in range(attempts):
            if self._max_requests is not None and self.request_count >= self._max_requests:
                raise RequestBudgetExceededError(f"요청 상한 {self._max_requests}회에 도달")
            self._wait_turn()
            self.request_count += 1
            self._last_request_at = time.monotonic()
            try:
                response = self._client.get(path, params=params)
            except httpx.TimeoutException as exc:
                reason = f"timeout: {type(exc).__name__}"
            else:
                status = response.status_code
                if status in (403, 429):
                    raise CrawlBlockedError(f"HTTP {status} {path}")
                if 300 <= status < 400:
                    # 판매 종료 매물 등. 차단 신호가 아니므로 해당 요청만 실패 처리
                    raise FetchFailedError(f"리다이렉트 HTTP {status} {path}")
                if status >= 500:
                    reason = f"HTTP {status}"
                elif status != 200:
                    raise FetchFailedError(f"HTTP {status} {path}")
                else:
                    text = response.text
                    marker = find_captcha_marker(text)
                    if marker:
                        raise CrawlBlockedError(
                            f"캡차 화면으로 보임 {path} "
                            f"(표시어 {marker!r}, 제목 {page_title(text)!r}, {len(text)}자)"
                        )
                    return text
            if attempt < attempts - 1:
                delay = self._retry_delays[attempt]
                logger.warning(
                    "retry",
                    extra={"event": "retry", "path": path, "reason": reason, "wait_s": delay},
                )
                self._sleep(delay)
        raise FetchFailedError(f"{reason} {path} (재시도 {len(self._retry_delays)}회 후)")
