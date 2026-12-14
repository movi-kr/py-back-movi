"""D05 "값 변환" 규칙. 사이트와 무관한 정규화 함수."""

import re
from datetime import date

FUEL_MAP = {
    "가솔린": "GASOLINE",
    "디젤": "DIESEL",
    "하이브리드": "HYBRID",
    "전기": "EV",
    "LPG": "LPG",
}
TRANSMISSION_MAP = {"오토": "AUTO", "수동": "MANUAL"}
MODEL_PREFIX_WORDS = {"더", "디", "올", "뉴", "신형", "All", "New", "The"}

# 현금 판매가가 분명하지 않은 표시 (변경 사항 2026-12-15: 이 경우 price_won = NULL)
NON_CASH_PRICE_WORDS = ("리스", "승계", "렌트", "렌탈", "월")


def clean_text(text: str | None) -> str:
    return " ".join((text or "").split())


def parse_int(text: str | None) -> int | None:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else None


def parse_mileage_km(text: str | None) -> int | None:
    """'85,643km' → 85643. km 표기가 없으면 None."""
    t = clean_text(text)
    if not re.fullmatch(r"[\d,]+\s*km", t):
        return None
    return parse_int(t)


def parse_price_won(text: str | None) -> int | None:
    """'4,050 만원' → 40,500,000.

    만원 단위 숫자가 아니거나 0이거나 현금가가 아닌 표시(리스·승계 등)는 None (0 금지).
    """
    t = clean_text(text)
    if not t or any(word in t for word in NON_CASH_PRICE_WORDS):
        return None
    m = re.fullmatch(r"([\d,]+)\s*만원", t)
    if not m:
        return None
    manwon = parse_int(m.group(1))
    return manwon * 10_000 if manwon else None


def _two_digit_year(yy: int, today: date | None = None) -> int:
    today = today or date.today()
    pivot = (today.year + 1) % 100
    return 2000 + yy if yy <= pivot else 1900 + yy


def parse_model_year(text: str | None, today: date | None = None) -> int | None:
    """연형(예: 22년형)이 있으면 연형, 없으면 최초 등록 연도.

    지원 형식: '21/11식(22년형)', '21년11월(22년형)', '21/11식', '2021년식'
    """
    t = clean_text(text)
    if not t:
        return None
    m = re.search(r"(\d{2,4})년형", t)
    if m:
        y = int(m.group(1))
        return y if y >= 1900 else _two_digit_year(y, today)
    m = re.match(r"(\d{2,4})(?:/\d{1,2}식|년)", t)
    if m:
        y = int(m.group(1))
        return y if y >= 1900 else _two_digit_year(y, today)
    return None


def map_fuel(text: str | None) -> str | None:
    t = clean_text(text)
    if not t:
        return None
    if t in FUEL_MAP:
        return FUEL_MAP[t]
    if "하이브리드" in t:
        return "HYBRID"
    return None


def map_transmission(text: str | None) -> str | None:
    return TRANSMISSION_MAP.get(clean_text(text))


def split_model(title: str, manufacturer: str | None) -> tuple[str, str, str | None]:
    """차명 문자열을 (제조사, 모델, 트림)으로 나눈다.

    KB차차차 상세 HTML에는 제조사(JSON-LD brand)만 따로 있고 모델·트림은 차명 한 줄로만 나온다.
    규칙: 제조사를 앞에서 떼고, 다음 단어를 모델로 본다. 모델 바로 뒤의 괄호 단어
    (세대 표기, 예: '쏘나타 (DN8)')는 모델에 붙인다. 나머지는 트림.
    제조사가 없으면 차명 첫 단어를 제조사로 본다.
    모델 앞의 수식어('더 뉴', '디 올 뉴', '올 뉴')는 모델 이름에 포함한다 (예: '더 뉴 팰리세이드').
    """
    words = clean_text(title).split(" ")
    if manufacturer and clean_text(title).startswith(manufacturer):
        rest = clean_text(title)[len(manufacturer) :].split()
        maker = manufacturer
    else:
        maker, rest = words[0], words[1:]
    if not rest:
        return maker, maker, None
    i = 0
    while i < len(rest) - 1 and rest[i] in MODEL_PREFIX_WORDS:
        i += 1
    model = " ".join(rest[: i + 1])
    i += 1
    if i < len(rest) and rest[i].startswith("(") and rest[i].endswith(")"):
        model = f"{model} {rest[i]}"
        i += 1
    trim = " ".join(rest[i:]) or None
    return maker, model, trim
