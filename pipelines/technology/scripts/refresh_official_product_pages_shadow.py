"""Refresh known official product pages and discover product deltas in shadow mode."""

from __future__ import annotations

import argparse
import hashlib
import re
import ssl
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
import certifi

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    BASE_DIR,
    CONTINUOUS_OUTPUT_DIR,
    read_csv,
    read_json,
    sha256_file,
    stable_id,
    utc_now,
    write_csv,
    write_json,
)
from build_canonical_product_registry import candidate_is_noise, distinctive_product_candidate


PRODUCT_PAGE_CATALOG = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "official_company_product_page_catalog.json"
)

STATUS_FIELDS = [
    "source_document_id",
    "ticker",
    "source_url",
    "status",
    "prior_hash",
    "current_hash",
    "changed",
    "http_content_size",
    "shadow_html_path",
    "shadow_text_path",
    "candidate_count",
    "discovered_url_count",
    "error",
]

CANDIDATE_FIELDS = [
    "candidate_evidence_id",
    "ticker",
    "company_name",
    "product_name",
    "product_description",
    "source_url",
    "evidence_path",
    "confidence",
    "extraction_method",
    "observed_at",
]

DISCOVERY_FIELDS = [
    "discovery_id",
    "ticker",
    "company_name",
    "parent_source_url",
    "discovered_url",
    "anchor_text",
    "discovery_reason",
    "review_priority",
]


