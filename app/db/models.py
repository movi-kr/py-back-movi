"""ingestion 스키마 모델: 수집 출처 / 수집 작업 / 원천 매물."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SourceType(StrEnum):
    MOCK = "MOCK"  # 개발·테스트용 가상 데이터
    OFFICIAL_API = "OFFICIAL_API"  # 공식 API
    LICENSED = "LICENSED"  # 정식 사용 허가(계약 등)를 받은 출처


class JobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


def _in(column: str, enum: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(e.value) for e in enum)})"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DataSource(TimestampMixin, Base):
    """수집 출처와 수집 권한 메타데이터."""

    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint(_in("source_type", SourceType), name="source_type"),
        {"comment": "수집 출처 및 수집 권한 메타데이터"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, comment="출처 식별 코드 (예: mock)")
    name: Mapped[str] = mapped_column(String(100))
    source_type: Mapped[str] = mapped_column(String(20), comment="MOCK / OFFICIAL_API / LICENSED")
    base_url: Mapped[str | None] = mapped_column(Text)
    permission_basis: Mapped[str] = mapped_column(
        Text, comment="수집 권한 근거 (공식 API 약관, 계약 등)"
    )
    permission_reference: Mapped[str | None] = mapped_column(
        Text, comment="근거 문서 위치 (계약서 번호, 약관 URL 등)"
    )
    permission_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="수집 권한 만료 시각 (없으면 무기한)"
    )
    raw_storage_allowed: Mapped[bool] = mapped_column(
        Boolean, server_default="false", comment="원천 데이터(raw_payload) 저장 허용 여부"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class CollectionJob(TimestampMixin, Base):
    """수집 작업 (API가 등록, Worker가 처리)."""

    __tablename__ = "collection_jobs"
    __table_args__ = (
        CheckConstraint(_in("status", JobStatus), name="status"),
        CheckConstraint("fetched_count >= 0 AND saved_count >= 0", name="counts_non_negative"),
        Index(None, "status", "created_at"),
        {"comment": "수집 작업 및 상태"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), server_default=JobStatus.PENDING.value)
    params: Mapped[dict[str, Any] | None] = mapped_column(JSONB, comment="작업 파라미터")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_count: Mapped[int] = mapped_column(Integer, server_default="0")
    saved_count: Mapped[int] = mapped_column(Integer, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)


class RawListing(TimestampMixin, Base):
    """출처별 수집 매물.

    공통 필드는 컬럼으로 저장하고, 출처별 원천 데이터는 허가된 경우에만 raw_payload에 보관한다.
    """

    __tablename__ = "raw_listings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id"),
        CheckConstraint("model_year BETWEEN 1900 AND 2100", name="model_year_range"),
        CheckConstraint("mileage >= 0", name="mileage_non_negative"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        {"comment": "출처별 수집 매물 (source + external_id 기준 중복 방지)"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"))
    external_id: Mapped[str] = mapped_column(String(200), comment="출처 내 매물 식별자")
    last_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("collection_jobs.id", ondelete="SET NULL"),
        index=True,
        comment="마지막으로 수집·갱신한 작업",
    )
    manufacturer: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    trim: Mapped[str | None] = mapped_column(String(200))
    model_year: Mapped[int | None] = mapped_column(SmallInteger)
    mileage: Mapped[int | None] = mapped_column(Integer, comment="주행거리 (km)")
    price: Mapped[int | None] = mapped_column(BigInteger, comment="가격 (원)")
    fuel_type: Mapped[str | None] = mapped_column(String(30))
    region: Mapped[str | None] = mapped_column(String(50))
    source_url: Mapped[str | None] = mapped_column(Text)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, comment="출처별 원천 데이터 (data_sources.raw_storage_allowed인 경우에만 저장)"
    )
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
