"""사이트별 수집기 공통 인터페이스와 데이터 구조.

새 사이트(K Car 등)를 붙일 때는 SiteCrawler를 구현하고 registry에 등록한다.
"""

from dataclasses import dataclass, field
from typing import Protocol


class CrawlBlockedError(Exception):
    """403·429·캡차 등 차단 신호. 즉시 중단하며 우회하지 않는다."""


class StructureChangedError(Exception):
    """매물 키·차명·가격이 비는 등 페이지 구조가 바뀐 것으로 보이는 경우."""


class FetchFailedError(Exception):
    """재시도 후에도 5xx·시간 초과가 이어진 경우."""


@dataclass(frozen=True)
class ListItem:
    """목록 카드 1건 (정규화 전 원문 값 + 정규화 값)."""

    source_key: str
    title: str  # 차명 원문
    year_text: str | None  # 예: "21/11식(22년형)"
    mileage_km: int | None
    region: str | None
    price_won: int | None
    price_text: str | None  # 가격 판정 근거(표시 문구)
    thumbnail_url: str | None
    source_url: str
    card_html: str  # 딜러 정보를 지운 카드 HTML


@dataclass(frozen=True)
class ListPage:
    page: int
    items: list[ListItem]  # 중복 제거 후, 페이지 내 순서 유지
    raw_card_count: int  # 중복 제거 전 카드 수


@dataclass(frozen=True)
class Photo:
    url: str
    sort_order: int
    kind: str | None = None


@dataclass(frozen=True)
class Inspection:
    frame_status: str | None  # NORMAL / ABNORMAL / None
    accident_count: int | None
    my_damage_count: int | None
    other_damage_count: int | None
    inspected_at: str | None = None  # YYYY-MM-DD


@dataclass(frozen=True)
class Detail:
    source_key: str
    manufacturer: str | None
    model_name: str | None
    trim_name: str | None
    title: str | None
    model_year: int | None
    mileage_km: int | None
    fuel: str | None
    fuel_text: str | None
    transmission: str | None
    color: str | None
    price_won: int | None
    price_text: str | None
    options: list[str]  # 장착된 옵션의 사이트 표기 이름
    photos: list[Photo]
    inspection: Inspection
    html: str  # 딜러 정보를 지운 상세 HTML
    notes: list[str] = field(default_factory=list)  # 판정 근거 등 (로그용)


class SiteCrawler(Protocol):
    source: str

    def fetch_list(self, page: int) -> ListPage: ...

    def fetch_detail(self, source_key: str) -> Detail: ...
