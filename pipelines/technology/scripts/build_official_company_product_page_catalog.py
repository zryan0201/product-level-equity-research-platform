"""Discover and cache official product/solution pages for completed subsector companies."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import ssl
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import requests
import urllib3
from bs4 import BeautifulSoup

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
CACHE_DIR = BASE_DIR / "data" / "raw" / "web" / "official_company_product_pages"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
    },
]

CATALOG_FIELDS = [
    "ticker",
    "company_name",
    "company_id",
    "subsector_codes",
    "subsector_labels",
    "website_url",
    "source_url",
    "source_url_type",
    "fetch_status",
    "page_title",
    "product_name_candidates",
    "matched_existing_products",
    "matched_categories",
    "matched_terms",
    "page_score",
    "cache_html_path",
    "cache_text_path",
    "evidence_snippet",
]

PRODUCT_URL_KEYWORDS = [
    "product",
    "products",
    "solution",
    "solutions",
    "platform",
    "platforms",
    "technology",
    "technologies",
    "applications",
    "services",
    "portfolio",
    "semiconductor",
    "components",
    "connectors",
    "sensors",
    "memory",
    "ethernet",
    "optical",
    "power",
    "rf",
    "automotive",
    "data-center",
    "datacenter",
    "equipment",
    "instrument",
    "instruments",
    "test",
    "measurement",
    "metrology",
    "inspection",
    "lithography",
    "wafer",
    "automation",
    "3d",
    "additive",
    "server",
    "servers",
    "router",
    "routers",
    "switch",
    "switches",
    "storage",
    "printer",
    "printers",
    "quantum",
    "satellite",
    "peripheral",
]

PRODUCT_TEXT_KEYWORDS = [
    "accelerator",
    "gpu",
    "cpu",
    "processor",
    "soc",
    "memory",
    "dram",
    "nand",
    "ssd",
    "ethernet",
    "switch",
    "nic",
    "phy",
    "rf",
    "module",
    "connector",
    "interconnect",
    "cable",
    "antenna",
    "sensor",
    "pcb",
    "inverter",
    "microinverter",
    "fuse",
    "oscillator",
    "crystal",
    "laser",
    "optical",
    "photonic",
    "substrate",
    "ceramic",
    "tracker",
    "software",
    "platform",
    "equipment",
    "instrument",
    "measurement",
    "metrology",
    "inspection",
    "lithography",
    "wafer",
    "automation",
    "machine vision",
    "3d printing",
    "additive manufacturing",
    "server",
    "servers",
    "router",
    "routers",
    "switch",
    "switches",
    "storage",
    "printer",
    "printers",
    "quantum",
    "satellite",
    "peripheral",
]

GENERIC_CANDIDATE_TEXT = {
    "products",
    "product",
    "solutions",
    "solution",
    "technologies",
    "technology",
    "applications",
    "services",
    "portfolio",
    "home",
    "company",
    "about",
    "contact",
    "investors",
}


def build_official_company_product_page_catalog(
    *,
    max_pages_per_company: int = 4,
    max_companies: int | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Build an official product-page catalog for completed subsector companies."""
    companies = load_completed_company_universe()
    if max_companies is not None:
        companies = companies[:max_companies]

    records: list[dict[str, str]] = []
    company_results = []
    for index, company in enumerate(companies, start=1):
        website = discover_official_website(company, refresh=refresh)
        page_urls = discover_product_page_urls(company, website, max_pages_per_company=max_pages_per_company, refresh=refresh)
        page_records = [
            fetch_and_score_product_page(company, website, page_url, refresh=refresh)
            for page_url in page_urls
        ]
        page_records = [record for record in page_records if float(record.get("page_score") or 0) > 0]
        records.extend(page_records)
        company_results.append(
            {
                "ticker": company["ticker"],
                "company_name": company["company_name"],
                "website_url": website.get("website_url", ""),
                "website_discovery_status": website.get("status", ""),
                "candidate_page_count": len(page_urls),
                "kept_page_count": len(page_records),
            }
        )
        if index % 5 == 0:
            print(f"Processed {index}/{len(companies)} companies; kept {len(records)} product pages.", flush=True)

    payload = {
        "catalog_id": "technology_hardware_completed_subsectors_official_company_product_page_catalog_v1",
        "status": "generated",
        "company_count": len(companies),
        "companies_with_website": sum(1 for item in company_results if item.get("website_url")),
        "companies_with_kept_product_pages": len({record["ticker"] for record in records}),
        "product_page_record_count": len(records),
        "fetch_status_counts": dict(Counter(record["fetch_status"] for record in records)),
        "source_url_type_counts": dict(Counter(record["source_url_type"] for record in records)),
        "company_results": company_results,
        "records": records,
    }
    write_json(SECTOR_DIR / "outputs" / "official_company_product_page_catalog.json", payload)
    write_csv(SECTOR_DIR / "outputs" / "official_company_product_page_catalog.csv", records, CATALOG_FIELDS)
    return payload


