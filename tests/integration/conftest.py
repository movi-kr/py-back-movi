"""DB 통합 테스트 공통 설정.

로컬·CI의 임시 PostgreSQL(compose.local.yaml)에서만 실행한다.
- MOVI_DB_TEST=1 일 때만 실행되며, 이때 DB에 접속할 수 없으면 건너뛰지 않고 실패한다.
- 테스트는 시작 시 `alembic upgrade head`를 실행한다. 공유 DB에 잘못 붙으면 리뷰 전 마이그레이션이
  적용될 수 있으므로, 마이그레이션 전에 대상 DB가 테스트 DB 표시(cluster_name)를 가졌는지 확인하고
  아니면 즉시 실패한다. 환경변수(MOVI_DB_*)가 어디를 가리키든 이 확인을 통과해야만 진행한다.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, pool, text

from app.core.config import Settings
from app.db.engine import build_db_url, create_db_engine

pytestmark = pytest.mark.integration

# compose.local.yaml의 postgres `-c cluster_name=...`과 같아야 한다
TEST_DB_CLUSTER_NAME = "py-back-movi-test"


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
def verified_test_db(db_settings: Settings) -> Settings:
    """대상 DB가 테스트 DB인지 확인한다 (마이그레이션·데이터 변경 전에 반드시 통과)."""
    probe = create_engine(build_db_url(db_settings), poolclass=pool.NullPool)
    try:
        with probe.connect() as conn:
            cluster_name = conn.execute(text("SHOW cluster_name")).scalar()
    finally:
        probe.dispose()
    if cluster_name != TEST_DB_CLUSTER_NAME:
        pytest.fail(
            f"테스트 DB가 아닙니다 (host={db_settings.movi_db_host}, "
            f"cluster_name={cluster_name!r}). 통합 테스트는 cluster_name="
            f"{TEST_DB_CLUSTER_NAME!r}인 임시 DB(compose.local.yaml)에서만 실행합니다."
        )
    return db_settings


@pytest.fixture(scope="session")
def alembic_config(verified_test_db: Settings) -> Config:
    config = Config("alembic.ini")
    config.attributes["settings"] = verified_test_db
    return config


@pytest.fixture(scope="session")
def engine(verified_test_db: Settings, alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    db_engine = create_db_engine(verified_test_db)
    assert db_engine is not None
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """테스트마다 트랜잭션을 열고 끝나면 롤백한다 (DB에 데이터를 남기지 않음)."""
    with engine.connect() as conn, conn.begin() as tx:
        yield conn
        tx.rollback()
