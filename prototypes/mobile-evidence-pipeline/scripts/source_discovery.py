"""Prompt-driven discovery of official company sources and recent SEC filings."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urljoin, urlparse
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import DISCOVERY_CACHE_DIR
from scripts.sec_filing_loader import discover_recent_filings
from scripts.utils_io import load_json, write_json

DISCOVERY_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

DEFAULT_PROMPT = "10-K 10-Q investor presentation product pages earnings materials press releases"

BASELINE_SOURCE_TYPES = {
    "company_homepage",
    "investor_relations_homepage",
    "annual_reports_index",
}

DEFAULT_REQUESTED_SOURCE_TYPES = {
    *BASELINE_SOURCE_TYPES,
    "sec_filing_10k",
    "sec_filing_10q",
    "investor_presentation",
    "earnings_presentation",
    "earnings_call_transcript",
    "product_page",
    "press_release",
}

PROMPT_TYPE_RULES = {
    "10-k": {"sec_filing_10k", "annual_reports_index"},
    "10k": {"sec_filing_10k", "annual_reports_index"},
    "annual report": {"sec_filing_10k", "annual_reports_index"},
    "10-q": {"sec_filing_10q"},
    "10q": {"sec_filing_10q"},
    "quarterly": {"sec_filing_10q", "earnings_presentation"},
    "earnings": {"earnings_presentation", "earnings_call_transcript", "press_release", "sec_filing_8k"},
    "results": {"earnings_presentation", "press_release", "sec_filing_8k"},
    "transcript": {"earnings_call_transcript"},
    "investor": {"investor_relations_homepage", "investor_presentation", "annual_reports_index"},
    "presentation": {"investor_presentation", "earnings_presentation"},
    "product": {"product_page"},
    "products": {"product_page"},
    "product pages": {"product_page"},
    "press": {"press_release"},
    "news": {"press_release"},
}

TYPE_ROLE_MAP = {
    "company_homepage": ["company_header"],
    "investor_relations_homepage": ["company_header"],
    "annual_reports_index": ["company_header"],
    "sec_filing_10k": ["company_header", "segment_extraction", "product_extraction"],
    "sec_filing_10q": ["company_header", "product_extraction"],
    "sec_filing_8k": ["company_header", "product_extraction"],
    "investor_presentation": ["company_header", "product_extraction"],
    "earnings_presentation": ["product_extraction"],
    "earnings_call_transcript": ["product_extraction"],
    "press_release": ["product_extraction"],
    "product_index": ["product_extraction"],
    "product_page": ["product_extraction"],
}

TYPE_CAPS = {
    "company_homepage": 1,
    "investor_relations_homepage": 1,
    "annual_reports_index": 2,
    "sec_filing_10k": 1,
    "sec_filing_10q": 2,
    "sec_filing_8k": 2,
    "investor_presentation": 3,
    "earnings_presentation": 4,
    "earnings_call_transcript": 4,
    "press_release": 6,
    "product_index": 2,
    "product_page": 20,
}

DOCUMENT_EXTENSIONS = {
    ".pdf",
    ".ppt",
    ".pptx",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
}
NON_HTML_ASSET_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
    ".webp",
    ".css",
    ".js",
    ".ico",
    ".zip",
    ".xml",
    ".txt",
    ".json",
}
FOLLOW_KEYWORDS = (
    "investor",
    "financial",
    "annual",
    "quarter",
    "earnings",
    "results",
    "presentation",
    "transcript",
    "products",
    "product",
    "solutions",
    "newsroom",
    "news",
    "press",
)

NON_PRODUCT_PATH_PARTS = {
    "about",
    "blog",
    "careers",
    "community",
    "contact",
    "docs",
    "events",
    "events-and-presentations",
    "financials",
    "help",
    "investor",
    "investors",
    "legal",
    "login",
    "news",
    "newsroom",
    "overview",
    "press",
    "press-releases",
    "privacy",
    "security",
    "signin",
    "sign-in",
    "support",
    "terms",
}


def discover_company_sources(
    *,
    company_id: str,
    company_name: str,
    ticker: str | None = None,
    official_domains: list[str],
    prompt: str = DEFAULT_PROMPT,
    refresh: bool = False,
    max_pages: int = 40,
    max_depth: int = 2,
    max_sitemap_urls_per_domain: int = 250,
    cache_dir: str | Path = DISCOVERY_CACHE_DIR,
) -> dict[str, Any]:
    """Discover official sources for a company from SEC and official web domains."""
    normalized_domains = normalize_domains(official_domains)
    prompt_profile = build_prompt_profile(prompt)

    session = requests.Session()
    seed_urls = build_seed_urls(normalized_domains)
    sitemap_candidates, sitemap_summary = discover_sitemap_candidates(
        normalized_domains,
        refresh=refresh,
        max_urls_per_domain=max_sitemap_urls_per_domain,
        cache_dir=cache_dir,
        session=session,
    )
    crawled_pages, crawl_candidates = crawl_official_pages(
        seed_urls,
        allowed_domains=normalized_domains,
        prompt_profile=prompt_profile,
        refresh=refresh,
        max_pages=max_pages,
        max_depth=max_depth,
        cache_dir=cache_dir,
        session=session,
    )

    homepage_candidates = [
        build_seed_candidate(homepage_url_for_domain(domain), company_name)
        for domain in normalized_domains
    ]

    aggregated_candidates = aggregate_candidates(
        homepage_candidates + sitemap_candidates + crawl_candidates
    )
    web_sources = build_web_source_entries(
        company_id=company_id,
        company_name=company_name,
        aggregated_candidates=aggregated_candidates,
        prompt_profile=prompt_profile,
        allowed_domains=normalized_domains,
        refresh=refresh,
        cache_dir=cache_dir,
        session=session,
    )

    sec_sources: list[dict[str, Any]] = []
    sec_error = ""
    if ticker:
        try:
            sec_sources = build_sec_source_entries(
                company_id=company_id,
                company_name=company_name,
                ticker=ticker,
                prompt_profile=prompt_profile,
                refresh=refresh,
            )
        except Exception as exc:  # pragma: no cover - exercised through CLI/network
            sec_error = str(exc)

    sources = deduplicate_source_entries(sec_sources + web_sources)
    source_counts = Counter(source["type"] for source in sources)

    return {
        "company_id": company_id,
        "company_name": company_name,
        "ticker": ticker.upper() if ticker else "",
        "prompt": prompt,
        "requested_source_types": sorted(prompt_profile["requested_source_types"]),
        "official_domains": normalized_domains,
        "discovered_at": datetime.now(timezone.utc).isoformat(),
        "source_count": len(sources),
        "source_counts_by_type": dict(sorted(source_counts.items())),
        "crawl_summary": {
            "seed_url_count": len(seed_urls),
            "sitemap_candidate_count": len(sitemap_candidates),
            "crawled_page_count": len(crawled_pages),
            "aggregated_candidate_count": len(aggregated_candidates),
            "sec_error": sec_error,
            "sitemaps_by_domain": sitemap_summary,
        },
        "sources": sources,
    }


def build_prompt_profile(prompt: str) -> dict[str, Any]:
    """Parse the prompt into tokens and requested source types."""
    normalized_prompt = " ".join(prompt.lower().split())
    tokens = {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9\-]+", normalized_prompt)
        if len(token) > 1
    }
    requested_source_types = set()

    for phrase, source_types in PROMPT_TYPE_RULES.items():
        if phrase in normalized_prompt:
            requested_source_types.update(source_types)

    if not requested_source_types:
        requested_source_types = set(DEFAULT_REQUESTED_SOURCE_TYPES)

    requested_source_types.update(BASELINE_SOURCE_TYPES)
    return {
        "normalized_prompt": normalized_prompt,
        "tokens": tokens,
        "requested_source_types": requested_source_types,
    }


def build_seed_urls(official_domains: list[str]) -> list[str]:
    """Build a baseline set of crawl seed URLs from official domains."""
    seeds: list[str] = []

    for index, domain in enumerate(official_domains):
        homepage = homepage_url_for_domain(domain)
        seeds.append(homepage)
        seeds.extend(
            [
                urljoin(homepage, "/products"),
                urljoin(homepage, "/solutions"),
                urljoin(homepage, "/about/newsroom/press-releases"),
            ]
        )
        if index == 0 and domain.count(".") == 1:
            for investor_host in (f"https://investor.{domain}/", f"https://investors.{domain}/"):
                seeds.append(investor_host)
                seeds.extend(
                    [
                        urljoin(investor_host, "/financials"),
                        urljoin(investor_host, "/financials/latest-annual-reports"),
                        urljoin(investor_host, "/events-and-presentations"),
                        urljoin(investor_host, "/overview"),
                    ]
                )

    return unique_urls(seeds)


def discover_sitemap_candidates(
    official_domains: list[str],
    *,
    refresh: bool,
    max_urls_per_domain: int,
    cache_dir: str | Path,
    session: requests.Session,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Collect candidate URLs from official sitemap files."""
    candidates: list[dict[str, Any]] = []
    summary: dict[str, int] = {}

    for domain in official_domains:
        entries = collect_sitemap_urls_for_domain(
            domain,
            refresh=refresh,
            max_urls=max_urls_per_domain,
            cache_dir=cache_dir,
            session=session,
            official_domains=official_domains,
        )
        summary[domain] = len(entries)
        for entry in entries:
            candidates.append(
                {
                    "url": entry["url"],
                    "title": entry.get("title", ""),
                    "anchor_texts": [],
                    "discovered_via": [f"sitemap:{domain}"],
                    "last_modified": entry.get("last_modified", ""),
                }
            )

    return candidates, summary


