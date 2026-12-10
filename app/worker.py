"""수집 Worker 엔트리포인트 (placeholder).

실제 작업 처리 로직은 #4 [FEAT] Mock Collector 및 Worker 구현에서 추가한다.
현재는 실행 구조 확인용으로 로그만 남기고 정상 종료한다.
"""

import logging

from app.core.config import get_settings
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    logger.info("worker is not implemented yet (env=%s)", settings.app_env)


if __name__ == "__main__":
    main()
