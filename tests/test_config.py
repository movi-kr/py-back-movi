from pathlib import Path

import pytest

from app.core.config import Settings

ENV_KEYS = (
    "APP_NAME",
    "APP_ENV",
    "DEBUG",
    "LOG_LEVEL",
    "MOVI_DB_HOST",
    "MOVI_DB_PORT",
    "MOVI_DB_NAME",
    "MOVI_DB_USERNAME",
    "MOVI_DB_PASSWORD_FILE",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_name == "py-back-movi"
    assert settings.app_env == "local"
    assert settings.debug is False
    assert settings.log_level == "INFO"
    assert settings.movi_db_host == "postgres"
    assert settings.movi_db_port == 5432
    assert settings.movi_db_name == "movi"
    assert settings.movi_db_username == "movi_ingestion"
    assert settings.movi_db_password_file == Path("/run/secrets/movi_ingestion_password")


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("MOVI_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("MOVI_DB_PORT", "15432")

    settings = Settings(_env_file=None)

    assert settings.app_env == "test"
    assert settings.log_level == "DEBUG"
    assert settings.movi_db_host == "127.0.0.1"
    assert settings.movi_db_port == 15432


@pytest.mark.parametrize("raw", ["debug", " Debug ", "DEBUG"])
def test_log_level_is_case_insensitive(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("LOG_LEVEL", raw)

    assert Settings(_env_file=None).log_level == "DEBUG"


def test_db_password_read_from_file(tmp_path: Path) -> None:
    password_file = tmp_path / "pw"
    password_file.write_text("s3cret\n", encoding="utf-8")

    settings = Settings(_env_file=None, movi_db_password_file=password_file)
    password = settings.read_db_password()

    assert password is not None
    assert password.get_secret_value() == "s3cret"
    assert "s3cret" not in repr(password)


def test_db_password_missing_file_returns_none(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, movi_db_password_file=tmp_path / "missing")

    assert settings.read_db_password() is None
