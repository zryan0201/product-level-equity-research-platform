"""Cache official SEC filing metadata and documents for Technology pipelines."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import ssl
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_subsector_pipeline import (
    SEMICONDUCTOR_DIR,
    SEMICONDUCTOR_SUBSECTOR_CODE,
    enrich_company as enrich_semiconductor_company,
)
from build_electronic_components_subsector_pipeline import (
    ADJACENT_LANES as ELECTRONIC_COMPONENTS_ADJACENT_LANES,
    ADJACENT_TICKER_ALLOWLIST as ELECTRONIC_COMPONENTS_ADJACENT_TICKER_ALLOWLIST,
    ELECTRONIC_COMPONENTS_DIR,
    ELECTRONIC_COMPONENTS_SUBSECTOR_CODE,
    enrich_company as enrich_electronic_components_company,
)
from build_production_technology_equipment_subsector_pipeline import (
    ADJACENT_TICKER_ALLOWLIST as PRODUCTION_TECHNOLOGY_EQUIPMENT_ADJACENT_TICKER_ALLOWLIST,
    PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR,
    PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE,
    enrich_company as enrich_production_technology_equipment_company,
)
from build_computer_hardware_subsector_pipeline import (
    ADJACENT_TICKER_ALLOWLIST as COMPUTER_HARDWARE_ADJACENT_TICKER_ALLOWLIST,
    COMPUTER_HARDWARE_DIR,
    COMPUTER_HARDWARE_SUBSECTOR_CODE,
    enrich_company as enrich_computer_hardware_company,
)
from build_electronic_office_equipment_subsector_pipeline import (
    ELECTRONIC_OFFICE_EQUIPMENT_DIR,
    ELECTRONIC_OFFICE_EQUIPMENT_SUBSECTOR_CODE,
    enrich_company as enrich_electronic_office_equipment_company,
)
from build_computer_services_subsector_pipeline import (
    COMPUTER_SERVICES_DIR,
    COMPUTER_SERVICES_SUBSECTOR_CODE,
    enrich_company as enrich_computer_services_company,
)
from build_software_subsector_pipeline import (
    SOFTWARE_DIR,
    SOFTWARE_SUBSECTOR_CODE,
    enrich_company as enrich_software_company,
)
from build_consumer_digital_services_subsector_pipeline import (
    CONSUMER_DIGITAL_SERVICES_DIR,
    CONSUMER_DIGITAL_SERVICES_SUBSECTOR_CODE,
    enrich_company as enrich_consumer_digital_services_company,
)
from build_technology_company_mappings import MASTER_COMPANY_UNIVERSE_PATH, write_company_mappings
from icb_technology_taxonomy import BASE_DIR

SEC_RAW_DIR = BASE_DIR / "data" / "raw" / "sec"
SEC_PROCESSED_DIR = BASE_DIR / "data" / "processed" / "sec"
SEC_TICKER_MAP_PATH = SEC_RAW_DIR / "company_tickers.json"
SEC_CACHE_INDEX_PATH = SEC_PROCESSED_DIR / "official_filing_cache_index.json"
SEMICONDUCTOR_SEC_INVENTORY_PATH = SEMICONDUCTOR_DIR / "inputs" / "sec_filing_inventory.json"
SEMICONDUCTOR_SEC_COMPANY_PROFILES_PATH = SEMICONDUCTOR_DIR / "inputs" / "sec_company_profiles.json"
ELECTRONIC_COMPONENTS_SEC_INVENTORY_PATH = ELECTRONIC_COMPONENTS_DIR / "inputs" / "sec_filing_inventory.json"
ELECTRONIC_COMPONENTS_SEC_COMPANY_PROFILES_PATH = ELECTRONIC_COMPONENTS_DIR / "inputs" / "sec_company_profiles.json"
PRODUCTION_TECHNOLOGY_EQUIPMENT_SEC_INVENTORY_PATH = (
    PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "inputs" / "sec_filing_inventory.json"
)
PRODUCTION_TECHNOLOGY_EQUIPMENT_SEC_COMPANY_PROFILES_PATH = (
    PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR / "inputs" / "sec_company_profiles.json"
)
COMPUTER_HARDWARE_SEC_INVENTORY_PATH = COMPUTER_HARDWARE_DIR / "inputs" / "sec_filing_inventory.json"
COMPUTER_HARDWARE_SEC_COMPANY_PROFILES_PATH = COMPUTER_HARDWARE_DIR / "inputs" / "sec_company_profiles.json"
ELECTRONIC_OFFICE_EQUIPMENT_SEC_INVENTORY_PATH = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "inputs" / "sec_filing_inventory.json"
ELECTRONIC_OFFICE_EQUIPMENT_SEC_COMPANY_PROFILES_PATH = ELECTRONIC_OFFICE_EQUIPMENT_DIR / "inputs" / "sec_company_profiles.json"
COMPUTER_SERVICES_SEC_INVENTORY_PATH = COMPUTER_SERVICES_DIR / "inputs" / "sec_filing_inventory.json"
COMPUTER_SERVICES_SEC_COMPANY_PROFILES_PATH = COMPUTER_SERVICES_DIR / "inputs" / "sec_company_profiles.json"
SOFTWARE_SEC_INVENTORY_PATH = SOFTWARE_DIR / "inputs" / "sec_filing_inventory.json"
SOFTWARE_SEC_COMPANY_PROFILES_PATH = SOFTWARE_DIR / "inputs" / "sec_company_profiles.json"
CONSUMER_DIGITAL_SERVICES_SEC_INVENTORY_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "inputs" / "sec_filing_inventory.json"
CONSUMER_DIGITAL_SERVICES_SEC_COMPANY_PROFILES_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "inputs" / "sec_company_profiles.json"

SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL_TEMPLATE = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVE_URL_TEMPLATE = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession_compact}/{document}"

DEFAULT_FORM_TYPES = ("10-K", "10-Q", "20-F", "6-K")
DEFAULT_SEC_HEADERS = {
    "User-Agent": os.getenv("SEC_USER_AGENT", "CapstoneTechnologyMapping/1.0 contact: research@local.invalid"),
    "Accept": "application/json,text/html,text/plain,*/*",
    "Accept-Encoding": "identity",
    "Host": "",
}
REQUEST_SLEEP_SECONDS = 0.12


def cache_official_filings(
    *,
    scope: str = "semiconductors",
    form_types: tuple[str, ...] = DEFAULT_FORM_TYPES,
    limit_per_form: int = 1,
    refresh: bool = False,
    download_documents: bool = True,
) -> dict[str, Any]:
    """Cache official filing metadata and documents for the requested scope."""
    companies = resolve_scope_companies(scope)
    ticker_map = fetch_ticker_map(refresh=refresh)
    records = []
    errors = []

    for company in companies:
        try:
            records.append(
                cache_company_filings(
                    company=company,
                    ticker_map=ticker_map,
                    form_types=form_types,
                    limit_per_form=limit_per_form,
                    refresh=refresh,
                    download_documents=download_documents,
                )
            )
        except Exception as exc:
            errors.append(
                {
                    "ticker": company["ticker"],
                    "company_name": company["company_name"],
                    "error": str(exc),
                }
            )

    index = {
        "scope": scope,
        "form_types": list(form_types),
        "limit_per_form": limit_per_form,
        "download_documents": download_documents,
        "company_count": len(companies),
        "resolved_company_count": sum(1 for record in records if record["status"] == "resolved"),
        "filing_count": sum(len(record.get("filings", [])) for record in records),
        "cache_root": str(SEC_RAW_DIR.relative_to(BASE_DIR)),
        "companies": records,
        "errors": errors,
    }
    write_json(SEC_CACHE_INDEX_PATH, index)

    if scope == "semiconductors":
        write_json(
            SEMICONDUCTOR_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            SEMICONDUCTOR_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    if scope == "electronic-components":
        write_json(
            ELECTRONIC_COMPONENTS_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            ELECTRONIC_COMPONENTS_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    if scope == "production-technology-equipment":
        write_json(
            PRODUCTION_TECHNOLOGY_EQUIPMENT_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            PRODUCTION_TECHNOLOGY_EQUIPMENT_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    if scope == "computer-hardware":
        write_json(
            COMPUTER_HARDWARE_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            COMPUTER_HARDWARE_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    if scope == "electronic-office-equipment":
        write_json(
            ELECTRONIC_OFFICE_EQUIPMENT_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            ELECTRONIC_OFFICE_EQUIPMENT_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    if scope == "computer-services":
        write_json(
            COMPUTER_SERVICES_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )

    if scope == "software":
        write_json(
            SOFTWARE_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            SOFTWARE_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )
        write_json(
            COMPUTER_SERVICES_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    if scope == "consumer-digital-services":
        write_json(
            CONSUMER_DIGITAL_SERVICES_SEC_INVENTORY_PATH,
            {
                "scope": scope,
                "form_types": list(form_types),
                "company_count": len(companies),
                "filing_count": index["filing_count"],
                "companies": records,
                "errors": errors,
            },
        )
        write_json(
            CONSUMER_DIGITAL_SERVICES_SEC_COMPANY_PROFILES_PATH,
            {
                "scope": scope,
                "company_count": len(records),
                "companies": [build_sec_company_profile(record) for record in records],
                "errors": errors,
            },
        )

    return index


def resolve_scope_companies(scope: str) -> list[dict[str, Any]]:
    """Resolve the company set that should receive SEC filing cache coverage."""
    write_company_mappings()
    universe = load_json(MASTER_COMPANY_UNIVERSE_PATH)["companies"]

    if scope == "all-technology":
        enriched = [enrich_semiconductor_company(company) for company in universe]
        return sorted(enriched, key=company_sort_key)

    if scope == "semiconductors":
        enriched = [enrich_semiconductor_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == SEMICONDUCTOR_SUBSECTOR_CODE
            or company["product_lane"] in {
                "eda_and_semiconductor_ip",
                "semiconductor_manufacturing_equipment",
                "connectivity_rf_optical_semiconductors",
            }
        ]
    elif scope == "electronic-components":
        enriched = [enrich_electronic_components_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == ELECTRONIC_COMPONENTS_SUBSECTOR_CODE
            or (
                company["ticker"] in ELECTRONIC_COMPONENTS_ADJACENT_TICKER_ALLOWLIST
                and company["product_lane"] in ELECTRONIC_COMPONENTS_ADJACENT_LANES
            )
        ]
    elif scope == "production-technology-equipment":
        enriched = [enrich_production_technology_equipment_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == PRODUCTION_TECHNOLOGY_EQUIPMENT_SUBSECTOR_CODE
            or company["ticker"] in PRODUCTION_TECHNOLOGY_EQUIPMENT_ADJACENT_TICKER_ALLOWLIST
        ]
    elif scope == "computer-hardware":
        enriched = [enrich_computer_hardware_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == COMPUTER_HARDWARE_SUBSECTOR_CODE
            or company["ticker"] in COMPUTER_HARDWARE_ADJACENT_TICKER_ALLOWLIST
        ]
    elif scope == "electronic-office-equipment":
        enriched = [enrich_electronic_office_equipment_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == ELECTRONIC_OFFICE_EQUIPMENT_SUBSECTOR_CODE
        ]
    elif scope == "computer-services":
        enriched = [enrich_computer_services_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == COMPUTER_SERVICES_SUBSECTOR_CODE
        ]
    elif scope == "software":
        enriched = [enrich_software_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == SOFTWARE_SUBSECTOR_CODE
        ]
    elif scope == "consumer-digital-services":
        enriched = [enrich_consumer_digital_services_company(company) for company in universe]
        companies = [
            company
            for company in enriched
            if company["icb"]["subsector_code"] == CONSUMER_DIGITAL_SERVICES_SUBSECTOR_CODE
        ]
    else:
        raise ValueError(f"Unsupported scope: {scope}")

    deduped = {company["ticker"]: company for company in companies if company.get("ticker")}
    return sorted(deduped.values(), key=company_sort_key)


def cache_company_filings(
    *,
    company: dict[str, Any],
    ticker_map: dict[str, Any],
    form_types: tuple[str, ...],
    limit_per_form: int,
    refresh: bool,
    download_documents: bool,
) -> dict[str, Any]:
    """Cache submissions and selected filing documents for one company."""
    ticker = company["ticker"].upper()
    resolved = resolve_cik_from_ticker(ticker, ticker_map)
    if resolved is None:
        return {
            "status": "unresolved_ticker",
            "ticker": ticker,
            "company_name": company["company_name"],
            "seed_company": summarize_seed_company(company),
            "filings": [],
        }

    cik = resolved["cik"]
    submissions = fetch_company_submissions(cik, refresh=refresh)
    filing_metadatas = select_recent_filings(
        submissions=submissions,
        ticker=ticker,
        company=company,
        form_types=form_types,
        limit_per_form=limit_per_form,
    )

    filings = []
    for filing in filing_metadatas:
        filings.append(
            cache_filing_document(
                filing,
                refresh=refresh,
                download_document=download_documents,
            )
        )

    return {
        "status": "resolved",
        "ticker": ticker,
        "company_name": company["company_name"],
        "seed_company": summarize_seed_company(company),
        "sec": {
            "cik": cik,
            "entity_name": str(submissions.get("name", resolved["title"])).strip(),
            "sic": str(submissions.get("sic", "")).strip(),
            "sic_description": str(submissions.get("sicDescription", "")).strip(),
            "category": str(submissions.get("category", "")).strip(),
            "fiscal_year_end": str(submissions.get("fiscalYearEnd", "")).strip(),
            "submissions_local_path": str(submissions_cache_path(cik).relative_to(BASE_DIR)),
            "submissions_url": SEC_SUBMISSIONS_URL_TEMPLATE.format(cik=cik),
        },
        "filings": filings,
    }


def fetch_ticker_map(*, refresh: bool) -> dict[str, Any]:
    """Fetch the SEC ticker map or reuse local cache."""
    if SEC_TICKER_MAP_PATH.exists() and not refresh:
        return load_json(SEC_TICKER_MAP_PATH)
    payload = fetch_json(SEC_TICKER_MAP_URL)
    write_json(SEC_TICKER_MAP_PATH, payload)
    return payload


def resolve_cik_from_ticker(ticker: str, ticker_map: dict[str, Any]) -> dict[str, str] | None:
    """Resolve ticker to CIK using SEC company_tickers.json."""
    for record in ticker_map.values():
        if str(record.get("ticker", "")).upper() == ticker.upper():
            return {
                "cik": f"{int(record['cik_str']):010d}",
                "title": str(record.get("title", ticker)).strip(),
            }
    return None


def fetch_company_submissions(cik: str, *, refresh: bool) -> dict[str, Any]:
    """Fetch or reuse one company's submissions JSON."""
    path = submissions_cache_path(cik)
    if path.exists() and not refresh:
        return load_json(path)
    payload = fetch_json(SEC_SUBMISSIONS_URL_TEMPLATE.format(cik=cik))
    write_json(path, payload)
    return payload