def refresh_official_product_pages_shadow(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    limit: int = 0,
    ticker: str = "",
    sleep_seconds: float = 0.2,
    breadth_first: bool = False,
    request_timeout: float = 20,
    product_details: bool = False,
) -> dict[str, Any]:
    """Hash and parse current official pages without changing the legacy web cache."""
    payload = read_json(PRODUCT_PAGE_CATALOG, {})
    records = list(payload.get("records", []))
    if product_details:
        records = [{"ticker": row.get("ticker", ""), "company_name": row.get("company_name", ""),
                    "source_url": row["product_detail_url"], "source_url_type": "official_catalog_detail_link"}
                   for row in read_csv(output_dir / "verified_specific_product_registry.csv")
                   if row.get("product_detail_url")]
    prior_discoveries = read_csv(output_dir / "discovered_product_url_queue.csv")
    base_urls = {normalize_url(str(row.get("source_url") or "")) for row in records}
    for discovery in ([] if product_details else prior_discoveries):
        discovered_url = normalize_url(str(discovery.get("discovered_url") or ""))
        if not discovered_url or discovered_url in base_urls:
            continue
        records.append(
            {
                "ticker": discovery.get("ticker", ""),
                "company_name": discovery.get("company_name", ""),
                "source_url": discovered_url,
                "source_url_type": "same_domain_discovered_product_page",
                "queue_discovery_id": discovery.get("discovery_id", ""),
            }
        )
        base_urls.add(discovered_url)
    if ticker:
        records = [row for row in records if str(row.get("ticker") or "").upper() == ticker.upper()]
    records.sort(
        key=lambda row: (
            0 if row.get("queue_discovery_id") else 1,
            str(row.get("ticker") or ""),
            str(row.get("source_url") or ""),
        )
    )
    if breadth_first:
        coverage = {row["ticker"]: int(row.get("verified_specific_product_count") or 0)
                    for row in read_csv(output_dir / "specific_product_coverage_by_company.csv")}
        records = prioritize_product_pages(records, coverage)
    if limit > 0:
        records = records[:limit]

    known_urls = {normalize_url(str(row.get("source_url") or "")) for row in records}
    cache_dir = output_dir / "raw" / "official_product_pages"
    status_rows = []
    cumulative_status = {row["source_document_id"]: row
                         for row in read_csv(output_dir / "official_product_page_refresh_status.csv")}
    candidate_rows: dict[str, dict[str, Any]] = {
        row["candidate_evidence_id"]: row
        for row in read_csv(output_dir / "live_product_candidate_evidence.csv")
        if row.get("candidate_evidence_id")
    }
    discovery_rows: dict[str, dict[str, Any]] = {
        row["discovery_id"]: row
        for row in prior_discoveries
        if row.get("discovery_id")
    }
    for row in records:
        ticker_value = str(row.get("ticker") or "").upper()
        company_name = str(row.get("company_name") or "")
        source_url = str(row.get("source_url") or "")
        queue_discovery_id = str(row.get("queue_discovery_id") or "")
        source_id = stable_id("src_product", ticker_value, source_url)
        legacy_rel = str(row.get("cache_html_path") or "")
        legacy_path = BASE_DIR / legacy_rel if legacy_rel else Path()
        prior_hash = sha256_file(legacy_path) if legacy_rel and legacy_path.exists() else ""
        shadow_company_dir = cache_dir / ticker_value
        shadow_html_path = shadow_company_dir / f"{source_id}.html"
        shadow_text_path = shadow_company_dir / f"{source_id}.txt"
        error = ""
        html = b""
        try:
            request = Request(
                source_url,
                headers={
                    "User-Agent": "Mozilla/5.0 TechnologyCapstoneProductMonitor/2.0",
                    "Accept": "text/html,application/xhtml+xml",
                    "Accept-Encoding": "identity",
                },
            )
            context = ssl.create_default_context(cafile=certifi.where())
            with urlopen(request, timeout=request_timeout, context=context) as response:
                html = response.read()
        except Exception as exc:  # Company websites fail in many non-standard ways.
            error = str(exc)
        if not html:
            status_rows.append(
                {
                    "source_document_id": source_id,
                    "ticker": ticker_value,
                    "source_url": source_url,
                    "status": "fetch_failed",
                    "prior_hash": prior_hash,
                    "current_hash": "",
                    "changed": "false",
                    "http_content_size": 0,
                    "shadow_html_path": "",
                    "shadow_text_path": "",
                    "candidate_count": 0,
                    "discovered_url_count": 0,
                    "error": error,
                }
            )
            time.sleep(sleep_seconds)
            print(f"Product page {len(status_rows)}/{len(records)} {ticker_value}: fetch_failed", flush=True)
            continue

        if queue_discovery_id:
            discovery_rows.pop(queue_discovery_id, None)

        shadow_company_dir.mkdir(parents=True, exist_ok=True)
        shadow_html_path.write_bytes(html)
        soup = BeautifulSoup(html, "html.parser")
        for element in soup(["script", "style", "noscript", "svg"]):
            element.decompose()
        page_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
        shadow_text_path.write_text(page_text, encoding="utf-8")
        current_hash = hashlib.sha256(html).hexdigest()
        changed = bool(prior_hash and current_hash != prior_hash)
        candidates = extract_candidates(
            soup=soup,
            ticker=ticker_value,
            company_name=company_name,
            source_url=source_url,
            evidence_path=str(shadow_text_path),
        )
        for candidate in candidates:
            candidate_rows[candidate["candidate_evidence_id"]] = candidate
        discoveries = discover_product_urls(
            soup=soup,
            ticker=ticker_value,
            company_name=company_name,
            source_url=source_url,
            known_urls=known_urls,
        )
        for discovery in discoveries:
            discovery_rows[discovery["discovery_id"]] = discovery
        status_rows.append(
            {
                "source_document_id": source_id,
                "ticker": ticker_value,
                "source_url": source_url,
                "status": "changed" if changed else "fetched",
                "prior_hash": prior_hash,
                "current_hash": current_hash,
                "changed": str(changed).lower(),
                "http_content_size": len(html),
                "shadow_html_path": str(shadow_html_path),
                "shadow_text_path": str(shadow_text_path),
                "candidate_count": len(candidates),
                "discovered_url_count": len(discoveries),
                "error": "",
            }
        )
        time.sleep(sleep_seconds)
        print(f"Product page {len(status_rows)}/{len(records)} {ticker_value}: fetched, {len(candidates)} heading candidates", flush=True)

    # A bounded batch must retain prior successful evidence from other companies.
    for status in status_rows:
        source_id = status["source_document_id"]
        if status["status"] != "fetch_failed" or source_id not in cumulative_status:
            cumulative_status[source_id] = status
    write_csv(output_dir / "official_product_page_refresh_status.csv", cumulative_status.values(), STATUS_FIELDS)
    write_csv(output_dir / "official_product_page_refresh_latest_batch.csv", status_rows, STATUS_FIELDS)
    write_csv(output_dir / "live_product_candidate_evidence.csv", candidate_rows.values(), CANDIDATE_FIELDS)
    write_csv(output_dir / "discovered_product_url_queue.csv", discovery_rows.values(), DISCOVERY_FIELDS)
    summary = {
        "status": "shadow_product_page_refresh_complete",
        "generated_at": utc_now(),
        "requested_page_count": len(records),
        "fetched_page_count": sum(row["status"] != "fetch_failed" for row in status_rows),
        "fetch_failure_count": sum(row["status"] == "fetch_failed" for row in status_rows),
        "changed_page_count": sum(row["status"] == "changed" for row in status_rows),
        "candidate_evidence_count": len(candidate_rows),
        "new_product_url_discovery_count": len(discovery_rows),
        "production_web_cache_mutated": False,
    }
    write_json(output_dir / "official_product_page_refresh_summary.json", summary)
    return summary


