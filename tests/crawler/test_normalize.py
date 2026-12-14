from datetime import date

import pytest

from app.crawler.normalize import (
    map_fuel,
    map_transmission,
    parse_mileage_km,
    parse_model_year,
    parse_price_won,
    split_model,
)

TODAY = date(2026, 12, 15)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("4,050 만원", 40_500_000),
        ("13,990만원", 139_900_000),
        ("750 만원", 7_500_000),
        ("", None),
        (None, None),
        ("0 만원", None),  # 0 금지
        ("가격상담", None),
        ("리스승계 월 55만원", None),  # 현금 판매가가 분명하지 않음
        ("승계 1,200 만원", None),
        ("렌트 300 만원", None),
    ],
)
def test_price(text, expected):
    assert parse_price_won(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("21/11식(22년형)", 2022),  # 연형 우선
        ("23/06식(22년형)", 2022),
        ("21년11월(22년형)", 2022),
        ("21/11식", 2021),  # 연형이 없으면 최초 등록 연도
        ("99/03식", 1999),
        ("2019년식", 2019),
        (None, None),
        ("", None),
    ],
)
def test_model_year(text, expected):
    assert parse_model_year(text, TODAY) == expected


def test_mileage():
    assert parse_mileage_km("85,643km") == 85643
    assert parse_mileage_km("54km") == 54
    assert parse_mileage_km("경기") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("가솔린", "GASOLINE"),
        ("디젤", "DIESEL"),
        ("하이브리드", "HYBRID"),
        ("가솔린 하이브리드", "HYBRID"),
        ("전기", "EV"),
        ("LPG", "LPG"),
        ("수소", None),
        ("", None),
    ],
)
def test_fuel(text, expected):
    assert map_fuel(text) == expected


def test_transmission():
    assert map_transmission("오토") == "AUTO"
    assert map_transmission("수동") == "MANUAL"
    assert map_transmission("CVT") is None


@pytest.mark.parametrize(
    ("title", "maker", "expected"),
    [
        (
            "제네시스 GV80 3.5 터보 가솔린 AWD",
            "제네시스",
            ("제네시스", "GV80", "3.5 터보 가솔린 AWD"),
        ),
        (
            "현대 쏘나타 (DN8) 2.0 센슈어스 모던",
            "현대",
            ("현대", "쏘나타 (DN8)", "2.0 센슈어스 모던"),
        ),
        (
            "현대 디 올 뉴 코나(SX2) 1.6 가솔린 터보",
            None,
            ("현대", "디 올 뉴 코나(SX2)", "1.6 가솔린 터보"),
        ),
        ("현대 더 뉴 팰리세이드 2.2 디젤", None, ("현대", "더 뉴 팰리세이드", "2.2 디젤")),
        ("테슬라 Model 3 Long Range", None, ("테슬라", "Model", "3 Long Range")),
        ("기아 레이", None, ("기아", "레이", None)),
    ],
)
def test_split_model(title, maker, expected):
    assert split_model(title, maker) == expected