def load_completed_company_universe() -> list[dict[str, Any]]:
    """Load companies from completed subsector named-product layers."""
    companies: dict[str, dict[str, Any]] = {}
    products_by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    subsectors_by_ticker: dict[str, set[str]] = defaultdict(set)
    labels_by_ticker: dict[str, set[str]] = defaultdict(set)
    for config in SUBSECTORS:
        payload = load_json(config["dir"] / "outputs" / "named_product_layer.json")
        for record in payload.get("records", []):
            ticker = record.get("ticker", "").upper()
            if not ticker:
                continue
            companies.setdefault(
                ticker,
                {
                    "ticker": ticker,
                    "company_name": record.get("company_name", ""),
                    "company_id": record.get("company_id", ""),
                },
            )
            products_by_ticker[ticker].append(record)
            subsectors_by_ticker[ticker].add(config["code"])
            labels_by_ticker[ticker].add(config["label"])

    output = []
    for ticker, company in sorted(companies.items()):
        company = dict(company)
        company["named_products"] = products_by_ticker[ticker]
        company["subsector_codes"] = sorted(subsectors_by_ticker[ticker])
        company["subsector_labels"] = sorted(labels_by_ticker[ticker])
        output.append(company)
    return output


def discover_official_website(company: dict[str, Any], refresh: bool) -> dict[str, str]:
    """Discover a company's official website from StockAnalysis company page."""
    ticker = company["ticker"].lower()
    cache_dir = CACHE_DIR / company["ticker"] / "_discovery"
    cache_path = cache_dir / "stockanalysis_company.html"
    source_url = f"https://stockanalysis.com/stocks/{ticker}/company/"
    html_text, status = fetch_text(source_url, cache_path, refresh=refresh)
    if not html_text:
        return {"website_url": "", "status": status, "source_url": source_url}

    soup = BeautifulSoup(html_text, "html.parser")
    official_candidates = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href", "")
        text = " ".join(anchor.get_text(" ").split())
        parsed = urllib.parse.urlparse(href)
        if parsed.scheme not in {"http", "https"}:
            continue
        host = parsed.netloc.lower()
        if "stockanalysis.com" in host or "sec.gov" in host:
            continue
        if looks_like_official_site(company, href, text):
            official_candidates.append(href)

    website_url = canonical_homepage(official_candidates[0]) if official_candidates else ""
    return {"website_url": website_url, "status": "discovered" if website_url else "not_found", "source_url": source_url}


def looks_like_official_site(company: dict[str, Any], href: str, text: str) -> bool:
    """Return whether a link is likely the company's official website."""
    host = urllib.parse.urlparse(href).netloc.lower()
    if not host:
        return False
    if any(blocked in host for blocked in ["linkedin", "twitter", "facebook", "youtube", "sec.gov", "wikipedia"]):
        return False
    company_tokens = {
        token
        for token in re.findall(r"[a-z0-9]+", company.get("company_name", "").lower())
        if token not in {"inc", "corp", "corporation", "company", "limited", "ltd", "plc", "holdings", "technology", "technologies"}
    }
    ticker = company["ticker"].lower()
    host_compact = host.replace("-", "").replace(".", "")
    if ticker in host_compact:
        return True
    if text and "." in text and not text.lower().endswith(".pdf"):
        return True
    return any(len(token) >= 4 and token in host_compact for token in company_tokens)


