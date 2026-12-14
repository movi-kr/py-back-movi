"""저장한 KB차차차 HTML(딜러 정보 제거본)로 파서를 검증한다. 네트워크를 쓰지 않는다."""

import pytest

from app.crawler.base import StructureChangedError
from app.crawler.kbchachacha import parse_detail, parse_list


@pytest.mark.parametrize("page", [1, 2])
def test_list_page_has_40_unique_listings(fixture_text, page):
    lp = parse_list(fixture_text(f"list-{page}.html"), page)
    assert lp.raw_card_count == 40
    assert len(lp.items) == 40
    assert len({i.source_key for i in lp.items}) == 40
    for item in lp.items:
        assert item.source_key.isdigit()
        assert item.title
        assert item.price_won is None or item.price_won > 0
        assert item.source_url.endswith(f"carSeq={item.source_key}")
        assert item.thumbnail_url and "?" not in item.thumbnail_url


def test_list_pages_do_not_overlap(fixture_text):
    p1 = {i.source_key for i in parse_list(fixture_text("list-1.html"), 1).items}
    p2 = {i.source_key for i in parse_list(fixture_text("list-2.html"), 2).items}
    assert not p1 & p2


def test_list_first_card_values(fixture_text):
    item = parse_list(fixture_text("list-1.html"), 1).items[0]
    assert item.source_key == "29044297"
    assert item.title == "제네시스 GV80 3.5 터보 가솔린 AWD"
    assert item.year_text == "21/11식(22년형)"
    assert item.mileage_km == 85643
    assert item.region == "경기"
    assert item.price_won == 40_500_000


def test_list_dedupes_repeated_cards(fixture_text):
    html = fixture_text("list-1.html")
    start = html.index('<div class="area')
    doubled = html[:start] + html[start:] + html[start:]  # 같은 카드가 다시 나오는 경우(스타픽 등)
    lp = parse_list(doubled, 1)
    assert lp.raw_card_count == 80
    assert len(lp.items) == 40


def test_list_without_price_is_structure_change(fixture_text):
    html = fixture_text("list-1.html").replace('class="pay"', 'class="pay-x"')
    with pytest.raises(StructureChangedError):
        parse_list(html, 1)


def test_detail_gv80(fixture_text):
    d = parse_detail(fixture_text("detail-29044297.html"), "29044297")
    assert (d.manufacturer, d.model_name, d.trim_name) == (
        "제네시스",
        "GV80",
        "3.5 터보 가솔린 AWD",
    )
    assert d.model_year == 2022
    assert d.mileage_km == 85643
    assert d.fuel == "GASOLINE"
    assert d.price_won == 40_500_000
    assert d.transmission is None and d.color is None  # 상세 HTML에 없음
    assert "내비게이션 (순정)" in d.options and "파노라마썬루프" in d.options
    assert len(d.options) == 13
    assert len(d.photos) == 20
    assert [p.sort_order for p in d.photos] == list(range(1, 21))
    assert d.inspection.frame_status == "NORMAL"
    assert (d.inspection.my_damage_count, d.inspection.other_damage_count) == (2, 2)


def test_detail_disabled_options_are_excluded(fixture_text):
    d = parse_detail(fixture_text("detail-29001610.html"), "29001610")
    assert (d.manufacturer, d.model_name, d.trim_name) == ("현대", "그랜저HG", "HG300 프라임")
    assert d.model_year == 2012
    assert d.options == [
        "통풍시트",
        "주차감지센서",
        "열선 스티어링 휠",
        "크루즈컨트롤",
        "MTS260(후방)",
    ]
    assert (d.inspection.my_damage_count, d.inspection.other_damage_count) == (1, 1)


def test_detail_without_kb_diagnosis(fixture_text):
    d = parse_detail(fixture_text("detail-28863475.html"), "28863475")
    assert d.manufacturer == "랜드로버"
    assert d.inspection.frame_status is None  # KB진단 없음 → NULL
    assert (d.inspection.my_damage_count, d.inspection.other_damage_count) == (0, 0)
    assert d.price_won == 69_900_000


def test_detail_without_name_is_structure_change(fixture_text):
    html = fixture_text("detail-29044297.html").replace('class="car-name"', 'class="x"')
    with pytest.raises(StructureChangedError):
        parse_detail(html, "29044297")