def collect_sitemap_urls_for_domain(
    domain: str,
    *,
    refresh: bool,
    max_urls: int,
    cache_dir: str | Path,
    session: requests.Session,
    official_domains: list[str],
) -> list[dict[str, str]]:
    """Resolve and parse sitemap URLs for one domain."""
    sitemap_urls = []

    robots_url = urljoin(homepage_url_for_domain(domain), "/robots.txt")
    robots_record = _cached_get(
        robots_url,
        refresh=refresh,
        cache_dir=cache_dir,
        session=session,
    )
    if robots_record.get("status_code") == 200:
        sitemap_urls.extend(
            line.split(":", 1)[1].strip()
            for line in robots_record.get("text", "").splitlines()
            if line.lower().startswith("sitemap:")
        )

    sitemap_urls.append(urljoin(homepage_url_for_domain(domain), "/sitemap.xml"))
    queue = deque(unique_urls(sitemap_urls))
    visited: set[str] = set()
    discovered: list[dict[str, str]] = []

    while queue and len(discovered) < max_urls and len(visited) < 20:
        sitemap_url = queue.popleft()
        normalized_sitemap_url = normalize_url(sitemap_url)
        if normalized_sitemap_url in visited:
            continue
        visited.add(normalized_sitemap_url)

        try:
            record = _cached_get(
                normalized_sitemap_url,
                refresh=refresh,
                cache_dir=cache_dir,
                session=session,
            )
            if record.get("status_code") != 200:
                continue
            payload = ElementTree.fromstring(record["text"])
        except Exception:
            continue

        namespace = _xml_namespace(payload.tag)
        loc_tag = f".//{namespace}loc" if namespace else ".//loc"
        lastmod_tag = f".//{namespace}lastmod" if namespace else ".//lastmod"
        if payload.tag.endswith("sitemapindex"):
            for node in payload.findall(f".//{namespace}sitemap" if namespace else ".//sitemap"):
                loc = node.findtext(loc_tag)
                if loc:
                    queue.append(loc.strip())
            continue

        for node in payload.findall(f".//{namespace}url" if namespace else ".//url"):
            loc = node.findtext(loc_tag)
            if not loc:
                continue
            candidate_url = normalize_url(loc.strip())
            if not is_allowed_url(candidate_url, official_domains):
                continue
            last_modified = node.findtext(lastmod_tag, default="").strip()
            discovered.append(
                {
                    "url": candidate_url,
                    "last_modified": last_modified,
                    "title": title_from_url(candidate_url),
                }
            )
            if len(discovered) >= max_urls:
                break

    return discovered