def prioritize_product_pages(records: list[dict[str, Any]], coverage: dict[str, int]) -> list[dict[str, Any]]:
    """Round-robin across least-covered companies before fetching a second page."""
    seen: dict[str, int] = {}
    ranked = []
    for row in records:
        ticker = str(row.get("ticker") or "").upper()
        ordinal = seen.get(ticker, 0)
        seen[ticker] = ordinal + 1
        ranked.append((ordinal, coverage.get(ticker, 0), ticker, str(row.get("source_url")), row))
    return [item[-1] for item in sorted(ranked, key=lambda item: item[:-1])]


def extract_candidates(
    *,
    soup: BeautifulSoup,
    ticker: str,
    company_name: str,
    source_url: str,
    evidence_path: str,
) -> list[dict[str, Any]]:
    observed_at = utc_now()
    candidates: dict[str, dict[str, Any]] = {}
    elements = []
    if soup.title and soup.title.string:
        elements.append((str(soup.title.string), "html_title", 0.76))
    for tag in soup.find_all(["h1", "h2", "h3"]):
        value = re.sub(r"\s+", " ", tag.get_text(" ", strip=True)).strip()
        confidence = {"h1": 0.90, "h2": 0.84, "h3": 0.78}.get(tag.name, 0.75)
        elements.append((value, f"html_{tag.name}", confidence))
    for value, method, confidence in elements:
        if candidate_is_noise(value, source_url) or not distinctive_product_candidate(value, source_url):
            continue
        candidate_id = stable_id("live_product", ticker, value, source_url)
        candidates[candidate_id] = {
            "candidate_evidence_id": candidate_id,
            "ticker": ticker,
            "company_name": company_name,
            "product_name": value,
            "product_description": "",
            "source_url": source_url,
            "evidence_path": evidence_path,
            "confidence": f"{confidence:.4f}",
            "extraction_method": method,
            "observed_at": observed_at,
        }
    return list(candidates.values())


def discover_product_urls(
    *,
    soup: BeautifulSoup,
    ticker: str,
    company_name: str,
    source_url: str,
    known_urls: set[str],
) -> list[dict[str, str]]:
    source_domain = urlparse(source_url).netloc.lower().removeprefix("www.")
    discoveries: dict[str, dict[str, str]] = {}
    for link in soup.find_all("a", href=True):
        target = normalize_url(urljoin(source_url, str(link.get("href") or "")))
        parsed = urlparse(target)
        target_domain = parsed.netloc.lower().removeprefix("www.")
        if not target or target in known_urls or target_domain != source_domain:
            continue
        if not re.search(r"/(products?|platforms?|solutions?)(/|$)", parsed.path.lower()):
            continue
        if re.search(r"/(news|press|blog|events?|investors?)(/|$)", parsed.path.lower()):
            continue
        anchor_text = re.sub(r"\s+", " ", link.get_text(" ", strip=True)).strip()[:240]
        discovery_id = stable_id("product_url", ticker, target)
        discoveries[discovery_id] = {
            "discovery_id": discovery_id,
            "ticker": ticker,
            "company_name": company_name,
            "parent_source_url": source_url,
            "discovered_url": target,
            "anchor_text": anchor_text,
            "discovery_reason": "new_same_domain_product_like_url",
            "review_priority": "high" if anchor_text else "medium",
        }
    return list(discoveries.values())


def normalize_url(value: str) -> str:
    if not value:
        return ""
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    return parsed._replace(path=path, fragment="").geturl().rstrip("/")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--ticker", default="")
    parser.add_argument("--sleep-seconds", type=float, default=0.2)
    parser.add_argument("--breadth-first", action="store_true")
    parser.add_argument("--request-timeout", type=float, default=20)
    parser.add_argument("--product-details", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = refresh_official_product_pages_shadow(
        output_dir=args.output_dir,
        limit=args.limit,
        ticker=args.ticker,
        sleep_seconds=args.sleep_seconds,
        breadth_first=args.breadth_first,
        request_timeout=args.request_timeout,
        product_details=args.product_details,
    )
    print("Official product pages refreshed in shadow mode.")
    print(summary)


if __name__ == "__main__":
    main()
