from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, insert, inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.base import SCHEMA
from app.db.guards import verify_migration_role
from app.db.models import DataSource, RawListing
from app.main import create_app

pytestmark = pytest.mark.integration


def test_tables_created_in_ingestion_schema(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names(schema=SCHEMA))

    assert tables == {"alembic_version", "data_sources", "collection_jobs", "raw_listings"}


def test_migration_creates_nothing_outside_ingestion(connection: Connection) -> None:
    owned_elsewhere = connection.execute(
        text(
            "SELECT n.nspname, c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE pg_get_userbyid(c.relowner) = current_user AND n.nspname <> :schema "
            "AND n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema'"
        ),
        {"schema": SCHEMA},
    ).all()

    assert owned_elsewhere == []


def test_cannot_create_table_in_public(connection: Connection) -> None:
    with pytest.raises(Exception, match="permission denied"):
        connection.execute(text("CREATE TABLE public.should_fail (id int)"))


def test_models_match_database(alembic_config: Config, engine: Engine) -> None:
    command.check(alembic_config)  # 모델과 마이그레이션 결과가 다르면 예외


def test_source_and_external_id_are_unique(connection: Connection) -> None:
    source_id = connection.execute(
        insert(DataSource)
        .values(code="test-mock", name="Test", source_type="MOCK", permission_basis="test")
        .returning(DataSource.id)
    ).scalar_one()
    listing = {
        "source_id": source_id,
        "external_id": "car-1",
        "manufacturer": "현대",
        "model": "아반떼",
        "collected_at": datetime.now(UTC),
    }
    connection.execute(insert(RawListing).values(**listing))

    with pytest.raises(IntegrityError, match="uq_raw_listings_source_id_external_id"):
        connection.execute(insert(RawListing).values(**listing))


def test_health_ready_returns_200(verified_test_db: Settings) -> None:
    with TestClient(create_app(verified_test_db)) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_migration_role_guard_accepts_schema_owner(connection: Connection) -> None:
    verify_migration_role(connection, SCHEMA)  # movi_ingestion은 ingestion 소유자, 비SUPERUSER
