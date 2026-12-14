import re

import pytest

from app.crawler.sanitize import sanitize_html

PHONE = re.compile(r"(?<![\d-])0\d{1,3}[-.\s]?\d{3,4}[-.\s]?\d{4}(?![\d-])")


def test_removes_dealer_blocks_scripts_and_phones():
    raw = """<html><body>
    <div class="car-info"><strong class="car-name">기아 레이</strong>
      <span class="car-mark">12가3456</span></div>
    <div class="dealer-info-area"><span class="txt-name">홍길동</span>
      <span class="txt-tel">0504-123-4567</span></div>
    <div class="popup-wrap popup-dealer"><p>판매자 주소 어딘가</p></div>
    <a href="tel:0212345678">전화</a>
    <p>문의 010-1234-5678</p>
    <!-- 담당 김딜러 -->
    <script>var dealerPhone = "0504-999-8888"; var memberNo = "4703480";</script>
    <script type="application/ld+json">{"@type": "Product", "name": "기아 레이",
      "brand": {"@type": "Brand", "name": "기아"},
      "review": {"author": {"name": "홍길동"}}}</script>
    </body></html>"""
    out = sanitize_html(raw)
    for leaked in ("홍길동", "판매자 주소", "김딜러", "4703480", "dealerPhone", "tel:"):
        assert leaked not in out
    assert not PHONE.search(out)
    assert "12가XXXX" in out  # 번호판 뒤 4자리 가림
    assert '"brand": {"@type": "Brand", "name": "기아"}' in out  # 제조사 정보는 유지
    assert "기아 레이" in out


@pytest.mark.parametrize(
    "name",
    [
        "list-1.html",
        "list-2.html",
        "detail-29044297.html",
        "detail-29001610.html",
        "detail-28863475.html",
    ],
)
def test_fixtures_have_no_dealer_contact(fixture_text, name):
    html = fixture_text(name)
    assert not PHONE.search(html)
    assert "txt-tel" not in html
    assert "dealer-info-area" not in html and "seller-info-area" not in html
    assert '"author"' not in html
    assert sanitize_html(html) == sanitize_html(sanitize_html(html))  # 반복 적용해도 동일
