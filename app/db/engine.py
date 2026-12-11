"""DB 엔진·세션 생성. 비밀번호는 Settings.read_db_password()로 secret 파일에서만 읽는다."""

from collections.abc import Iterator

from fastapi import HTTPException, Request, status
from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


def build_db_url(settings: Settings, *, with_password: bool = True) -> URL:
    password = settings.read_db_password() if with_password else None
    return URL.create(
        "postgresql+psycopg",
        username=settings.movi_db_username,
        password=password.get_secret_value() if password else None,
        host=settings.movi_db_host,
        port=settings.movi_db_port,
        database=settings.movi_db_name,
    )


def create_db_engine(settings: Settings) -> Engine | None:
    """연결 풀을 가진 엔진을 만든다. 비밀번호 파일이 없으면 None (DB 미구성).

    엔진 생성 시점에는 DB에 접속하지 않는다.
    """
    if settings.read_db_password() is None:
        return None
    return create_engine(
        build_db_url(settings),
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        pool_recycle=1800,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3, "application_name": settings.app_name},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_db_session(request: Request) -> Iterator[Session]:
    """FastAPI 의존성: 요청 단위 세션. DB 미구성 시 503."""
    factory: sessionmaker[Session] | None = request.app.state.session_factory
    if factory is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database is not configured")
    with factory() as session:
        yield session
