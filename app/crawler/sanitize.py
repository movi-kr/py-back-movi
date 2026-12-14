"""원본 HTML 저장 전 정리. 딜러 이름·전화번호·주소 등 판매자 정보를 지운다 (D05).

- <script>/<style>/<noscript>/주석 제거: 스크립트 안에 판매자 번호·회원번호가 있다.
  JSON-LD(schema.org Product)는 제조사(brand)를 담고 있어 남기되,
  작성자 이름이 들어간 review는 지운다.
- 판매자 영역 제거: class에 dealer/seller가 들어간 요소, 연락처 버튼, 상담 팝업.
- 남은 텍스트의 전화번호 형태는 마스킹한다.
- 차량 번호판은 뒤 4자리를 가린다(사이트 이력 영역과 같은 방식).
"""

import json
import re

from selectolax.lexbor import LexborHTMLParser

REMOVE_TAGS = ("style", "noscript", "iframe", "template")
SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
JSONLD_KEEP_KEYS = ("@context", "@type", "name", "brand", "offers")
DEALER_SELECTORS = (
    "[class*='dealer']",
    "[class*='seller']",
    ".txt-tel",
    ".contact-btns",
    "[href^='tel:']",
)
PHONE_RE = re.compile(r"(?<![\d-])0\d{1,3}[-.\s]?\d{3,4}[-.\s]?\d{4}(?![\d-])")
PLATE_RE = re.compile(r"(\d{2,3}[가-힣])\d{4}")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def _clean_jsonld(body: str) -> str | None:
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("@type") != "Product":
        return None
    kept = {k: data[k] for k in JSONLD_KEEP_KEYS if k in data}
    return json.dumps(kept, ensure_ascii=False).replace("</", "<\\/")


def _replace_script(match: re.Match[str]) -> str:
    attrs, body = match.group(1), match.group(2)
    if "application/ld+json" in attrs:
        cleaned = _clean_jsonld(body)
        if cleaned is not None:
            return f'<script type="application/ld+json">{cleaned}</script>'
    return ""


def sanitize_html(html: str) -> str:
    """판매자 정보를 지운 HTML 문자열을 돌려준다."""
    html = SCRIPT_RE.sub(_replace_script, COMMENT_RE.sub("", html))
    tree = LexborHTMLParser(html)
    tree.strip_tags(list(REMOVE_TAGS))
    for selector in DEALER_SELECTORS:
        for node in tree.css(selector):
            node.decompose()
    out = tree.html or ""
    out = PHONE_RE.sub("[removed-phone]", out)
    return PLATE_RE.sub(r"\1XXXX", out)