def canonical_homepage(url: str) -> str:
    """Return scheme + hostname homepage."""
    parsed = urllib.parse.urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}/"


def discover_product_page_urls(
    company: dict[str, Any],
    website: dict[str, str],
    *,
    max_pages_per_company: int,
    refresh: bool,
) -> list[dict[str, str]]:
    """Discover candidate product/solution URLs from homepage and common paths."""
    homepage = website.get("website_url", "")
    if not homepage:
        return []

    candidates: dict[str, str] = {}
    homepage_cache = CACHE_DIR / company["ticker"] / "homepage.html"
    homepage_html, status = fetch_text(homepage, homepage_cache, refresh=refresh)
    if homepage_html:
        for href, source_type in extract_product_links(homepage_html, homepage):
            candidates[href] = source_type

    if len(candidates) < max_pages_per_company:
        for path in common_product_paths(company)[:4]:
            candidates[urllib.parse.urljoin(homepage, path)] = "common_path_fallback"

    scored = [
        (score_url(company, url), url, source_type)
        for url, source_type in candidates.items()
        if same_site(homepage, url)
    ]
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [
        {"url": url, "source_url_type": source_type}
        for score, url, source_type in scored
        if score > 0
    ][:max_pages_per_company]


def common_product_paths(company: dict[str, Any]) -> list[str]:
    """Return common official product paths to try."""
    paths = [
        "/products/",
        "/product/",
        "/solutions/",
        "/platforms/",
        "/technologies/",
        "/technology/",
        "/applications/",
        "/services/",
        "/products-and-services/",
        "/our-products/",
    ]
    lanes = {record.get("product_lane", "") for record in company.get("named_products", [])}
    if "connectors_interconnect_and_cabling" in lanes:
        paths.extend(["/products/connectors/", "/products/interconnect/", "/products/cable-assemblies/"])
    if "memory_and_storage_semiconductors" in lanes:
        paths.extend(["/products/memory/", "/products/storage/", "/products/ssd/"])
    if "connectivity_rf_optical_semiconductors" in lanes:
        paths.extend(["/products/ethernet/", "/products/optical/", "/products/rf/"])
    if "power_conversion_energy_electronics" in lanes:
        paths.extend(["/products/power/", "/products/solar/"])
    return paths


def extract_product_links(html_text: str, homepage: str) -> list[tuple[str, str]]:
    """Extract product-like internal links from homepage HTML."""
    soup = BeautifulSoup(html_text, "html.parser")
    links = []
    for anchor in soup.find_all("a", href=True):
        href = urllib.parse.urljoin(homepage, anchor.get("href", ""))
        text = " ".join(anchor.get_text(" ").split()).lower()
        href_lower = href.lower()
        if any(keyword in href_lower or keyword in text for keyword in PRODUCT_URL_KEYWORDS):
            links.append((strip_url_fragment(href), "homepage_link"))
    return links


