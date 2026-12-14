"""수동 실행 CLI.

    python -m app.crawler run --site kbchachacha --max-pages 2 --max-details 20

종료 코드: 0 = success/partial, 1 = failed, 2 = DB 미구성 등 실행 불가
"""

import argparse
import logging
import sys

from app.core.config import get_settings
from app.core.logging import setup_json_logging
from app.crawler.kbchachacha import KbChachachaCrawler
from app.crawler.runner import run_once
from app.db.engine import create_db_engine

SITES = {"kbchachacha": KbChachachaCrawler}
DEFAULT_MAX_DETAILS = 3000

logger = logging.getLogger("app.crawler")


def _positive(value: str) -> int:
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("0 이상이어야 합니다")
    return n


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.crawler")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="수집 1회 실행")
    run.add_argument("--site", choices=sorted(SITES), required=True)
    run.add_argument(
        "--max-pages",
        type=_positive,
        default=None,
        help="목록 최대 페이지 수 (지정하면 partial 실행, 판매 종료 판정 안 함)",
    )
    run.add_argument(
        "--max-details",
        type=_positive,
        default=DEFAULT_MAX_DETAILS,
        help=f"상세 최대 건수 (기본 {DEFAULT_MAX_DETAILS})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    setup_json_logging(settings.log_level)
    engine = create_db_engine(settings)
    if engine is None:
        logger.error("database is not configured", extra={"event": "config_error"})
        return 2
    site = SITES[args.site]
    # 요청 수 상한: 목록 max_pages + 상세 max_details (재시도 포함). 넘는 요청은 보내지 않는다.
    budget = None if args.max_pages is None else args.max_pages + args.max_details
    try:
        with site.make_client(max_requests=budget) as client:
            result = run_once(
                engine, site(client), max_pages=args.max_pages, max_details=args.max_details
            )
            logger.info("requests", extra={"event": "requests", "count": client.request_count})
    finally:
        engine.dispose()
    return 1 if result.status == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
