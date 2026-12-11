from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DB_PASSWORD_FILE = Path("/run/secrets/movi_ingestion_password")


class Settings(BaseSettings):
    """애플리케이션 설정. 환경변수 또는 .env 파일에서 읽는다.

    DB 비밀번호는 환경변수로 받지 않고 Compose secret 파일에서 읽는다.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "py-back-movi"
    app_env: Literal["local", "dev", "prod", "test"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # DB 접속 정보 (비밀번호 제외)
    movi_db_host: str = "postgres"
    movi_db_port: int = Field(default=5432, ge=1, le=65535)
    movi_db_name: str = "movi"
    movi_db_username: str = "movi_ingestion"
    movi_db_password_file: Path = DEFAULT_DB_PASSWORD_FILE

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    def read_db_password(self) -> SecretStr | None:
        """비밀번호 파일을 읽는다. 파일이 없으면 None (DB 미구성)."""
        try:
            return SecretStr(self.movi_db_password_file.read_text(encoding="utf-8").strip())
        except FileNotFoundError:
            return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
