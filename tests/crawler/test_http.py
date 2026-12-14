"""요청 규칙: 차단 즉시 중단, 5xx 재시도 간격, 금지 경로, 요청 상한.

MockTransport로 네트워크 없이 검증한다.
"""

import httpx2 as httpx
import pytest

from app.crawler.base import CrawlBlockedError, FetchFailedError
from app.crawler.http import PoliteClient, RequestBudgetExceededError, find_captcha_marker
from app.crawler.kbchachacha import DISALLOWED


def make(handler, *, max_requests=None):
    sleeps: list[float] = []
    client = PoliteClient(
        base_url="https://example.test",
        referer="https://example.test/",
        disallowed_prefixes=DISALLOWED,
        max_requests=max_requests,
        sleep=sleeps.append,
        transport=httpx.MockTransport(handler),
    )
    return client, sleeps


@pytest.mark.parametrize("status", [403, 429])
def test_block_status_stops_immediately(status):
    calls = []
    client, sleeps = make(lambda r: calls.append(r) or httpx.Response(status))
    with pytest.raises(CrawlBlockedError):
        client.get_text("/public/search/list.empty")
    assert len(calls) == 1 and sleeps == []


def test_captcha_page_stops_and_reports_marker():
    body = "<html><head><title>보안 확인</title></head><div class='g-recaptcha'></div></html>"
    client, _ = make(lambda r: httpx.Response(200, text=body))
    with pytest.raises(CrawlBlockedError, match="표시어 'captcha'.*제목 '보안 확인'"):
        client.get_text("/x")


@pytest.mark.parametrize(
    "name", ["list-1.html", "detail-29044297.html", "detail-29001610.html", "detail-28863475.html"]
)
def test_normal_pages_are_not_captcha(fixture_text, name):
    assert find_captcha_marker(fixture_text(name)) is None


def test_5xx_retries_30s_2m_5m_then_fails():
    calls = []
    client, sleeps = make(lambda r: calls.append(r) or httpx.Response(503))
    with pytest.raises(FetchFailedError):
        client.get_text("/x")
    assert len(calls) == 4
    retry_waits = [s for s in sleeps if s >= 30]
    assert retry_waits == [30.0, 120.0, 300.0]


def test_5xx_then_success():
    responses = iter([httpx.Response(502), httpx.Response(200, text="ok")])
    client, _ = make(lambda r: next(responses))
    assert client.get_text("/x") == "ok"


def test_interval_between_requests_is_1_5_to_3_seconds():
    client, sleeps = make(lambda r: httpx.Response(200, text="ok"))
    for _ in range(5):
        client.get_text("/x")
    assert len(sleeps) == 4 and all(1.5 <= s <= 3.0 for s in sleeps)


def test_headers():
    seen = {}
    client, _ = make(lambda r: seen.update(r.headers) or httpx.Response(200, text="ok"))
    client.get_text("/x")
    assert seen["referer"] == "https://example.test/"
    assert "Mozilla/5.0" in seen["user-agent"]


@pytest.mark.parametrize("path", DISALLOWED)
def test_disallowed_paths_are_never_requested(path):
    calls = []
    client, _ = make(lambda r: calls.append(r) or httpx.Response(200, text="ok"))
    with pytest.raises(ValueError):
        client.get_text(path + "anything")
    assert calls == []


def test_request_budget():
    calls = []
    client, _ = make(lambda r: calls.append(r) or httpx.Response(200, text="ok"), max_requests=2)
    client.get_text("/a")
    client.get_text("/b")
    with pytest.raises(RequestBudgetExceededError):
        client.get_text("/c")
    assert len(calls) == 2
