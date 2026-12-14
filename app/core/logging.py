import json
import logging
from datetime import UTC, datetime

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
_STD_ATTRS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}


def setup_logging(level: str = "INFO") -> None:
    """표준 logging 기반 기본 로깅 설정."""
    logging.basicConfig(level=level, format=LOG_FORMAT, force=True)


class JsonFormatter(logging.Formatter):
    """한 줄 JSON 로그. extra로 넘긴 필드를 함께 출력한다. (비밀번호·쿠키는 넘기지 않는다)"""

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STD_ATTRS and not key.startswith("_") and value is not None:
                data[key] = value
        if record.exc_info:
            data["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(data, ensure_ascii=False, default=str)


def setup_json_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
    # httpx2/httpcore2의 요청 로그는 URL·헤더를 남기므로 끈다
    for name in ("httpx2", "httpcore2", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
