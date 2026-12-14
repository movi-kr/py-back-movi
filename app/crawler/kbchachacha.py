"""KB차차차 수집기.

사용 URL (D05 "요청 규칙")
- 목록: GET /public/search/list.empty?page={N}
- 상세: GET /public/car/detail.kbc?carSeq={carSeq}
그 밖의 경로(제원정보·보험이력 팝업 등)는 요청하지 않는다.
"""

import json
import re

from selectolax.lexbor import LexborHTMLParser, LexborNode

from app.crawler.base import (
    Detail,
    Inspection,
    ListItem,
    ListPage,
    Photo,
    StructureChangedError,
)
from app.crawler.http import PoliteClient
from app.crawler.normalize import (
    clean_text,
    map_fuel,
    parse_mileage_km,
    parse_model_year,
    parse_price_won,
    split_model,
)
from app.crawler.sanitize import sanitize_html

SOURCE = "kbchachacha"
BASE_URL = "https://www.kbchachacha.com"
REFERER = "https://www.kbchachacha.com/public/search/main.kbc"
LIST_PATH = "/public/search/list.empty"
DETAIL_PATH = "/public/car/detail.kbc"
# robots.txt (2026-12-15 확인)
DISALLOWED = (
    "/secured/",
    "/public/review/car/detail.kbc",
    "/public/customer/home/saleCar.kbc",
    "/public/login.kbc",
)

# 실제로 쓰는 선택자 (보고서에 기록)
SEL_LIST_CARD = "div.area[data-car-seq]"
SEL_LIST_TITLE = "div.con strong.tit"
SEL_LIST_DATA = "div.con div.data-line span"
SEL_LIST_PRICE = "div.con strong.pay"
SEL_LIST_THUMB = "div.thumnail a.item img"
SEL_DETAIL_NAME = "div.car-info strong.car-name"
SEL_DETAIL_MARKS = "div.car-info div.mark-area span.car-mark"
SEL_DETAIL_PRICE = "div.car-info div.price-area"
SEL_DETAIL_JSONLD = "script[type='application/ld+json']"
SEL_DETAIL_KEY_OPTION = "div.option-info-area div.key-options span.option-item"
SEL_DETAIL_CHOICE_OPTION = "div.option-info-area div.choice-options li span.txt-label"
SEL_DETAIL_PHOTO = "#gallerySwiper div.slide-img img"
SEL_DETAIL_FRAME = "#diagResultFrame"
SEL_DETAIL_HISTORY = "div.nx-history-area"


def detail_url(car_seq: str) -> str:
    return f"{BASE_URL}{DETAIL_PATH}?carSeq={car_seq}"


def _text(node: LexborNode | None) -> str:
    return clean_text(node.text(separator=" ")) if node is not None else ""


# ── 목록 ──────────────────────────────────────────────────────
def parse_list(html: str, page: int) -> ListPage:
    tree = LexborHTMLParser(html)
    cards = tree.css(SEL_LIST_CARD)
    items: list[ListItem] = []
    seen: set[str] = set()
    for card in cards:
        key = clean_text(card.attributes.get("data-car-seq"))
        if not key or key in seen:
            continue
        seen.add(key)
        title = _text(card.css_first(SEL_LIST_TITLE))
        spans = [_text(s) for s in card.css(SEL_LIST_DATA)]
        price_text = _text(card.css_first(SEL_LIST_PRICE))
        thumb = card.css_first(SEL_LIST_THUMB)
        mileage = next((parse_mileage_km(s) for s in spans if s.endswith("km")), None)
        year_text = next((s for s in spans if "식" in s or "년형" in s), None)
        region = next((s for s in spans if s and not s.endswith("km") and s != year_text), None)
        if not title or not price_text:
            raise StructureChangedError(f"목록 {page}페이지 매물 {key}: 차명 또는 가격이 비어 있음")
        items.append(
            ListItem(
                source_key=key,
                title=title,
                year_text=year_text,
                mileage_km=mileage,
                region=region,
                price_won=parse_price_won(price_text),
                price_text=price_text,
                thumbnail_url=_strip_query(thumb.attributes.get("src")) if thumb else None,
                source_url=detail_url(key),
                card_html=sanitize_html(card.html or ""),
            )
        )
    return ListPage(page=page, items=items, raw_card_count=len(cards))


def _strip_query(url: str | None) -> str | None:
    return url.split("?", 1)[0] if url else None


# ── 상세 ──────────────────────────────────────────────────────
def _jsonld_brand(tree: LexborHTMLParser) -> str | None:
    for node in tree.css(SEL_DETAIL_JSONLD):
        try:
            data = json.loads(node.text())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Product":
            brand = data.get("brand")
            if isinstance(brand, dict) and brand.get("name"):
                return clean_text(brand["name"])
    return None


