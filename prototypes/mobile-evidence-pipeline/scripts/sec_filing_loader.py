"""Discover recent SEC filings for a company ticker using EDGAR JSON feeds."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import SEC_CACHE_DIR
from scripts.utils_io import load_json, write_json

SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_TICKER_EXCHANGE_MAP_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SEC_SUBMISSIONS_URL_TEMPLATE = "https://data.sec.gov/submissions/CIK{cik}.json"

DEFAULT_SEC_HEADERS = {
    "User-Agent": os.getenv(
        "SEC_USER_AGENT",
        "FullPipelineResearch admin@fullpipeline.local",
    ),
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json,text/plain,*/*",
    "Referer": "https://www.sec.gov/",
}


def resolve_cik_from_ticker(
    ticker: str,
    *,
    refresh: bool = False,
    cache_dir: str | Path = SEC_CACHE_DIR,
) -> tuple[str, str]:
    """Resolve a stock ticker to a zero-padded SEC CIK and official company title."""
    payload = fetch_company_ticker_map(refresh=refresh, cache_dir=cache_dir)
    normalized_ticker = ticker.strip().upper()

    for record in payload.values():
        if str(record.get("ticker", "")).upper() != normalized_ticker:
            continue
        cik = f"{int(record['cik_str']):010d}"
        title = str(record.get("title", normalized_ticker)).strip()
        return cik, title

    raise ValueError(f"Could not resolve ticker {ticker!r} in SEC company_tickers.json")


def fetch_company_ticker_map(
    *,
    refresh: bool = False,
    cache_dir: str | Path = SEC_CACHE_DIR,
) -> dict[str, Any]:
    """Load the SEC company-ticker map, using a local cache when possible."""
    cache_path = Path(cache_dir) / "company_tickers.json"
    if cache_path.exists() and not refresh:
        return load_json(cache_path)

    payload = _fetch_json_with_fallback(SEC_TICKER_MAP_URL)
    write_json(cache_path, payload)
    return payload


def fetch_company_ticker_exchange_map(
    *,
    refresh: bool = False,
    cache_dir: str | Path = SEC_CACHE_DIR,
) -> dict[str, Any]:
    """Load the SEC ticker-exchange map, using a local cache when possible."""
    cache_path = Path(cache_dir) / "company_tickers_exchange.json"
    if cache_path.exists() and not refresh:
        return load_json(cache_path)

    payload = _fetch_json_with_fallback(SEC_TICKER_EXCHANGE_MAP_URL)
    write_json(cache_path, payload)
    return payload


def resolve_exchange_listing_from_ticker(
    ticker: str,
    *,
    refresh: bool = False,
    cache_dir: str | Path = SEC_CACHE_DIR,
    ticker_exchange_map: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Resolve a ticker to its current SEC-listed exchange record."""
    payload = ticker_exchange_map
    if payload is None:
        payload = fetch_company_ticker_exchange_map(refresh=refresh, cache_dir=cache_dir)
    normalized_ticker = ticker.strip().upper()
    fields = payload.get("fields", [])

    for row in payload.get("data", []):
        record = dict(zip(fields, row, strict=False))
        if str(record.get("ticker", "")).upper() != normalized_ticker:
            continue
        cik = f"{int(record['cik']):010d}"
        return {
            "cik": cik,
            "name": str(record.get("name", "")).strip(),
            "ticker": str(record.get("ticker", "")).strip().upper(),
            "exchange": str(record.get("exchange", "")).strip(),
        }

    raise ValueError(f"Could not resolve ticker {ticker!r} in SEC company_tickers_exchange.json")


