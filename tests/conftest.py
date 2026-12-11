from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings_without_db(tmp_path: Path) -> Settings:
    """.env·실제 secret 파일과 무관한 테스트 설정 (DB 미구성)."""
    return Settings(_env_file=None, app_env="test", movi_db_password_file=tmp_path / "missing")


@pytest.fixture
def app_without_db(settings_without_db: Settings) -> FastAPI:
    return create_app(settings_without_db)


@pytest.fixture
def client(app_without_db: FastAPI) -> Iterator[TestClient]:
    with TestClient(app_without_db) as test_client:
        yield test_client
