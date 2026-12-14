"""저장한 HTML로 수집 실행을 두 번 재생해 DB 반영(멱등성·하위 테이블 교체)을 검증한다.

네트워크를 쓰지 않는다. 대상 DB는 MOVI_DB_TEST_URL(예: postgresql+psycopg://movi_ingestion:...@host/movi)
로 지정하며, initdb와 main-back Flyway(V1~V4)를 적용한 임시 DB여야 한다. 공유 DB에서 실행하지 않는다.
"""

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.crawler.base import FetchFailedError
from app.crawler.kbchachacha import parse_detail, parse_list
from app.crawler.runner import run_once

pytestmark = pytest.mark.integration
FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "kbchachacha"
DETAILS = {"29044297", "29001610", "28863475"}
URL = os.environ.get("MOVI_DB_TEST_URL")


class FixtureCrawler:
    source = "kbchachacha"

    def __init__(self) -> None:
        self.requests = 0

    def fetch_list(self, page):
        self.requests += 1
        name = FIXTURES / f"list-{page}.html"
        html = name.read_text(encoding="utf-8") if name.exists() else "<html></html>"
        return parse_list(html, page)

    def fetch_detail(self, key):
        self.requests += 1
        if key not in DETAILS:
            raise FetchFailedError(f"fixture 없음 {key}")
        return parse_detail((FIXTURES / f"detail-{key}.html").read_text(encoding="utf-8"), key)


@pytest.fixture(scope="module")
def engine():
    if not URL:
        pytest.skip("MOVI_DB_TEST_URL 미설정")
    eng = create_engine(URL)
    with eng.connect() as conn:
        assert conn.execute(text("SHOW cluster_name")).scalar() != "", "임시 DB인지 확인"
        assert conn.execute(text("SELECT count(*) FROM market.listing")).scalar() == 0, (
            "빈 임시 DB에서만 실행"
        )
    yield eng
    eng.dispose()


def snapshot(conn):
    q = {
        "listing": "SELECT count(*) FROM market.listing",
        "uniq": "SELECT count(DISTINCT (source, source_key)) FROM market.listing",
        "versions": "SELECT sum(version) FROM market.listing",
        "price_history": "SELECT count(*) FROM market.listing_price_history",
        "options": "SELECT count(*) FROM market.listing_option",
        "photos": "SELECT count(*) FROM market.listing_photo",
        "inspection": "SELECT count(*) FROM market.listing_inspection",
        "raw": "SELECT count(*) FROM ingestion.listing_raw",
    }
    return {k: conn.execute(text(v)).scalar() for k, v in q.items()}


def test_same_command_twice_does_not_duplicate(engine):
    first = run_once(engine, FixtureCrawler(), max_pages=2, max_details=20)
    with engine.connect() as conn:
        after_first = snapshot(conn)
    second = run_once(engine, FixtureCrawler(), max_pages=2, max_details=20)
    with engine.connect() as conn:
        after_second = snapshot(conn)
        unmapped = conn.execute(text("SELECT sum(seen_count) FROM ingestion.unmapped_option"))
        statuses = conn.execute(text("SELECT status FROM ingestion.crawl_run ORDER BY id")).all()

    assert first.status == second.status == "partial"
    assert after_first["listing"] == after_first["uniq"] == 80
    assert after_second["listing"] == after_second["uniq"] == 80  # 중복 없음
    assert after_second["versions"] == after_first["versions"]  # 가격 그대로 → version 그대로
    assert after_second["price_history"] == after_first["price_history"] == 80
    # 두 번째 실행은 이미 상세를 받은 매물을 다시 고르지 않는다 (detail_fetched_at 기준). 하위 행 수 그대로
    for key in ("options", "photos", "inspection"):
        assert after_second[key] == after_first[key]
    assert after_second["raw"] == after_first["raw"]
    assert [s for (s,) in statuses] == ["partial", "partial"]
    assert unmapped.scalar() > 0