def _options(tree: LexborHTMLParser) -> list[str]:
    names: list[str] = []
    for item in tree.css(SEL_DETAIL_KEY_OPTION):
        if "disabled" in (item.attributes.get("class") or "").split():
            continue
        label = item.css_first("span")
        name = clean_text(label.text(separator=" ")) if label else ""
        if name:
            names.append(name)
    for label in tree.css(SEL_DETAIL_CHOICE_OPTION):
        name = _text(label)
        if name:
            names.append(name)
    return list(dict.fromkeys(names))


def _photos(tree: LexborHTMLParser) -> list[Photo]:
    urls: list[str] = []
    for img in tree.css(SEL_DETAIL_PHOTO):
        url = _strip_query(img.attributes.get("src"))
        if url and "/IMG/carimg/" in url and url not in urls:
            urls.append(url)
    return [Photo(url=u, sort_order=i) for i, u in enumerate(urls, start=1)]


def _inspection(tree: LexborHTMLParser) -> Inspection:
    frame_text = _text(tree.css_first(SEL_DETAIL_FRAME))
    frame = None
    if frame_text == "정상":
        frame = "NORMAL"
    elif frame_text:
        frame = "ABNORMAL"
    my = other = None
    history = tree.css_first(SEL_DETAIL_HISTORY)
    if history is not None:
        text = _text(history)
        if "사고 이력이 없는" in text:
            my, other = 0, 0
        else:
            my = _count_section(text, "내차피해", "상대차피해")
            other = _count_section(text, "상대차피해", None)
    return Inspection(
        frame_status=frame, accident_count=None, my_damage_count=my, other_damage_count=other
    )


DAMAGE_ENTRY_RE = re.compile(r"\d{2}\.\d{2}\.\d{2}\s+[\d,]+원")


def _count_section(text: str, start: str, end: str | None) -> int | None:
    """보험이력 영역에서 '내차피해' / '상대차피해' 아래 날짜+금액 항목 수를 센다."""
    i = text.find(start)
    if i < 0:
        return 0
    seg = text[i + len(start) :]
    if end:
        j = seg.find(end)
        seg = seg[:j] if j >= 0 else seg
    seg = seg.split("최초 보험 가입", 1)[0]
    return len(DAMAGE_ENTRY_RE.findall(seg))


def parse_detail(html: str, source_key: str) -> Detail:
    tree = LexborHTMLParser(html)
    name = _text(tree.css_first(SEL_DETAIL_NAME))
    marks = [_text(n) for n in tree.css(SEL_DETAIL_MARKS)]
    price_text = _text(tree.css_first(SEL_DETAIL_PRICE))
    if not name or not price_text:
        raise StructureChangedError(f"상세 {source_key}: 차명 또는 가격이 비어 있음")
    brand = _jsonld_brand(tree)
    maker, model, trim = split_model(name, brand)
    year_text = next((m for m in marks if "년형" in m or re.match(r"\d{2,4}년\d{1,2}월", m)), None)
    mileage = next((parse_mileage_km(m) for m in marks if m.endswith("km")), None)
    fuel_text = next((m for m in marks if map_fuel(m) or m in ("전기", "수소", "LPG")), None)
    notes = []
    if brand is None:
        notes.append("JSON-LD brand 없음: 차명 첫 단어를 제조사로 사용")
    price = parse_price_won(price_text)
    if price is None:
        notes.append(f"price_won NULL (표시: {price_text})")
    return Detail(
        source_key=source_key,
        manufacturer=maker,
        model_name=model,
        trim_name=trim,
        title=name,
        model_year=parse_model_year(year_text),
        mileage_km=mileage,
        fuel=map_fuel(fuel_text),
        fuel_text=fuel_text,
        transmission=None,  # 상세 HTML에 없음 (제원정보 팝업은 요청하지 않음)
        color=None,  # 상세 HTML에 없음
        price_won=price,
        price_text=price_text,
        options=_options(tree),
        photos=_photos(tree),
        inspection=_inspection(tree),
        html=sanitize_html(html),
        notes=notes,
    )


class KbChachachaCrawler:
    source = SOURCE

    def __init__(self, client: PoliteClient) -> None:
        self._client = client

    @staticmethod
    def make_client(**kwargs: object) -> PoliteClient:
        return PoliteClient(
            base_url=BASE_URL, referer=REFERER, disallowed_prefixes=DISALLOWED, **kwargs
        )

    def fetch_list(self, page: int) -> ListPage:
        return parse_list(self._client.get_text(LIST_PATH, params={"page": page}), page)

    def fetch_detail(self, source_key: str) -> Detail:
        if not source_key.isdigit():
            raise ValueError(f"잘못된 carSeq: {source_key}")
        html = self._client.get_text(DETAIL_PATH, params={"carSeq": source_key})
        return parse_detail(html, source_key)