def submissions_cache_path(cik: str) -> Path:
    """Return local submissions cache path."""
    return SEC_RAW_DIR / "submissions" / f"CIK{cik}.json"


def select_recent_filings(
    *,
    submissions: dict[str, Any],
    ticker: str,
    company: dict[str, Any],
    form_types: tuple[str, ...],
    limit_per_form: int,
) -> list[dict[str, Any]]:
    """Select recent filings by form type from SEC submissions JSON."""
    recent = submissions.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    selected_counts = {form_type: 0 for form_type in form_types}
    selected = []
    cik = str(submissions["cik"]).zfill(10)
    cik_int = int(cik)

    for index, form in enumerate(forms):
        form = str(form).strip()
        if form not in selected_counts or selected_counts[form] >= limit_per_form:
            continue

        accession_number = str(recent["accessionNumber"][index]).strip()
        accession_compact = accession_number.replace("-", "")
        primary_document = str(recent["primaryDocument"][index]).strip()
        filing_date = str(recent["filingDate"][index]).strip()
        report_date = str(recent.get("reportDate", [""] * len(forms))[index]).strip()
        filing_url = SEC_ARCHIVE_URL_TEMPLATE.format(
            cik_int=cik_int,
            accession_compact=accession_compact,
            document=primary_document,
        )
        selected.append(
            {
                "source_id": build_source_id(ticker, form, filing_date, accession_number),
                "ticker": ticker,
                "company_name": company["company_name"],
                "cik": cik,
                "form_type": form,
                "filing_date": filing_date,
                "report_date": report_date,
                "accession_number": accession_number,
                "primary_document": primary_document,
                "primary_doc_description": str(recent.get("primaryDocDescription", [""] * len(forms))[index]).strip(),
                "filing_url": filing_url,
                "index_url": (
                    f"https://www.sec.gov/Archives/edgar/data/{cik_int}/"
                    f"{accession_compact}/index.json"
                ),
                "icb_subsector_code": company["icb"]["subsector_code"],
                "icb_subsector_label": company["icb"]["subsector_label"],
                "product_lane": company["product_lane"],
                "product_lane_label": company["product_lane_label"],
            }
        )
        selected_counts[form] += 1

        if all(count >= limit_per_form for count in selected_counts.values()):
            break

    return selected