def crawl_official_pages(
    seed_urls: list[str],
    *,
    allowed_domains: list[str],
    prompt_profile: dict[str, Any],
    refresh: bool,
    max_pages: int,
    max_depth: int,
    cache_dir: str | Path,
    session: requests.Session,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Crawl official pages and collect candidate source links."""
    visited: set[str] = set()
    queue = deque((normalize_url(url), 0, "") for url in seed_urls)
    pages: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []

    while queue and len(pages) < max_pages:
        url, depth, parent_url = queue.popleft()
        if url in visited or not is_allowed_url(url, allowed_domains):
            continue
        if not is_html_like(url):
            continue
        visited.add(url)

        try:
            page = fetch_discovery_page(
                url,
                refresh=refresh,
                cache_dir=cache_dir,
                session=session,
                allowed_domains=allowed_domains,
            )
        except Exception:
            continue

        page["depth"] = depth
        pages.append(page)
        candidates.append(
            {
                "url": page["final_url"],
                "title": page["title"],
                "anchor_texts": [page["title"]] if page["title"] else [],
                "discovered_via": [f"crawl_page:{depth}"],
                "last_modified": "",
            }
        )

        for link in page["links"]:
            candidate = {
                "url": link["url"],
                "title": link["anchor_text"],
                "anchor_texts": [link["anchor_text"]] if link["anchor_text"] else [],
                "discovered_via": [f"crawl_link:{depth}"],
                "last_modified": "",
            }
            candidates.append(candidate)

            if depth >= max_depth:
                continue
            if should_follow_link(link["url"], link["anchor_text"], prompt_profile):
                queue.append((link["url"], depth + 1, parent_url or url))

    return pages, candidates


def fetch_discovery_page(
    url: str,
    *,
    refresh: bool,
    cache_dir: str | Path,
    session: requests.Session,
    allowed_domains: list[str],
) -> dict[str, Any]:
    """Fetch one page and extract links using direct HTML or markdown proxy fallback."""
    errors: list[str] = []

    try:
        direct_record = _cached_get(
            url,
            refresh=refresh,
            cache_dir=cache_dir,
            session=session,
        )
        content_type = direct_record.get("content_type", "")
        if "html" in content_type.lower() or "<html" in direct_record.get("text", "").lower():
            return parse_html_discovery_page(direct_record, allowed_domains)
        raise ValueError(f"Non-HTML content type: {content_type or 'unknown'}")
    except Exception as exc:
        errors.append(f"direct_html: {exc}")

    proxy_url = build_proxy_url(url)
    proxy_record = _cached_get(
        proxy_url,
        refresh=refresh,
        cache_dir=cache_dir,
        session=session,
    )
    page = parse_markdown_discovery_page(proxy_record, original_url=url, allowed_domains=allowed_domains)
    page["fetch_errors"] = errors
    return page


def parse_html_discovery_page(
    record: dict[str, Any],
    allowed_domains: list[str],
) -> dict[str, Any]:
    """Parse discovery metadata from HTML."""
    html = record.get("text", "")
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    links = []

    for tag in soup.select("a[href]"):
        raw_href = tag.get("href", "")
        href = normalize_url(urljoin(record["final_url"], raw_href))
        if not href or not is_allowed_url(href, allowed_domains):
            continue
        if is_ignored_asset(href):
            continue
        anchor_text = " ".join(tag.get_text(" ", strip=True).split())
        links.append({"url": href, "anchor_text": anchor_text})

    return {
        "fetch_method": "direct_html",
        "url": record["url"],
        "final_url": record["final_url"],
        "title": title,
        "links": deduplicate_links(links),
    }


def parse_markdown_discovery_page(
    record: dict[str, Any],
    *,
    original_url: str,
    allowed_domains: list[str],
) -> dict[str, Any]:
    """Parse discovery metadata from proxy markdown."""
    text = record.get("text", "")
    title = extract_prefixed_value(text, "Title:")
    raw_urls = re.findall(r"https?://[^\s<>)\]]+", text)
    links = []
    for raw_url in raw_urls:
        url = normalize_url(raw_url.rstrip(".,);]"))
        if not url or not is_allowed_url(url, allowed_domains):
            continue
        if is_ignored_asset(url):
            continue
        links.append({"url": url, "anchor_text": ""})

    return {
        "fetch_method": "proxy_markdown",
        "url": original_url,
        "final_url": original_url,
        "title": title,
        "links": deduplicate_links(links),
    }


def aggregate_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge repeated candidate URLs discovered through different paths."""
    merged: dict[str, dict[str, Any]] = {}

    for candidate in candidates:
        url = normalize_url(candidate.get("url", ""))
        if not url:
            continue
        bucket = merged.setdefault(
            url,
            {
                "url": url,
                "titles": set(),
                "anchor_texts": set(),
                "discovered_via": set(),
                "last_modified": "",
            },
        )
        title = " ".join(str(candidate.get("title", "")).split()).strip()
        if title:
            bucket["titles"].add(title)
        for anchor_text in candidate.get("anchor_texts", []):
            cleaned = " ".join(str(anchor_text).split()).strip()
            if cleaned:
                bucket["anchor_texts"].add(cleaned)
        for discovered_via in candidate.get("discovered_via", []):
            bucket["discovered_via"].add(discovered_via)
        if candidate.get("last_modified") and not bucket["last_modified"]:
            bucket["last_modified"] = candidate["last_modified"]

    aggregated = []
    for item in merged.values():
        aggregated.append(
            {
                "url": item["url"],
                "titles": sorted(item["titles"]),
                "anchor_texts": sorted(item["anchor_texts"]),
                "discovered_via": sorted(item["discovered_via"]),
                "last_modified": item["last_modified"],
            }
        )

    return aggregated


def build_web_source_entries(
    *,
    company_id: str,
    company_name: str,
    aggregated_candidates: list[dict[str, Any]],
    prompt_profile: dict[str, Any],
    allowed_domains: list[str],
    refresh: bool,
    cache_dir: str | Path,
    session: requests.Session,
) -> list[dict[str, Any]]:
    """Classify, score, and select web-discovered source entries."""
    scored_entries = []

    for candidate in aggregated_candidates:
        candidate = maybe_enrich_candidate(
            candidate,
            refresh=refresh,
            cache_dir=cache_dir,
            session=session,
            allowed_domains=allowed_domains,
        )
        source_type = classify_source_type(candidate)
        if source_type == "other":
            continue

        score, reasons = score_candidate(candidate, source_type, prompt_profile)
        if score <= 0 and source_type not in BASELINE_SOURCE_TYPES:
            continue

        scored_entries.append(
            create_source_entry(
                company_id=company_id,
                company_name=company_name,
                candidate=candidate,
                source_type=source_type,
                score=score,
                reasons=reasons,
            )
        )

    scored_entries.sort(
        key=lambda item: (
            item["discovery_score"],
            item["date"],
            item["title"],
        ),
        reverse=True,
    )

    selected: list[dict[str, Any]] = []
    counts: defaultdict[str, int] = defaultdict(int)
    seen_urls: set[str] = set()

    for entry in scored_entries:
        if entry["url"] in seen_urls:
            continue
        source_type = entry["type"]
        if counts[source_type] >= TYPE_CAPS.get(source_type, 5):
            continue
        selected.append(entry)
        counts[source_type] += 1
        seen_urls.add(entry["url"])

    return selected


def build_sec_source_entries(
    *,
    company_id: str,
    company_name: str,
    ticker: str,
    prompt_profile: dict[str, Any],
    refresh: bool,
) -> list[dict[str, Any]]:
    """Build source entries from SEC filings discovered through EDGAR."""
    filings = discover_recent_filings(
        ticker,
        form_types=("10-K", "10-Q", "8-K"),
        limit_per_form=3,
        refresh=refresh,
    )

    entries = []
    used_ids: set[str] = set()
    for filing in filings:
        source_type = {
            "10-K": "sec_filing_10k",
            "10-Q": "sec_filing_10q",
            "8-K": "sec_filing_8k",
        }.get(filing["form_type"], "other")
        if source_type == "other":
            continue

        score = 55
        reasons = [f"Discovered from SEC submissions feed for ticker {ticker.upper()}."]
        if source_type in prompt_profile["requested_source_types"]:
            score += 35
            reasons.append(f"Prompt explicitly requested {filing['form_type']}.")
        if filing["form_type"] == "10-K":
            score += 15
        elif filing["form_type"] == "10-Q":
            score += 8

        combined_title = f"{filing['filing_date']} Form {filing['form_type']} - {filing['company_name']}"
        if filing["primary_doc_description"]:
            combined_title = f"{combined_title} ({filing['primary_doc_description']})"

        source_id = unique_source_id(
            f"src_{source_type}_{filing['filing_date'].replace('-', '')}",
            used_ids,
        )
        entries.append(
            {
                "source_id": source_id,
                "title": combined_title,
                "type": source_type,
                "url": filing["filing_url"],
                "date": filing["filing_date"],
                "notes": " ".join(reasons),
                "roles": TYPE_ROLE_MAP.get(source_type, ["company_header"]),
                "required": source_type == "sec_filing_10k",
                "fetch_strategy": "proxy_markdown",
                "discovery_score": score,
                "discovery_reason": reasons,
                "discovered_via": ["sec_edgar_api"],
                "company_id": company_id,
                "company_name": company_name,
            }
        )

    return entries


def deduplicate_source_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate final source entries by URL, preferring the highest score."""
    best_by_url: dict[str, dict[str, Any]] = {}
    used_ids: set[str] = set()

    for entry in sorted(entries, key=lambda item: item["discovery_score"], reverse=True):
        url = normalize_url(entry["url"])
        if url in best_by_url:
            continue

        deduped_entry = dict(entry)
        deduped_entry["url"] = url
        deduped_entry["source_id"] = unique_source_id(deduped_entry["source_id"], used_ids)
        best_by_url[url] = deduped_entry

    return sorted(
        best_by_url.values(),
        key=lambda item: (item["discovery_score"], item["title"]),
        reverse=True,
    )


def maybe_enrich_candidate(
    candidate: dict[str, Any],
    *,
    refresh: bool,
    cache_dir: str | Path,
    session: requests.Session,
    allowed_domains: list[str],
) -> dict[str, Any]:
    """Fetch page title for candidates that have only URL-derived labels."""
    titles = candidate.get("titles", [])
    if titles and not all(title == title_from_url(candidate["url"]) for title in titles):
        return candidate
    if is_document_url(candidate["url"]) or not is_html_like(candidate["url"]):
        return candidate

    try:
        page = fetch_discovery_page(
            candidate["url"],
            refresh=refresh,
            cache_dir=cache_dir,
            session=session,
            allowed_domains=allowed_domains,
        )
    except Exception:
        return candidate

    enriched = dict(candidate)
    enriched_titles = set(enriched.get("titles", []))
    if page.get("title"):
        enriched_titles.add(page["title"])
    enriched["titles"] = sorted(enriched_titles)
    return enriched


def classify_source_type(candidate: dict[str, Any]) -> str:
    """Infer a normalized source type from URL and text signals."""
    url = candidate["url"]
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower().rstrip("/")
    combined_text = " ".join([url, *candidate.get("titles", []), *candidate.get("anchor_texts", [])]).lower()

    if (host.startswith("investor.") or host.startswith("investors.")) and path in {"", "/"}:
        return "investor_relations_homepage"
    if path in {"", "/"}:
        return "company_homepage"
    if any(token in path for token in ("annual-report", "annual-reports", "latest-annual-reports")):
        return "annual_reports_index"
    if "form 10-k" in combined_text or "10-k" in combined_text:
        return "sec_filing_10k"
    if "form 10-q" in combined_text or "10-q" in combined_text:
        return "sec_filing_10q"
    if "form 8-k" in combined_text or "8-k" in combined_text:
        return "sec_filing_8k"
    if "annual reports" in combined_text or "annual report" in combined_text:
        return "annual_reports_index"
    if "investor presentation" in combined_text:
        return "investor_presentation"
    if (
        "earnings presentation" in combined_text
        or "results presentation" in combined_text
        or (
            "presentation" in combined_text
            and any(token in combined_text for token in ("q1", "q2", "q3", "q4", "quarter", "earnings", "results"))
        )
    ):
        return "earnings_presentation"
    if any(token in combined_text for token in ("transcript", "conference call", "earnings call")):
        return "earnings_call_transcript"
    if "/press-release" in path or "/press-releases" in path or "press release" in combined_text:
        return "press_release"
    if path in {"/products", "/product", "/solutions"}:
        return "product_index"
    if "/products/" in path or "/product/" in path:
        return "product_page"
    if (host.startswith("investor.") or host.startswith("investors.")) and any(
        token in combined_text for token in ("presentation", "earnings", "results")
    ):
        return "investor_presentation"
    if looks_like_offering_path(url, candidate.get("anchor_texts", []), candidate.get("titles", [])):
        return "product_page"
    return "other"


def score_candidate(
    candidate: dict[str, Any],
    source_type: str,
    prompt_profile: dict[str, Any],
) -> tuple[int, list[str]]:
    """Score a candidate against the prompt and source heuristics."""
    combined_text = " ".join([candidate["url"], *candidate.get("titles", []), *candidate.get("anchor_texts", [])]).lower()
    matching_tokens = sorted(
        token for token in prompt_profile["tokens"] if token in combined_text
    )

    score = 0
    reasons: list[str] = []

    if source_type in prompt_profile["requested_source_types"]:
        score += 35
        reasons.append(f"Prompt requested {source_type}.")
    elif source_type in BASELINE_SOURCE_TYPES:
        score += 18
        reasons.append("Baseline company context source.")

    if matching_tokens:
        token_bonus = min(len(matching_tokens), 8)
        score += token_bonus
        reasons.append(f"Matched prompt terms: {', '.join(matching_tokens[:6])}.")

    if any(via.startswith("sitemap:") for via in candidate.get("discovered_via", [])):
        score += 4
        reasons.append("Found in official sitemap.")
    if any(via.startswith("crawl_link:") for via in candidate.get("discovered_via", [])):
        score += 3
        reasons.append("Found by crawling an official listing page.")

    parsed = urlparse(candidate["url"])
    if parsed.netloc.startswith("investor.") or parsed.netloc.startswith("investors."):
        score += 5
    if is_document_url(candidate["url"]):
        score += 4
    if source_type == "product_page" and "/products/" in parsed.path.lower():
        score += 10
    if source_type == "company_homepage":
        score += 12
    if source_type == "sec_filing_10k":
        score += 25

    return score, reasons


def create_source_entry(
    *,
    company_id: str,
    company_name: str,
    candidate: dict[str, Any],
    source_type: str,
    score: int,
    reasons: list[str],
) -> dict[str, Any]:
    """Convert a discovered candidate into a source-inventory entry."""
    title = first_non_empty(candidate.get("titles", [])) or title_from_url(candidate["url"])
    date_value = normalize_date(candidate.get("last_modified", "")) or date.today().isoformat()
    source_id_base = f"src_{source_type}_{slugify(title)[:60]}"

    return {
        "source_id": source_id_base,
        "title": title,
        "type": source_type,
        "url": candidate["url"],
        "date": date_value,
        "notes": " ".join(reasons),
        "roles": TYPE_ROLE_MAP.get(source_type, ["company_header"]),
        "required": source_type in {"company_homepage", "sec_filing_10k"},
        "fetch_strategy": choose_fetch_strategy(candidate["url"], source_type),
        "discovery_score": score,
        "discovery_reason": reasons,
        "discovered_via": candidate.get("discovered_via", []),
        "company_id": company_id,
        "company_name": company_name,
    }


def choose_fetch_strategy(url: str, source_type: str) -> str:
    """Choose the preferred fetch strategy for a discovered source."""
    if source_type.startswith("sec_filing_") or is_document_url(url):
        return "proxy_markdown"
    if source_type in {
        "investor_relations_homepage",
        "annual_reports_index",
        "investor_presentation",
        "earnings_presentation",
        "earnings_call_transcript",
    }:
        return "proxy_markdown"
    return "direct_html"


def build_seed_candidate(url: str, company_name: str) -> dict[str, Any]:
    """Create a lightweight candidate record for a seed URL."""
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower().rstrip("/")

    if host.startswith("investor.") and path in {"", "/"}:
        title = f"Investor Relations - {company_name}"
    elif path in {"", "/"}:
        title = f"{company_name} homepage"
    elif "annual-report" in path:
        title = f"{company_name} annual reports"
    elif "presentation" in path:
        title = f"{company_name} investor presentations"
    elif "product" in path:
        title = f"{company_name} products"
    else:
        title = title_from_url(url)

    return {
        "url": url,
        "title": title,
        "anchor_texts": [title],
        "discovered_via": [f"seed:{parsed.netloc}"],
        "last_modified": "",
    }


def should_follow_link(url: str, anchor_text: str, prompt_profile: dict[str, Any]) -> bool:
    """Decide whether the crawler should follow an internal link."""
    if is_document_url(url) or is_ignored_asset(url) or not is_html_like(url):
        return False

    combined_text = f"{url} {anchor_text}".lower()
    if any(keyword in combined_text for keyword in FOLLOW_KEYWORDS):
        return True
    if looks_like_offering_path(url, [anchor_text], []):
        return True
    return any(token in combined_text for token in prompt_profile["tokens"])


def _cached_get(
    url: str,
    *,
    refresh: bool,
    cache_dir: str | Path,
    session: requests.Session,
) -> dict[str, Any]:
    """Fetch a URL with a small on-disk cache to avoid repeated requests."""
    cache_root = Path(cache_dir)
    cache_key = hashlib.sha1(url.encode("utf-8")).hexdigest()
    cache_path = cache_root / f"{cache_key}.json"
    if cache_path.exists() and not refresh:
        return load_json(cache_path)

    response = session.get(
        url,
        headers=DISCOVERY_HEADERS,
        timeout=(4, 12),
        allow_redirects=True,
    )
    record = {
        "url": url,
        "final_url": response.url,
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type", ""),
        "text": response.text,
    }
    write_json(cache_path, record)
    return record


def normalize_domains(domains: list[str]) -> list[str]:
    """Normalize company domains to a consistent host-root list."""
    normalized = []
    seen: set[str] = set()
    for domain in domains:
        cleaned = str(domain).strip().lower()
        cleaned = re.sub(r"^https?://", "", cleaned)
        cleaned = cleaned.split("/", 1)[0]
        cleaned = cleaned.removeprefix("www.")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return normalized


def homepage_url_for_domain(domain: str) -> str:
    """Return the canonical homepage URL for a domain."""
    return f"https://www.{domain}/" if domain.count(".") == 1 else f"https://{domain}/"


def unique_urls(urls: list[str]) -> list[str]:
    """Deduplicate URLs while preserving order."""
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        normalized = normalize_url(url)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        unique.append(normalized)
    return unique


def normalize_url(url: str) -> str:
    """Normalize a URL for stable deduplication."""
    if not url:
        return ""
    cleaned = str(url).strip()
    if cleaned.startswith("//"):
        cleaned = f"https:{cleaned}"
    if cleaned.startswith("mailto:") or cleaned.startswith("javascript:"):
        return ""
    cleaned, _fragment = urldefrag(cleaned)
    parsed = urlparse(cleaned)
    if not parsed.scheme or not parsed.netloc:
        return ""
    path = parsed.path or "/"
    normalized = parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
        path=path,
    )
    return normalized.geturl()


def is_allowed_url(url: str, official_domains: list[str]) -> bool:
    """Return True when a URL is within an allowed official domain family."""
    host = urlparse(url).netloc.lower()
    return any(host == domain or host.endswith(f".{domain}") for domain in official_domains)


def is_document_url(url: str) -> bool:
    """Return True when the URL points to a likely downloadable document."""
    suffix = Path(urlparse(url).path).suffix.lower()
    return suffix in DOCUMENT_EXTENSIONS


def is_ignored_asset(url: str) -> bool:
    """Return True when the URL is a non-source asset."""
    suffix = Path(urlparse(url).path).suffix.lower()
    return suffix in NON_HTML_ASSET_EXTENSIONS


def is_html_like(url: str) -> bool:
    """Return True when the URL is likely an HTML page."""
    suffix = Path(urlparse(url).path).suffix.lower()
    return suffix in {"", ".html", ".htm", ".php", ".asp", ".aspx"} or url.endswith("/")


def looks_like_offering_path(url: str, anchor_texts: list[str], titles: list[str]) -> bool:
    """Heuristic for short, product-like offering paths on the main site."""
    parsed = urlparse(url)
    if parsed.netloc.startswith("investor.") or parsed.netloc.startswith("investors."):
        return False

    path_parts = [part for part in parsed.path.lower().split("/") if part]
    if not path_parts or len(path_parts) > 4:
        return False

    if any(part in NON_PRODUCT_PATH_PARTS for part in path_parts):
        return False

    last_part = path_parts[-1]
    if last_part in {"us", "en", "uk", "eu"}:
        return False

    combined_text = " ".join([*anchor_texts, *titles, last_part]).strip().lower()
    if not combined_text:
        return False

    generic_terms = {
        "home",
        "overview",
        "platform",
        "products",
        "solutions",
    }
    if combined_text in generic_terms:
        return False

    return True


def build_proxy_url(url: str) -> str:
    """Build the jina markdown-proxy URL used for blocked pages."""
    parsed = urlparse(url)
    stripped = f"{parsed.netloc}{parsed.path}"
    if parsed.query:
        stripped = f"{stripped}?{parsed.query}"
    return f"https://r.jina.ai/http://{stripped}"


def title_from_url(url: str) -> str:
    """Create a reasonable fallback title from the URL path."""
    path = Path(urlparse(url).path)
    if path.name:
        label = path.stem.replace("-", " ").replace("_", " ")
        return " ".join(label.split()).strip().title()
    return urlparse(url).netloc


def slugify(value: str) -> str:
    """Slugify free text for stable source IDs."""
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "source"


def unique_source_id(base_id: str, used_ids: set[str]) -> str:
    """Ensure a source ID is unique inside the final inventory."""
    candidate = slugify(base_id)
    if candidate.startswith("src_"):
        value = candidate
    else:
        value = f"src_{candidate}"
    if value not in used_ids:
        used_ids.add(value)
        return value

    counter = 2
    while f"{value}_{counter}" in used_ids:
        counter += 1
    final_value = f"{value}_{counter}"
    used_ids.add(final_value)
    return final_value


def normalize_date(value: str) -> str:
    """Normalize date-like strings down to YYYY-MM-DD when possible."""
    if not value:
        return ""
    match = re.search(r"(\d{4}-\d{2}-\d{2})", value)
    if match:
        return match.group(1)
    return ""


def first_non_empty(values: list[str]) -> str:
    """Return the first non-empty string in a list."""
    for value in values:
        cleaned = " ".join(str(value).split()).strip()
        if cleaned:
            return cleaned
    return ""


def extract_prefixed_value(text: str, prefix: str) -> str:
    """Extract a prefixed value from markdown proxy output."""
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.removeprefix(prefix).strip()
    return ""


def deduplicate_links(links: list[dict[str, str]]) -> list[dict[str, str]]:
    """Deduplicate discovered links by URL."""
    seen: set[str] = set()
    deduped = []
    for link in links:
        url = normalize_url(link.get("url", ""))
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append({"url": url, "anchor_text": link.get("anchor_text", "")})
    return deduped


def _xml_namespace(tag: str) -> str:
    """Extract the XML namespace prefix from a parsed tag name."""
    if tag.startswith("{") and "}" in tag:
        return tag.split("}", 1)[0] + "}"
    return ""


__all__ = [
    "DEFAULT_PROMPT",
    "build_prompt_profile",
    "discover_company_sources",
]
