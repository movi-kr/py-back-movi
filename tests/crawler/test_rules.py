"""판매 종료 판정과 실행 상태 규칙."""

from app.crawler.runner import decide_status, list_dropped
from app.crawler.store import missing_transition


def test_missing_once_stays_on_sale():
    assert missing_transition(0) == (1, "ON_SALE")


def test_missing_twice_becomes_sold():
    assert missing_transition(1) == (2, "SOLD")
    assert missing_transition(5) == (6, "SOLD")


def test_status_partial_when_cut_by_max_pages():
    assert decide_status(reached_end=False, failed_reason=None) == "partial"


def test_status_success_only_when_list_reached_end():
    assert decide_status(reached_end=True, failed_reason=None) == "success"


def test_status_failed_wins():
    assert decide_status(reached_end=True, failed_reason="blocked: HTTP 403") == "failed"


def test_list_drop_over_50_percent():
    assert list_dropped(49, 100) is True
    assert list_dropped(50, 100) is False
    assert list_dropped(10, None) is False  # 직전 성공 실행 없음
