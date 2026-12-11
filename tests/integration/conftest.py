"""DB 통합 테스트 공통 설정.

로컬·CI의 임시 PostgreSQL(compose.local.yaml)에서만 실행한다. 공유 서버 DB에서 실행하지 않는다.
MOVI_DB_TEST=1 일 때만 실행되며, 이때 DB에 접속할 수 없으면 건너뛰지 않고 실패한다.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine

from app.core.config import Settings
from app.db.engine import create_db_engine

pytestmark = pytest.mark.integration


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.environ.get("MOVI_DB_TEST") == "1":
        return
    skip = pytest.mark.skip(reason="DB 통합 테스트는 MOVI_DB_TEST=1 일 때만 실행")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def db_settings() -> Settings:
    settings = Settings(_env_file=None, app_env="test")
    if settings.read_db_password() is None:
        pytest.fail(f"DB 비밀번호 파일이 없습니다: {settings.movi_db_password_file}")
    return settings


@pytest.fixture(scope="session")
def alembic_config(db_settings: Settings) -> Config:
    config = Config("alembic.ini")
    config.attributes["settings"] = db_settings
    return config


@pytest.fixture(scope="session")
def engine(db_settings: Settings, alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    db_engine = create_db_engine(db_settings)
    assert db_engine is not None
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """테스트마다 트랜잭션을 열고 끝나면 롤백한다 (DB에 데이터를 남기지 않음)."""
    with engine.connect() as conn, conn.begin() as tx:
        yield conn
        tx.rollback()
