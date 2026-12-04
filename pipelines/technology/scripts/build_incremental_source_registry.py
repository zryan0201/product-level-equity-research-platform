"""Build a versioned SEC and official-product source registry in shadow mode."""

from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    BASE_DIR,
    CONTINUOUS_OUTPUT_DIR,
    SERVING_DB_PATH,
    connect_read_only,
    normalize_text,
    read_csv,
    read_json,
    sha256_file,
    sha256_text,
    stable_id,
    utc_now,
    write_csv,
    write_json,
)


SEC_SUBMISSIONS_DIR = BASE_DIR / "data" / "raw" / "sec" / "submissions"
SEC_FILINGS_DIR = BASE_DIR / "data" / "raw" / "sec" / "filings"
PRODUCT_PAGE_CATALOG = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "official_company_product_page_catalog.json"
)
RELEVANT_FORMS = {"10-K", "10-Q", "20-F", "6-K", "8-K", "40-F"}
RELEVANT_8K_ITEMS = {"2.02"}
EXTRACTOR_VERSION = "continuous_source_registry_v2"

SOURCE_FIELDS = [
    "source_document_id",
    "ticker",
    "company_name",
    "source_kind",
    "source_type",
    "cik",
    "accession_number",
    "form_type",
    "filed_date",
    "period_end",
    "source_url",
    "local_path",
    "content_hash",
    "hash_method",
    "content_size",
    "first_seen_at",
    "last_seen_at",
    "change_status",
    "processing_status",
    "extractor_version",
]

QUEUE_FIELDS = [
    "source_document_id",
    "ticker",
    "company_name",
    "source_kind",
    "source_type",
    "cik",
    "accession_number",
    "form_type",
    "filed_date",
    "period_end",
    "source_url",
    "local_path",
    "change_status",
    "processing_status",
    "review_priority",
    "downstream_action",
]


def build_incremental_source_registry(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
    since_date: str = "2026-01-01",
    hash_content: bool = True,
) -> dict[str, Any]:
    """Scan cached and newly disclosed official sources without changing production data."""
    output_dir.mkdir(parents=True, exist_ok=True)
    registry_path = output_dir / "source_document_registry.csv"
    previous = {row["source_document_id"]: row for row in read_csv(registry_path)}
    generated_at = utc_now()

    company_maps = load_company_maps(db_path)
    local_filings = scan_local_filings(hash_content=hash_content)
    records = scan_sec_submissions(
        company_maps=company_maps,
        local_filings=local_filings,
        previous=previous,
        since_date=since_date,
        generated_at=generated_at,
        submissions_dirs=[SEC_SUBMISSIONS_DIR, output_dir / "raw" / "sec_submissions"],
    )
    records.extend(
        scan_product_pages(
            company_maps=company_maps,
            previous=previous,
            generated_at=generated_at,
            hash_content=hash_content,
            refresh_status={
                row["source_document_id"]: row
                for row in read_csv(output_dir / "official_product_page_refresh_status.csv")
                if row.get("source_document_id")
            },
        )
    )

    processed_sources = {
        row["source_document_id"]: row
        for row in read_csv(output_dir / "processed_source_refresh_status.csv")
        if row.get("source_document_id") and row.get("status") == "extracted_shadow"
    }
    for row in records:
        processed = processed_sources.get(row["source_document_id"])
        if not processed:
            continue
        row.update(
            {
                "local_path": processed.get("local_text_path", row.get("local_path", "")),
                "content_hash": processed.get("content_hash", row.get("content_hash", "")),
                "hash_method": "sha256",
                "content_size": processed.get("content_size", row.get("content_size", "")),
                "change_status": "processed_shadow",
                "processing_status": "extracted_shadow",
            }
        )

    current_ids = {row["source_document_id"] for row in records}
    for source_id, prior in previous.items():
        if source_id in current_ids:
            continue
        retired = dict(prior)
        retired.update(
            {
                "last_seen_at": generated_at,
                "change_status": "missing_from_current_scan",
                "processing_status": "review_required",
            }
        )
        records.append(retired)

    records = sorted(records, key=lambda row: (row["ticker"], row["source_kind"], row["filed_date"], row["source_document_id"]))
    queue = build_refresh_queue(records)
    write_csv(registry_path, records, SOURCE_FIELDS)
    write_csv(output_dir / "source_refresh_queue.csv", queue, QUEUE_FIELDS)

    summary = {
        "status": "generated_shadow_only",
        "generated_at": generated_at,
        "extractor_version": EXTRACTOR_VERSION,
        "since_date": since_date,
        "source_document_count": len(records),
        "company_count": len({row["ticker"] for row in records if row["ticker"]}),
        "source_kind_counts": dict(Counter(row["source_kind"] for row in records)),
        "change_status_counts": dict(Counter(row["change_status"] for row in records)),
        "processing_status_counts": dict(Counter(row["processing_status"] for row in records)),
        "refresh_queue_count": len(queue),
        "refresh_queue_company_count": len({row["ticker"] for row in queue}),
        "production_database_mutated": False,
        "registry_path": str(registry_path.relative_to(BASE_DIR)),
        "queue_path": str((output_dir / "source_refresh_queue.csv").relative_to(BASE_DIR)),
    }
    write_json(output_dir / "source_registry_summary.json", summary)
    return summary