def cache_filing_document(
    filing: dict[str, Any],
    *,
    refresh: bool,
    download_document: bool,
) -> dict[str, Any]:
    """Download or reuse one filing primary document and text extraction."""
    raw_path = filing_raw_path(filing)
    text_path = filing_text_path(filing)
    downloaded = False

    if download_document:
        if raw_path.exists() and not refresh:
            raw_bytes = raw_path.read_bytes()
        else:
            raw_bytes = fetch_bytes(filing["filing_url"])
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_bytes(raw_bytes)
            downloaded = True

        if text_path.exists() and not refresh:
            pass
        else:
            text = extract_text_from_filing(raw_bytes)
            text_path.parent.mkdir(parents=True, exist_ok=True)
            text_path.write_text(text, encoding="utf-8")

    return {
        **filing,
        "local_raw_path": str(raw_path.relative_to(BASE_DIR)) if raw_path.exists() else "",
        "local_text_path": str(text_path.relative_to(BASE_DIR)) if text_path.exists() else "",
        "cache_status": "downloaded" if downloaded else "cached_or_metadata_only",
    }


def filing_raw_path(filing: dict[str, Any]) -> Path:
    """Return local raw filing path."""
    extension = Path(filing["primary_document"]).suffix or ".html"
    accession = filing["accession_number"].replace("-", "")
    return (
        SEC_RAW_DIR
        / "filings"
        / filing["ticker"].upper()
        / f"{filing['form_type'].replace('/', '-')}_{filing['filing_date']}_{accession}{extension}"
    )


