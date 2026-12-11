"""create ingestion tables

Revision ID: 326aad875c0f
Revises:
Create Date: 2026-12-11 12:27:34.089428

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "326aad875c0f"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "code", sa.String(length=50), nullable=False, comment="출처 식별 코드 (예: mock)"
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "source_type",
            sa.String(length=20),
            nullable=False,
            comment="MOCK / OFFICIAL_API / LICENSED",
        ),
        sa.Column("base_url", sa.Text(), nullable=True),
        sa.Column(
            "permission_basis",
            sa.Text(),
            nullable=False,
            comment="수집 권한 근거 (공식 API 약관, 계약 등)",
        ),
        sa.Column(
            "permission_reference",
            sa.Text(),
            nullable=True,
            comment="근거 문서 위치 (계약서 번호, 약관 URL 등)",
        ),
        sa.Column(
            "permission_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="수집 권한 만료 시각 (없으면 무기한)",
        ),
        sa.Column(
            "raw_storage_allowed",
            sa.Boolean(),
            server_default="false",
            nullable=False,
            comment="원천 데이터(raw_payload) 저장 허용 여부",
        ),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_type IN ('MOCK', 'OFFICIAL_API', 'LICENSED')",
            name=op.f("ck_data_sources_source_type"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_sources")),
        sa.UniqueConstraint("code", name=op.f("uq_data_sources_code")),
        schema="ingestion",
        comment="수집 출처 및 수집 권한 메타데이터",
    )
    op.create_table(
        "collection_jobs",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="PENDING", nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="작업 파라미터",
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("saved_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name=op.f("ck_collection_jobs_status"),
        ),
        sa.CheckConstraint(
            "fetched_count >= 0 AND saved_count >= 0",
            name=op.f("ck_collection_jobs_counts_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["ingestion.data_sources.id"],
            name=op.f("fk_collection_jobs_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collection_jobs")),
        schema="ingestion",
        comment="수집 작업 및 상태",
    )
    op.create_index(
        op.f("ix_collection_jobs_source_id"),
        "collection_jobs",
        ["source_id"],
        unique=False,
        schema="ingestion",
    )
    op.create_index(
        op.f("ix_collection_jobs_status_created_at"),
        "collection_jobs",
        ["status", "created_at"],
        unique=False,
        schema="ingestion",
    )
    op.create_table(
        "raw_listings",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "external_id", sa.String(length=200), nullable=False, comment="출처 내 매물 식별자"
        ),
        sa.Column("last_job_id", sa.UUID(), nullable=True, comment="마지막으로 수집·갱신한 작업"),
        sa.Column("manufacturer", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("trim", sa.String(length=200), nullable=True),
        sa.Column("model_year", sa.SmallInteger(), nullable=True),
        sa.Column("mileage", sa.Integer(), nullable=True, comment="주행거리 (km)"),
        sa.Column("price", sa.BigInteger(), nullable=True, comment="가격 (원)"),
        sa.Column("fuel_type", sa.String(length=30), nullable=True),
        sa.Column("region", sa.String(length=50), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "raw_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="출처별 원천 데이터 (data_sources.raw_storage_allowed인 경우에만 저장)",
        ),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("mileage >= 0", name=op.f("ck_raw_listings_mileage_non_negative")),
        sa.CheckConstraint(
            "model_year BETWEEN 1900 AND 2100", name=op.f("ck_raw_listings_model_year_range")
        ),
        sa.CheckConstraint("price >= 0", name=op.f("ck_raw_listings_price_non_negative")),
        sa.ForeignKeyConstraint(
            ["last_job_id"],
            ["ingestion.collection_jobs.id"],
            name=op.f("fk_raw_listings_last_job_id_collection_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["ingestion.data_sources.id"],
            name=op.f("fk_raw_listings_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_raw_listings")),
        sa.UniqueConstraint(
            "source_id", "external_id", name=op.f("uq_raw_listings_source_id_external_id")
        ),
        schema="ingestion",
        comment="출처별 수집 매물 (source + external_id 기준 중복 방지)",
    )
    op.create_index(
        op.f("ix_raw_listings_last_job_id"),
        "raw_listings",
        ["last_job_id"],
        unique=False,
        schema="ingestion",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_raw_listings_last_job_id"), table_name="raw_listings", schema="ingestion"
    )
    op.drop_table("raw_listings", schema="ingestion")
    op.drop_index(
        op.f("ix_collection_jobs_status_created_at"),
        table_name="collection_jobs",
        schema="ingestion",
    )
    op.drop_index(
        op.f("ix_collection_jobs_source_id"), table_name="collection_jobs", schema="ingestion"
    )
    op.drop_table("collection_jobs", schema="ingestion")
    op.drop_table("data_sources", schema="ingestion")