def load_company_maps(db_path: Path) -> dict[str, dict[str, dict[str, str]]]:
    with connect_read_only(db_path) as connection:
        rows = connection.execute("SELECT ticker, name, sec_cik FROM companies").fetchall()
    by_ticker: dict[str, dict[str, str]] = {}
    by_cik: dict[str, dict[str, str]] = {}
    for row in rows:
        ticker = str(row["ticker"] or "").upper()
        cik = str(row["sec_cik"] or "").zfill(10) if row["sec_cik"] else ""
        record = {"ticker": ticker, "company_name": str(row["name"] or ""), "cik": cik}
        by_ticker[ticker] = record
        if cik:
            by_cik[cik] = record
    return {"by_ticker": by_ticker, "by_cik": by_cik}


def scan_local_filings(*, hash_content: bool) -> dict[str, dict[str, Any]]:
    """Index one text representation per locally cached SEC accession."""
    records: dict[str, dict[str, Any]] = {}
    filename_pattern = re.compile(r"^(?P<form>.+?)_(?P<date>\d{4}-\d{2}-\d{2})_(?P<accession>\d{18})\.txt$")
    if not SEC_FILINGS_DIR.exists():
        return records
    for path in SEC_FILINGS_DIR.glob("*/*.txt"):
        match = filename_pattern.match(path.name)
        if not match:
            continue
        accession_compact = match.group("accession")
        accession = f"{accession_compact[:10]}-{accession_compact[10:12]}-{accession_compact[12:]}"
        records[accession] = {
            "ticker": path.parent.name.upper(),
            "form_type": match.group("form"),
            "filed_date": match.group("date"),
            "local_path": str(path.relative_to(BASE_DIR)),
            "content_hash": sha256_file(path) if hash_content else sha256_text(f"{path.stat().st_size}|{path.stat().st_mtime_ns}"),
            "hash_method": "sha256" if hash_content else "size_mtime_sha256",
            "content_size": path.stat().st_size,
        }
    return records


