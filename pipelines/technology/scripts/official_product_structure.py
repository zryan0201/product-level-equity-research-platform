"""Extract product identities from first-party links and explicit model columns."""

from __future__ import annotations

import re
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

from continuous_intelligence_common import normalize_text


def product_text(value: str) -> str:
    return normalize_text(re.sub(r"[\u00ae\u2122\u2120]", "", value))


def exact_product_phrase(name: str, text: str) -> bool:
    normalized = product_text(name)
    return bool(normalized and re.search(rf"(?<!\w){re.escape(normalized)}(?!\w)", product_text(text)))


def extract_structured_products(html: str, source_url: str) -> list[dict[str, str]]:
    """Require a model-named product link or an explicitly labeled product table cell."""
    # Local import keeps the parser reusable without a module-import cycle.
    from build_verified_specific_product_layer import (
        GENERIC_NAME, MARKETING_TEXT, PAGE_OR_CATEGORY_PHRASES,
        distinctive_named_product, strong_model_tokens,
    )

    soup = BeautifulSoup(html, "html.parser")
    for element in soup(["script", "style", "noscript", "svg"]):
        element.decompose()
    host = (urlparse(source_url).hostname or "").lower().removeprefix("www.")
    source_path = urlparse(source_url).path.lower()
    if re.search(r"/(?:partners?|customers?|news|blog|careers?|events?|discontinued|legacy)(?:/|$)", source_path):
        return []
    found: dict[str, dict[str, str]] = {}

    def add(name: str, quote: str, method: str, detail_url: str = "") -> None:
        name = re.sub(r"\s+", " ", name).strip()
        if not name or len(name) > 100 or len(name.split()) > 10:
            return
        if re.search(r"\b(?:discontinued|obsolete|end.of.life)\b", name, re.I):
            return
        if GENERIC_NAME.fullmatch(product_text(name)) or MARKETING_TEXT.search(name):
            return
        model = strong_model_tokens(name)
        if not model and (PAGE_OR_CATEGORY_PHRASES.search(name) or not distinctive_named_product(name)):
            return
        if not (model or distinctive_named_product(name)) or not exact_product_phrase(name, quote):
            return
        found.setdefault(product_text(name), {
            "product_name": name,
            "evidence_snippet": quote[:1800],
            "ownership_phrase": name,
            "structural_ownership_evidence": method,
            "product_detail_url": detail_url,
        })

    for link in soup.find_all("a", href=True):
        name = link.get_text(" ", strip=True)
        detail_url = urljoin(source_url, str(link["href"]))
        target = urlparse(detail_url)
        if target.scheme not in {"http", "https"} or (target.hostname or "").lower().removeprefix("www.") != host:
            continue
        if not re.search(r"/(?:products?|product-details)(?:/|$)", target.path, re.I):
            continue
        slug = product_text(unquote(target.path.rstrip("/").rsplit("/", 1)[-1]).removesuffix(".html"))
        if not name or not exact_product_phrase(name, slug):
            continue
        # Specs and compatibility references are not catalog ownership evidence.
        row = link.find_parent("tr")
        context = row or link.parent
        quote = re.sub(r"\s+", " ", context.get_text(" ", strip=True))
        if re.search(r"\b(?:compatible with|third.party|partner product|powered by)\b", quote, re.I):
            continue
        add(name, quote, "official_catalog_exact_product_link", detail_url)

    for table in soup.find_all("table"):
        header_row = next((row for row in table.find_all("tr") if row.find_all("th")), None)
        if header_row is None:
            continue
        headers = [product_text(cell.get_text(" ", strip=True)) for cell in header_row.find_all(["th", "td"], recursive=False)]
        indexes = [i for i, h in enumerate(headers) if re.fullmatch(r"(?:orderable )?(?:part number|model|model number|product|product name|device|ordering code)s?", h)]
        if not indexes:
            continue
        for row in table.find_all("tr"):
            cells = row.find_all("td", recursive=False)
            if not cells or any(cell.get("colspan") not in {None, "1"} for cell in cells):
                continue
            quote = re.sub(r"\s+", " ", row.get_text(" ", strip=True))
            for i in indexes:
                if i >= len(cells):
                    continue
                # A <br>-separated model column represents distinct orderable names.
                for name in cells[i].get_text("\n", strip=True).splitlines():
                    add(name, quote, "official_catalog_model_column")
    return list(found.values())