def fetch_company_submissions(
    cik: str,
    *,
    refresh: bool = False,
    cache_dir: str | Path = SEC_CACHE_DIR,
) -> dict[str, Any]:
    """Fetch the SEC submissions JSON for a company CIK."""
    normalized_cik = f"{int(cik):010d}"
    cache_path = Path(cache_dir) / f"CIK{normalized_cik}.json"
    if cache_path.exists() and not refresh:
        return load_json(cache_path)

    payload = _fetch_json_with_fallback(
        SEC_SUBMISSIONS_URL_TEMPLATE.format(cik=normalized_cik)
    )
    write_json(cache_path, payload)
    return payload


def discover_recent_filings(
    ticker: str,
    *,
    form_types: tuple[str, ...] = ("10-K", "10-Q", "8-K"),
    limit_per_form: int = 2,
    refresh: bool = False,
    cache_dir: str | Path = SEC_CACHE_DIR,
) -> list[dict[str, Any]]:
    """Return recent filing metadata for the requested SEC forms."""
    cik, company_title = resolve_cik_from_ticker(
        ticker,
        refresh=refresh,
        cache_dir=cache_dir,
    )
    submissions = fetch_company_submissions(
        cik,
        refresh=refresh,
        cache_dir=cache_dir,
    )

    recent = submissions.get("filings", {}).get("recent", {})
    row_count = len(recent.get("form", []))
    form_limits = {form_type: 0 for form_type in form_types}
    filings: list[dict[str, Any]] = []

    for index in range(row_count):
        form = str(recent["form"][index]).strip()
        if form not in form_limits or form_limits[form] >= limit_per_form:
            continue

        accession_number = str(recent["accessionNumber"][index]).strip()
        accession_compact = accession_number.replace("-", "")
        filing_date = str(recent["filingDate"][index]).strip()
        primary_document = str(recent["primaryDocument"][index]).strip()
        primary_description = str(recent.get("primaryDocDescription", [""] * row_count)[index]).strip()
        cik_int = int(cik)

        filings.append(
            {
                "ticker": ticker.upper(),
                "company_name": company_title,
                "cik": cik,
                "form_type": form,
                "filing_date": filing_date,
                "accession_number": accession_number,
                "primary_document": primary_document,
                "primary_doc_description": primary_description,
                "filing_url": (
                    f"https://www.sec.gov/Archives/edgar/data/{cik_int}/"
                    f"{accession_compact}/{primary_document}"
                ),
                "index_url": (
                    f"https://www.sec.gov/Archives/edgar/data/{cik_int}/"
                    f"{accession_compact}/index.json"
                ),
            }
        )
        form_limits[form] += 1

        if all(count >= limit_per_form for count in form_limits.values()):
            break

    return filings


def _fetch_json_with_fallback(url: str) -> dict[str, Any]:
    """Fetch JSON directly from SEC, then fall back to the markdown proxy if needed."""
    try:
        response = requests.get(
            url,
            headers=DEFAULT_SEC_HEADERS,
            timeout=(10, 60),
        )
        response.raise_for_status()
        return response.json()
    except Exception:
        proxy_url = _build_proxy_url(url)
        proxy_response = requests.get(
            proxy_url,
            timeout=(10, 90),
        )
        proxy_response.raise_for_status()
        return _extract_json_from_proxy_text(proxy_response.text)


def _build_proxy_url(url: str) -> str:
    parsed = urlparse(url)
    stripped = f"{parsed.netloc}{parsed.path}"
    if parsed.query:
        stripped = f"{stripped}?{parsed.query}"
    return f"https://r.jina.ai/http://{stripped}"


def _extract_json_from_proxy_text(text: str) -> dict[str, Any]:
    start = text.find("{")
    if start == -1:
        raise ValueError("Could not find JSON object in SEC proxy response")
    return json.loads(text[start:])


__all__ = [
    "discover_recent_filings",
    "fetch_company_submissions",
    "fetch_company_ticker_map",
    "fetch_company_ticker_exchange_map",
    "resolve_cik_from_ticker",
    "resolve_exchange_listing_from_ticker",
    "SEC_TICKER_EXCHANGE_MAP_URL",
]