def scan_sec_submissions(
    *,
    company_maps: dict[str, dict[str, dict[str, str]]],
    local_filings: dict[str, dict[str, Any]],
    previous: dict[str, dict[str, str]],
    since_date: str,
    generated_at: str,
    submissions_dirs: list[Path] | None = None,
) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    latest_local_date: dict[tuple[str, str], str] = {}
    for local in local_filings.values():
        key = (local["ticker"], local["form_type"])
        latest_local_date[key] = max(latest_local_date.get(key, ""), local["filed_date"])
    submission_paths: dict[str, Path] = {}
    for submissions_dir in submissions_dirs or [SEC_SUBMISSIONS_DIR]:
        for candidate in submissions_dir.glob("CIK*.json"):
            submission_paths[candidate.name] = candidate
    for path in sorted(submission_paths.values()):
        payload = read_json(path, {})
        cik = str(payload.get("cik") or path.stem.removeprefix("CIK")).zfill(10)
        company = company_maps["by_cik"].get(cik)
        if not company:
            tickers = [str(item).upper() for item in payload.get("tickers", [])]
            company = next((company_maps["by_ticker"][ticker] for ticker in tickers if ticker in company_maps["by_ticker"]), None)
        if not company:
            continue
        recent = payload.get("filings", {}).get("recent", {})
        accessions = recent.get("accessionNumber", [])
        for index, accession in enumerate(accessions):
            form_type = value_at(recent, "form", index)
            filed_date = value_at(recent, "filingDate", index)
            if form_type not in RELEVANT_FORMS or (since_date and filed_date and filed_date < since_date):
                continue
            if form_type == "8-K":
                items = {item.strip() for item in value_at(recent, "items", index).split(",") if item.strip()}
                if not (items & RELEVANT_8K_ITEMS):
                    continue
            local = local_filings.get(accession, {})
            primary_document = value_at(recent, "primaryDocument", index)
            cik_int = str(int(cik)) if cik.isdigit() else cik.lstrip("0")
            compact = accession.replace("-", "")
            source_url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{compact}/{primary_document}"
                if primary_document
                else f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{compact}/"
            )
            source_id = stable_id("src_sec", cik, accession)
            prior = previous.get(source_id)
            content_hash = str(local.get("content_hash") or "")
            has_local = bool(local.get("local_path"))
            historical_uncached = bool(
                not has_local
                and latest_local_date.get((company["ticker"], form_type), "")
                and filed_date <= latest_local_date[(company["ticker"], form_type)]
            )
            records[source_id] = source_record(
                source_id=source_id,
                ticker=company["ticker"],
                company_name=company["company_name"],
                source_kind="sec_filing",
                source_type=form_type,
                cik=cik,
                accession=accession,
                form_type=form_type,
                filed_date=filed_date,
                period_end=value_at(recent, "reportDate", index),
                source_url=source_url,
                local_path=str(local.get("local_path") or ""),
                content_hash=content_hash,
                hash_method=str(local.get("hash_method") or ""),
                content_size=local.get("content_size", ""),
                previous=prior,
                generated_at=generated_at,
                has_local=has_local,
                historical_uncached=historical_uncached,
            )

    for accession, local in local_filings.items():
        if any(row["accession_number"] == accession for row in records.values()):
            continue
        company = company_maps["by_ticker"].get(local["ticker"])
        if not company:
            continue
        source_id = stable_id("src_sec", company.get("cik", ""), accession)
        records[source_id] = source_record(
            source_id=source_id,
            ticker=company["ticker"],
            company_name=company["company_name"],
            source_kind="sec_filing",
            source_type=local["form_type"],
            cik=company.get("cik", ""),
            accession=accession,
            form_type=local["form_type"],
            filed_date=local["filed_date"],
            period_end="",
            source_url="",
            local_path=local["local_path"],
            content_hash=local["content_hash"],
            hash_method=str(local.get("hash_method") or ""),
            content_size=local["content_size"],
            previous=previous.get(source_id),
            generated_at=generated_at,
            has_local=True,
            historical_uncached=False,
        )
    return list(records.values())