def fetch_and_score_product_page(
    company: dict[str, Any],
    website: dict[str, str],
    page_url: dict[str, str],
    *,
    refresh: bool,
) -> dict[str, str]:
    """Fetch one product page, score it against company products, and build catalog row."""
    url = page_url["url"]
    slug = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    cache_dir = CACHE_DIR / company["ticker"]
    html_path = cache_dir / f"{slug}.html"
    text_path = cache_dir / f"{slug}.txt"
    html_text, status = fetch_text(url, html_path, refresh=refresh)
    text = extract_text(html_text) if html_text else ""
    if text:
        text_path.write_text(text, encoding="utf-8")

    score, matched_products, matched_terms, matched_categories = score_page_against_company_products(company, url, text)
    product_candidates = extract_product_name_candidates(html_text, text, matched_terms)
    snippet = evidence_snippet(text, matched_terms)
    return {
        "ticker": company["ticker"],
        "company_name": company.get("company_name", ""),
        "company_id": company.get("company_id", ""),
        "subsector_codes": " | ".join(company.get("subsector_codes", [])),
        "subsector_labels": " | ".join(company.get("subsector_labels", [])),
        "website_url": website.get("website_url", ""),
        "source_url": url,
        "source_url_type": page_url.get("source_url_type", ""),
        "fetch_status": status,
        "page_title": page_title(html_text),
        "product_name_candidates": " | ".join(product_candidates[:8]),
        "matched_existing_products": " | ".join(matched_products[:12]),
        "matched_categories": " | ".join(matched_categories[:12]),
        "matched_terms": " | ".join(matched_terms[:16]),
        "page_score": f"{score:.4f}",
        "cache_html_path": str(html_path.relative_to(BASE_DIR)) if html_path.exists() else "",
        "cache_text_path": str(text_path.relative_to(BASE_DIR)) if text_path.exists() else "",
        "evidence_snippet": snippet,
    }


def score_page_against_company_products(
    company: dict[str, Any],
    url: str,
    text: str,
) -> tuple[float, list[str], list[str], list[str]]:
    """Score official page relevance against the company's existing product layer."""
    lower_text = f"{url.lower()} {text.lower()}"
    matched_products = []
    matched_terms = []
    matched_categories = []
    for product in company.get("named_products", []):
        product_name = product.get("product_name", "")
        product_terms = product_match_terms(product)
        hits = [term for term in product_terms if term and term in lower_text]
        if hits:
            matched_products.append(product_name)
            matched_terms.extend(hits)
            if product.get("product_lane_label"):
                matched_categories.append(product.get("product_lane_label", ""))

    url_bonus = 0.15 if any(keyword in url.lower() for keyword in PRODUCT_URL_KEYWORDS) else 0
    score = min(1.0, 0.18 * len(set(matched_products)) + 0.04 * len(set(matched_terms)) + url_bonus)
    return score, dedupe(matched_products), dedupe(matched_terms), dedupe(matched_categories)


def product_match_terms(product: dict[str, Any]) -> list[str]:
    """Return terms used to match official pages to existing product records."""
    terms = []
    for source in [product.get("product_name", ""), product.get("matched_terms", ""), product.get("product_lane_label", "")]:
        for token in re.split(r"\s*\|\s*|,|/| and ", str(source or "")):
            clean = " ".join(token.lower().split())
            if len(clean) >= 4 and clean not in GENERIC_CANDIDATE_TEXT:
                terms.append(clean)
    for keyword in PRODUCT_TEXT_KEYWORDS:
        if keyword in str(product.get("product_name", "")).lower():
            terms.append(keyword)
    return dedupe(terms)


def extract_product_name_candidates(html_text: str, text: str, matched_terms: list[str]) -> list[str]:
    """Extract product-like candidate names from page title/headings/links."""
    candidates = []
    if html_text:
        soup = BeautifulSoup(html_text, "html.parser")
        for selector in ["title", "h1", "h2", "h3", "a"]:
            for node in soup.find_all(selector):
                candidate = clean_candidate_text(node.get_text(" "))
                if candidate and is_product_candidate(candidate, matched_terms):
                    candidates.append(candidate)
    for sentence in re.split(r"[.;|]", text[:3000]):
        candidate = clean_candidate_text(sentence)
        if candidate and is_product_candidate(candidate, matched_terms):
            candidates.append(candidate)
    return dedupe(candidates)


