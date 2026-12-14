"""공유 DB(movi)의 수집 관련 테이블 정의 (SQLAlchemy Core).

테이블은 main-back-movi의 Flyway(V1__listing_schema.sql)가 만들고 바꾼다.
이 저장소는 테이블을 만들지 않으며, 여기 정의는 조회·쓰기용 매핑일 뿐이다.
컬럼을 바꿀 때는 main-back의 마이그레이션을 먼저 바꾸고 이 파일을 맞춘다.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP

metadata = MetaData()
TZ = TIMESTAMP(timezone=True)

# ── market: 앱 조회용 ──────────────────────────────────────────
listing = Table(
    "listing",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("source", String(20), nullable=False),
    Column("source_key", String(50), nullable=False),
    Column("source_url", Text),
    Column("model_id", Integer),
    Column("manufacturer", String(50), nullable=False),
    Column("model_name", String(100), nullable=False),
    Column("trim_name", String(150)),
    Column("model_year", SmallInteger),
    Column("mileage_km", Integer),
    Column("fuel", String(10)),
    Column("transmission", String(10)),
    Column("color", String(30)),
    Column("price_won", BigInteger),
    Column("sale_status", String(10), nullable=False),
    Column("thumbnail_url", Text),
    Column("version", Integer, nullable=False),
    Column("source_checked_at", TZ),
    Column("detail_fetched_at", TZ),
    Column("missing_count", SmallInteger, nullable=False),
    Column("refresh_failed", Boolean, nullable=False),
    Column("created_at", TZ, nullable=False),
    Column("updated_at", TZ, nullable=False),
    schema="market",
)

listing_price_history = Table(
    "listing_price_history",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("listing_id", BigInteger, nullable=False),
    Column("price_won", BigInteger),
    Column("checked_at", TZ, nullable=False),
    schema="market",
)

listing_photo = Table(
    "listing_photo",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("listing_id", BigInteger, nullable=False),
    Column("url", Text, nullable=False),
    Column("kind", String(20)),
    Column("sort_order", SmallInteger, nullable=False),
    schema="market",
)

option_alias = Table(
    "option_alias",
    metadata,
    Column("source", String(20), primary_key=True),
    Column("source_name", String(100), primary_key=True),
    Column("option_id", String(40), nullable=False),
    schema="market",
)

listing_option = Table(
    "listing_option",
    metadata,
    Column("listing_id", BigInteger, primary_key=True),
    Column("option_id", String(40), primary_key=True),
    schema="market",
)

listing_inspection = Table(
    "listing_inspection",
    metadata,
    Column("listing_id", BigInteger, primary_key=True),
    Column("frame_status", String(10)),
    Column("accident_count", SmallInteger),
    Column("my_damage_count", SmallInteger),
    Column("other_damage_count", SmallInteger),
    Column("inspected_at", Date),
    schema="market",
)

inspection_panel = Table(
    "inspection_panel",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("listing_id", BigInteger, nullable=False),
    Column("part_code", String(30), nullable=False),
    Column("part_name", String(30), nullable=False),
    Column("repair_type", String(15), nullable=False),
    Column("description", Text),
    schema="market",
)

model_alias = Table(
    "model_alias",
    metadata,
    Column("source", String(20), primary_key=True),
    Column("source_name", String(150), primary_key=True),
    Column("model_id", Integer, nullable=False),
    schema="market",
)

# ── ingestion: 수집 과정용 ─────────────────────────────────────
listing_raw = Table(
    "listing_raw",
    metadata,
    Column("source", String(20), primary_key=True),
    Column("source_key", String(50), primary_key=True),
    Column("kind", String(10), primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("fetched_at", TZ, nullable=False),
    schema="ingestion",
)

crawl_run = Table(
    "crawl_run",
    metadata,
    Column("id", BigInteger, primary_key=True),
    Column("source", String(20), nullable=False),
    Column("started_at", TZ, nullable=False),
    Column("finished_at", TZ),
    Column("status", String(10), nullable=False),
    Column("list_count", Integer),
    Column("detail_count", Integer),
    Column("new_count", Integer),
    Column("sold_count", Integer),
    Column("error_count", Integer),
    Column("stop_reason", Text),
    schema="ingestion",
)

unmapped_option = Table(
    "unmapped_option",
    metadata,
    Column("source", String(20), primary_key=True),
    Column("source_name", String(100), primary_key=True),
    Column("seen_count", Integer, nullable=False),
    Column("first_seen", TZ, nullable=False),
    schema="ingestion",
)
