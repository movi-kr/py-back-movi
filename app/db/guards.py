"""마이그레이션 실행 전 안전 확인.

Alembic의 include_name은 autogenerate 비교 대상을 거르는 필터일 뿐, 작성된 마이그레이션이
다른 스키마를 변경하는 것은 막지 못한다. 실제 보호는 DB 권한(movi_ingestion은 ingestion만 소유,
public 접근 불가)이 담당하므로, 그 권한이 적용되는 계정으로 접속했는지 실행 전에 확인한다.
"""

from sqlalchemy import Connection, text


class MigrationGuardError(RuntimeError):
    pass


def verify_migration_role(connection: Connection, schema: str) -> None:
    """접속 계정이 schema의 소유자이고 SUPERUSER가 아닌지 확인한다.

    - SUPERUSER는 권한 검사를 우회하므로 스키마 보호가 동작하지 않는다.
    - 스키마 소유자가 아니면 의도한 권한 모델(movi_ingestion 전용)로 실행되는 것이 아니다.
    """
    current_user, is_superuser, owner = connection.execute(
        text(
            "SELECT current_user, r.rolsuper, pg_get_userbyid(n.nspowner) "
            "FROM pg_roles r LEFT JOIN pg_namespace n ON n.nspname = :schema "
            "WHERE r.rolname = current_user"
        ),
        {"schema": schema},
    ).one()
    if is_superuser:
        raise MigrationGuardError(
            f"'{current_user}'은 SUPERUSER입니다. 권한 검사가 우회되므로 마이그레이션을 거부합니다."
        )
    if owner is None:
        raise MigrationGuardError(
            f"'{schema}' 스키마가 없습니다. DB 초기화 스크립트(docker/postgres/initdb)로 "
            "계정·스키마를 먼저 만들어야 합니다."
        )
    if owner != current_user:
        raise MigrationGuardError(
            f"'{current_user}'은 '{schema}' 스키마 소유자('{owner}')가 아닙니다. "
            f"마이그레이션은 '{owner}' 계정으로 실행해야 합니다."
        )
