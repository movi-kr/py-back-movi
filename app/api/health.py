import logging
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


class LiveResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyResponse(BaseModel):
    status: Literal["ok", "unavailable"]


@router.get("/live")
def live() -> LiveResponse:
    """프로세스 생존 여부 확인 (외부 의존성 검사 없음)."""
    return LiveResponse()


@router.get(
    "/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyResponse}},
)
def ready(request: Request, response: Response) -> ReadyResponse:
    """DB 연결 확인 (SELECT 1). 실패 원인은 응답에 노출하지 않고 로그에만 남긴다."""
    engine: Engine | None = request.app.state.db_engine
    if engine is None:
        logger.warning("readiness check failed: database is not configured")
    else:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return ReadyResponse(status="ok")
        except SQLAlchemyError as exc:
            logger.warning("readiness check failed: %s", type(exc).__name__)

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(status="unavailable")