def is_product_candidate(candidate: str, matched_terms: list[str]) -> bool:
    """Return whether a text fragment looks like a product/product-family name."""
    normalized = " ".join(candidate.lower().split())
    if normalized in GENERIC_CANDIDATE_TEXT:
        return False
    if len(candidate) < 4 or len(candidate) > 110:
        return False
    if sum(ch.isalpha() for ch in candidate) < 3:
        return False
    if any(term and term in normalized for term in matched_terms):
        return True
    return any(keyword in normalized for keyword in PRODUCT_TEXT_KEYWORDS)


def clean_candidate_text(value: str) -> str:
    """Clean candidate product text."""
    value = html.unescape(" ".join(str(value or "").split()))
    value = re.sub(r"\s+[-|]\s+.*$", "", value).strip()
    return value.strip(" .,:;")


def fetch_text(url: str, cache_path: Path, *, refresh: bool) -> tuple[str, str]:
    """Fetch URL with cache and SSL fallback."""
    if cache_path.exists() and not refresh:
        return cache_path.read_text(encoding="utf-8", errors="ignore"), "cached"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0 product-mapping-research/1.0"}
    try:
        response = requests.get(url, headers=headers, timeout=2.5)
        response.raise_for_status()
        cache_path.write_text(response.text, encoding="utf-8", errors="ignore")
        return response.text, "fetched"
    except requests.exceptions.SSLError as exc:
        try:
            response = requests.get(url, headers=headers, timeout=2.5, verify=False)
            response.raise_for_status()
            cache_path.write_text(response.text, encoding="utf-8", errors="ignore")
            return response.text, "fetched_unverified_ssl"
        except requests.RequestException:
            return "", f"fetch_failed:{type(exc).__name__}"
    except requests.RequestException as exc:
        return "", f"fetch_failed:{type(exc).__name__}"


def extract_text(html_text: str) -> str:
    """Extract readable compact text from HTML."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    return " ".join(soup.get_text(" ").split())


def page_title(html_text: str) -> str:
    """Extract HTML page title."""
    if not html_text:
        return ""
    soup = BeautifulSoup(html_text, "html.parser")
    return " ".join((soup.title.get_text(" ") if soup.title else "").split())


def evidence_snippet(text: str, terms: list[str]) -> str:
    """Return a compact evidence snippet."""
    lower = text.lower()
    for term in terms:
        index = lower.find(term.lower())
        if index >= 0:
            return " ".join(text[max(0, index - 180) : index + 420].split())
    return " ".join(text[:500].split())


def score_url(company: dict[str, Any], url: str) -> float:
    """Score product-page URL candidates."""
    lower = url.lower()
    score = sum(1 for keyword in PRODUCT_URL_KEYWORDS if keyword in lower)
    lanes = " ".join(record.get("product_lane_label", "") for record in company.get("named_products", [])).lower()
    score += sum(1 for keyword in PRODUCT_TEXT_KEYWORDS if keyword in lower and keyword in lanes)
    return float(score)


def same_site(homepage: str, url: str) -> bool:
    """Return whether URL stays on the official company site."""
    return urllib.parse.urlparse(homepage).netloc.lower() == urllib.parse.urlparse(url).netloc.lower()


def strip_url_fragment(url: str) -> str:
    """Strip URL fragment and query noise."""
    parsed = urllib.parse.urlparse(url)
    return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))


def dedupe(values: list[str]) -> list[str]:
    """Dedupe compact strings."""
    output = []
    seen = set()
    for value in values:
        clean = " ".join(str(value or "").split())
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            output.append(clean)
    return output


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-pages-per-company", type=int, default=4)
    parser.add_argument("--max-companies", type=int, default=None)
    parser.add_argument("--refresh", action="store_true")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_official_company_product_page_catalog(
        max_pages_per_company=args.max_pages_per_company,
        max_companies=args.max_companies,
        refresh=args.refresh,
    )
    print("Official company product page catalog written.")
    print(
        f"{payload['companies_with_kept_product_pages']}/{payload['company_count']} companies with kept product pages; "
        f"{payload['product_page_record_count']} product page records"
    )


if __name__ == "__main__":
    main()