def scan_product_pages(
    *,
    company_maps: dict[str, dict[str, dict[str, str]]],
    previous: dict[str, dict[str, str]],
    generated_at: str,
    hash_content: bool,
    refresh_status: dict[str, dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    payload = read_json(PRODUCT_PAGE_CATALOG, {})
    items = list(payload.get("records", []))
    known_source_ids = {
        stable_id("src_product", str(item.get("ticker") or "").upper(), str(item.get("source_url") or ""))
        for item in items
        if item.get("ticker") and item.get("source_url")
    }
    for source_id, refreshed in (refresh_status or {}).items():
        if source_id in known_source_ids or not refreshed.get("ticker") or not refreshed.get("source_url"):
            continue
        items.append(
            {
                "ticker": refreshed.get("ticker", ""),
                "source_url": refreshed.get("source_url", ""),
                "source_url_type": "same_domain_discovered_product_page",
            }
        )
        known_source_ids.add(source_id)
    records: dict[str, dict[str, Any]] = {}
    for item in items:
        ticker = str(item.get("ticker") or "").upper()
        company = company_maps["by_ticker"].get(ticker)
        source_url = str(item.get("source_url") or "")
        if not company or not source_url:
            continue
        source_id = stable_id("src_product", ticker, source_url)
        refreshed = (refresh_status or {}).get(source_id, {})
        local_rel = str(item.get("cache_text_path") or "")
        local_path = BASE_DIR / local_rel if local_rel else Path()
        has_local = bool(local_rel and local_path.exists())
        content_hash = ""
        hash_method = ""
        content_size: int | str = ""
        if has_local:
            content_hash = sha256_file(local_path) if hash_content else sha256_text(f"{local_path.stat().st_size}|{local_path.stat().st_mtime_ns}")
            hash_method = "sha256" if hash_content else "size_mtime_sha256"
            content_size = local_path.stat().st_size
        refreshed_text_path = str(refreshed.get("shadow_text_path") or "")
        if refreshed.get("status") in {"fetched", "changed"} and refreshed.get("current_hash"):
            content_hash = str(refreshed["current_hash"])
            hash_method = "live_html_sha256"
            content_size = refreshed.get("http_content_size", content_size)
            local_rel = refreshed_text_path or local_rel
            has_local = True
        records[source_id] = source_record(
            source_id=source_id,
            ticker=ticker,
            company_name=company["company_name"],
            source_kind="official_product_page",
            source_type=str(item.get("source_url_type") or "product_page"),
            cik=company.get("cik", ""),
            accession="",
            form_type="",
            filed_date="",
            period_end="",
            source_url=source_url,
            local_path=local_rel,
            content_hash=content_hash,
            hash_method=hash_method,
            content_size=content_size,
            previous=previous.get(source_id),
            generated_at=generated_at,
            has_local=has_local,
            historical_uncached=False,
        )
    return list(records.values())


def source_record(
    *,
    source_id: str,
    ticker: str,
    company_name: str,
    source_kind: str,
    source_type: str,
    cik: str,
    accession: str,
    form_type: str,
    filed_date: str,
    period_end: str,
    source_url: str,
    local_path: str,
    content_hash: str,
    hash_method: str,
    content_size: Any,
    previous: dict[str, str] | None,
    generated_at: str,
    has_local: bool,
    historical_uncached: bool,
) -> dict[str, Any]:
    prior_hash = str((previous or {}).get("content_hash") or "")
    prior_hash_method = str((previous or {}).get("hash_method") or "")
    if historical_uncached:
        change_status = "historical_uncached"
    elif previous is None:
        change_status = "baseline_existing" if has_local else "new_source_detected"
    elif has_local and hash_method and prior_hash_method != hash_method:
        change_status = "hash_method_upgraded"
    elif content_hash and prior_hash and content_hash != prior_hash:
        change_status = "source_changed"
    elif not has_local:
        change_status = "pending_download"
    else:
        change_status = "unchanged"
    if historical_uncached:
        processing_status = "historical_not_required"
    elif not has_local:
        processing_status = "pending_download"
    elif change_status in {"source_changed", "new_source_detected"}:
        processing_status = "pending_extraction"
    else:
        processing_status = "cached_baseline"
    return {
        "source_document_id": source_id,
        "ticker": ticker,
        "company_name": company_name,
        "source_kind": source_kind,
        "source_type": source_type,
        "cik": cik,
        "accession_number": accession,
        "form_type": form_type,
        "filed_date": filed_date,
        "period_end": period_end,
        "source_url": source_url,
        "local_path": local_path,
        "content_hash": content_hash,
        "hash_method": hash_method,
        "content_size": content_size,
        "first_seen_at": (previous or {}).get("first_seen_at") or generated_at,
        "last_seen_at": generated_at,
        "change_status": change_status,
        "processing_status": processing_status,
        "extractor_version": EXTRACTOR_VERSION,
    }


def build_refresh_queue(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    queue = []
    for row in records:
        if row["processing_status"] not in {"pending_download", "pending_extraction", "review_required"}:
            continue
        form_type = row.get("form_type", "")
        if row["source_kind"] == "sec_filing" and form_type in {"10-K", "10-Q", "20-F", "40-F"}:
            priority = "high"
        elif row["change_status"] == "source_changed":
            priority = "high"
        else:
            priority = "medium"
        action = (
            "download_then_extract_revenue_products_and_business_changes"
            if row["processing_status"] == "pending_download"
            else "extract_delta_then_rebuild_company_neighborhood"
        )
        queue.append({**row, "review_priority": priority, "downstream_action": action})
    priority_order = {"high": 0, "medium": 1, "low": 2}
    return sorted(queue, key=lambda row: (priority_order[row["review_priority"]], row["filed_date"], row["ticker"]), reverse=False)


def value_at(payload: dict[str, Any], key: str, index: int) -> str:
    values = payload.get(key, [])
    if not isinstance(values, list) or index >= len(values):
        return ""
    return str(values[index] or "")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    parser.add_argument("--since-date", default="2026-01-01")
    parser.add_argument("--metadata-hash-only", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_incremental_source_registry(
        output_dir=args.output_dir,
        db_path=args.db_path,
        since_date=args.since_date,
        hash_content=not args.metadata_hash_only,
    )
    print("Incremental source registry generated in shadow mode.")
    print("sources:", summary["source_document_count"])
    print("refresh queue:", summary["refresh_queue_count"])


if __name__ == "__main__":
    main()