def filing_text_path(filing: dict[str, Any]) -> Path:
    """Return local extracted-text filing path."""
    accession = filing["accession_number"].replace("-", "")
    return (
        SEC_RAW_DIR
        / "filings"
        / filing["ticker"].upper()
        / f"{filing['form_type'].replace('/', '-')}_{filing['filing_date']}_{accession}.txt"
    )


def fetch_json(url: str) -> dict[str, Any]:
    """Fetch a JSON URL with SEC-friendly headers."""
    data = fetch_bytes(url)
    return json.loads(data.decode("utf-8"))


def fetch_bytes(url: str) -> bytes:
    """Fetch bytes with light SEC throttling."""
    headers = dict(DEFAULT_SEC_HEADERS)
    headers["Host"] = re.sub(r"^https?://([^/]+).*", r"\1", url)
    request = Request(url, headers=headers)
    context = ssl._create_unverified_context()
    try:
        with urlopen(request, timeout=60, context=context) as response:
            payload = response.read()
    except HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} for {url}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error for {url}: {exc.reason}") from exc
    time.sleep(REQUEST_SLEEP_SECONDS)
    return payload


def extract_text_from_filing(raw_bytes: bytes) -> str:
    """Extract readable text from a filing HTML/text primary document."""
    text = raw_bytes.decode("utf-8", errors="replace")
    text = re.sub(r"(?is)<script.*?</script>", " ", text)
    text = re.sub(r"(?is)<style.*?</style>", " ", text)
    text = re.sub(r"(?is)<ix:header.*?</ix:header>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def build_sec_company_profile(record: dict[str, Any]) -> dict[str, Any]:
    """Build a compact company profile for official-filing cache consumers."""
    return {
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "status": record["status"],
        "seed_company": record.get("seed_company", {}),
        "sec": record.get("sec", {}),
        "filing_count": len(record.get("filings", [])),
        "filings": [
            {
                "source_id": filing["source_id"],
                "form_type": filing["form_type"],
                "filing_date": filing["filing_date"],
                "report_date": filing["report_date"],
                "filing_url": filing["filing_url"],
                "local_raw_path": filing["local_raw_path"],
                "local_text_path": filing["local_text_path"],
            }
            for filing in record.get("filings", [])
        ],
    }


def summarize_seed_company(company: dict[str, Any]) -> dict[str, Any]:
    """Summarize company seed metadata."""
    return {
        "rank": company["rank"],
        "company_id": company["company_id"],
        "market_cap_display": company["market_cap_display"],
        "market_cap_usd_approx": company["market_cap_usd_approx"],
        "icb_sector_code": company["icb"]["sector_code"],
        "icb_sector_label": company["icb"]["sector_label"],
        "icb_subsector_code": company["icb"]["subsector_code"],
        "icb_subsector_label": company["icb"]["subsector_label"],
        "product_lane": company["product_lane"],
        "product_lane_label": company["product_lane_label"],
    }


def build_source_id(ticker: str, form_type: str, filing_date: str, accession_number: str) -> str:
    """Build a stable source id for a SEC filing."""
    cleaned_form = form_type.lower().replace("/", "_").replace("-", "_")
    accession = accession_number.replace("-", "")
    return f"src_sec_{ticker.lower()}_{cleaned_form}_{filing_date.replace('-', '')}_{accession}"


def company_sort_key(company: dict[str, Any]) -> tuple[int, str]:
    """Sort company dictionaries by rank."""
    rank = company.get("rank")
    return (rank if isinstance(rank, int) else 10**9, company.get("ticker", ""))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON from disk."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write stable JSON output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scope",
        choices=(
            "semiconductors",
            "electronic-components",
            "production-technology-equipment",
            "computer-hardware",
            "electronic-office-equipment",
            "computer-services",
            "software",
            "consumer-digital-services",
            "all-technology",
        ),
        default="semiconductors",
        help="Company scope to cache.",
    )
    parser.add_argument(
        "--forms",
        nargs="+",
        default=list(DEFAULT_FORM_TYPES),
        help="SEC form types to cache.",
    )
    parser.add_argument(
        "--limit-per-form",
        type=int,
        default=1,
        help="Maximum filings to cache per form type and company.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-download SEC metadata and filing documents even when cache exists.",
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="Cache SEC submissions and filing metadata without primary-document downloads.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    index = cache_official_filings(
        scope=args.scope,
        form_types=tuple(args.forms),
        limit_per_form=args.limit_per_form,
        refresh=args.refresh,
        download_documents=not args.metadata_only,
    )
    print("Official SEC filing cache updated.")
    print("Scope:", index["scope"])
    print("Company count:", index["company_count"])
    print("Resolved company count:", index["resolved_company_count"])
    print("Filing count:", index["filing_count"])
    print("Errors:", len(index["errors"]))
    print("Cache index:", str(SEC_CACHE_INDEX_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "semiconductors":
        print("Subsector SEC inventory:", str(SEMICONDUCTOR_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "electronic-components":
        print("Subsector SEC inventory:", str(ELECTRONIC_COMPONENTS_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "production-technology-equipment":
        print(
            "Subsector SEC inventory:",
            str(PRODUCTION_TECHNOLOGY_EQUIPMENT_SEC_INVENTORY_PATH.relative_to(BASE_DIR)),
        )
    if index["scope"] == "computer-hardware":
        print("Subsector SEC inventory:", str(COMPUTER_HARDWARE_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "electronic-office-equipment":
        print("Subsector SEC inventory:", str(ELECTRONIC_OFFICE_EQUIPMENT_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "computer-services":
        print("Subsector SEC inventory:", str(COMPUTER_SERVICES_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "software":
        print("Subsector SEC inventory:", str(SOFTWARE_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))
    if index["scope"] == "consumer-digital-services":
        print("Subsector SEC inventory:", str(CONSUMER_DIGITAL_SERVICES_SEC_INVENTORY_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
