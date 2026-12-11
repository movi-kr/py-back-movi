"""Alembic 실행 환경.

- 대상은 ingestion 스키마뿐이다. 다른 스키마(Spring 소유 public 등)는 비교·변경 대상에서 제외한다.
- 버전 테이블(alembic_version)도 ingestion 스키마에 둔다.
- ingestion 스키마 자체는 DB 초기화 스크립트(initdb)가 movi_ingestion 소유로 만든다.
"""

from alembic import context
from sqlalchemy import Connection, create_engine, pool, text

from app.core.config import Settings, get_settings
from app.core.logging import setup_logging
from app.db import models  # noqa: F401  (메타데이터에 모델 등록)
from app.db.base import SCHEMA, Base
from app.db.engine import build_db_url

config = context.config
# 테스트 등에서 config.attributes["settings"]로 설정을 주입할 수 있다.
settings: Settings = config.attributes.get("settings") or get_settings()
setup_logging(settings.log_level)

target_metadata = Base.metadata


def include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    if type_ == "schema":
        return name == SCHEMA
    return True


def _configure(**kwargs: object) -> None:
    context.configure(
        target_metadata=target_metadata,
        version_table_schema=SCHEMA,
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
        **kwargs,
    )


def _check_schema(connection: Connection) -> None:
    exists = connection.execute(
        text("SELECT 1 FROM pg_namespace WHERE nspname = :s"), {"s": SCHEMA}
    ).scalar()
    if not exists:
        raise RuntimeError(
            f"'{SCHEMA}' 스키마가 없습니다. DB 초기화 스크립트(docker/postgres/initdb)로 "
            "계정·스키마를 먼저 만들어야 합니다."
        )


def run_migrations_offline() -> None:
    """SQL 스크립트만 출력 (비밀번호 불필요)."""
    _configure(
        url=build_db_url(settings, with_password=False),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    if settings.read_db_password() is None:
        raise RuntimeError(
            f"DB 비밀번호 파일이 없습니다: {settings.movi_db_password_file} "
            "(MOVI_DB_PASSWORD_FILE로 경로 지정)"
        )
    # movi_ingestion의 기본 search_path는 ingestion이다. 그대로 두면 Alembic이 ingestion을
    # 이름 없는 기본 스키마(None)로 취급해 비교가 어긋나므로, 마이그레이션 연결에서만
    # search_path를 pg_catalog로 바꿔 ingestion을 항상 이름으로 다루게 한다.
    engine = create_engine(
        build_db_url(settings),
        poolclass=pool.NullPool,
        connect_args={"options": "-c search_path=pg_catalog"},
    )
    with engine.connect() as connection:
        _configure(connection=connection)
        # 확인 쿼리도 Alembic 트랜잭션 안에서 실행해야 마이그레이션이 커밋된다
        with context.begin_transaction():
            _check_schema(connection)
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
