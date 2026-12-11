"""마이그레이션 계정 확인 로직 (DB 없이 조회 결과만 흉내 내어 검사)."""

from typing import Any

import pytest

from app.db.guards import MigrationGuardError, verify_migration_role


class _FakeResult:
    def __init__(self, row: tuple[Any, ...]) -> None:
        self._row = row

    def one(self) -> tuple[Any, ...]:
        return self._row


class _FakeConnection:
    def __init__(self, row: tuple[Any, ...]) -> None:
        self._row = row

    def execute(self, *args: Any, **kwargs: Any) -> _FakeResult:
        return _FakeResult(self._row)


def _verify(current_user: str, is_superuser: bool, owner: str | None) -> None:
    verify_migration_role(_FakeConnection((current_user, is_superuser, owner)), "ingestion")  # type: ignore[arg-type]


def test_accepts_non_superuser_schema_owner() -> None:
    _verify("movi_ingestion", False, "movi_ingestion")


def test_rejects_superuser() -> None:
    with pytest.raises(MigrationGuardError, match="SUPERUSER"):
        _verify("postgres", True, "movi_ingestion")


def test_rejects_non_owner() -> None:
    with pytest.raises(MigrationGuardError, match="소유자"):
        _verify("movi_app", False, "movi_ingestion")


def test_rejects_missing_schema() -> None:
    with pytest.raises(MigrationGuardError, match="스키마가 없습니다"):
        _verify("movi_ingestion", False, None)
