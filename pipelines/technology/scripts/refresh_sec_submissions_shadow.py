"""Refresh SEC submissions metadata into an isolated shadow cache."""

from __future__ import annotations

import argparse
import json
import os
import ssl
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import certifi

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    BASE_DIR,
    CONTINUOUS_OUTPUT_DIR,
    SERVING_DB_PATH,
    connect_read_only,
    read_json,
    sha256_text,
    utc_now,
    write_csv,
    write_json,
)


SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
STATUS_FIELDS = [
    "ticker",
    "cik",
    "status",
    "prior_hash",
    "current_hash",
    "changed",
    "latest_filing_date",
    "local_path",
    "error",
]


def refresh_sec_submissions_shadow(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
    limit: int = 0,
    sleep_seconds: float = 0.12,
    retries: int = 2,
    resume_existing: bool = False,
) -> dict[str, Any]:
    """Fetch current metadata for every SEC-resolved company without touching the legacy cache."""
    cache_dir = output_dir / "raw" / "sec_submissions"
    cache_dir.mkdir(parents=True, exist_ok=True)
    with connect_read_only(db_path) as connection:
        companies = [
            dict(row)
            for row in connection.execute(
                "SELECT ticker,name,sec_cik FROM companies WHERE sec_cik IS NOT NULL AND sec_cik<>'' ORDER BY ticker"
            ).fetchall()
        ]
    if limit > 0:
        companies = companies[:limit]

    user_agent = os.getenv(
        "SEC_USER_AGENT",
        "TechnologyCapstoneContinuousIntelligence/2.0 contact: capstone-research@example.com",
    )
    rows = []
    for company_index, company in enumerate(companies, start=1):
        ticker = str(company["ticker"])
        cik = str(company["sec_cik"]).zfill(10)
        path = cache_dir / f"CIK{cik}.json"
        prior_payload = read_json(path, {})
        prior_hash = canonical_json_hash(prior_payload) if prior_payload else ""
        if resume_existing and prior_payload:
            recent_dates = prior_payload.get("filings", {}).get("recent", {}).get("filingDate", [])
            rows.append(
                {
                    "ticker": ticker,
                    "cik": cik,
                    "status": "resume_skipped_existing",
                    "prior_hash": prior_hash,
                    "current_hash": prior_hash,
                    "changed": "false",
                    "latest_filing_date": max((str(value) for value in recent_dates if value), default=""),
                    "local_path": str(path),
                    "error": "",
                }
            )
            if company_index % 25 == 0:
                write_csv(output_dir / "sec_submissions_refresh_status.csv", rows, STATUS_FIELDS)
            continue
        legacy_path = BASE_DIR / "data" / "raw" / "sec" / "submissions" / f"CIK{cik}.json"
        legacy_payload = read_json(legacy_path, {})
        if resume_existing and not prior_payload and legacy_payload:
            legacy_hash = canonical_json_hash(legacy_payload)
            recent_dates = legacy_payload.get("filings", {}).get("recent", {}).get("filingDate", [])
            rows.append(
                {
                    "ticker": ticker,
                    "cik": cik,
                    "status": "resume_using_legacy_cache",
                    "prior_hash": legacy_hash,
                    "current_hash": legacy_hash,
                    "changed": "false",
                    "latest_filing_date": max((str(value) for value in recent_dates if value), default=""),
                    "local_path": str(legacy_path),
                    "error": "live refresh not retried during resume; legacy metadata retained",
                }
            )
            if company_index % 25 == 0:
                write_csv(output_dir / "sec_submissions_refresh_status.csv", rows, STATUS_FIELDS)
            continue
        error = ""
        payload: dict[str, Any] = {}
        for attempt in range(retries + 1):
            try:
                request = Request(
                    SUBMISSIONS_URL.format(cik=cik),
                    headers={
                        "User-Agent": user_agent,
                        "Accept": "application/json",
                        "Accept-Encoding": "identity",
                    },
                )
                context = ssl.create_default_context(cafile=certifi.where())
                with urlopen(request, timeout=45, context=context) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                error = ""
                break
            except Exception as exc:  # One issuer/network failure must not abort the universe refresh.
                error = str(exc)
                if attempt < retries:
                    time.sleep(max(0.5, sleep_seconds * (attempt + 2)))
        if payload:
            write_json(path, payload)
            current_hash = canonical_json_hash(payload)
            status = "changed" if prior_hash and prior_hash != current_hash else "unchanged" if prior_hash else "created"
            recent_dates = payload.get("filings", {}).get("recent", {}).get("filingDate", [])
            latest_date = max((str(value) for value in recent_dates if value), default="")
        else:
            current_hash = prior_hash
            status = "fetch_failed_using_prior" if prior_payload else "fetch_failed"
            recent_dates = prior_payload.get("filings", {}).get("recent", {}).get("filingDate", [])
            latest_date = max((str(value) for value in recent_dates if value), default="")
        rows.append(
            {
                "ticker": ticker,
                "cik": cik,
                "status": status,
                "prior_hash": prior_hash,
                "current_hash": current_hash,
                "changed": str(status in {"changed", "created"}).lower(),
                "latest_filing_date": latest_date,
                "local_path": str(path),
                "error": error,
            }
        )
        if company_index % 25 == 0:
            write_csv(output_dir / "sec_submissions_refresh_status.csv", rows, STATUS_FIELDS)
        time.sleep(sleep_seconds)

    write_csv(output_dir / "sec_submissions_refresh_status.csv", rows, STATUS_FIELDS)
    summary = {
        "status": "shadow_metadata_refresh_complete",
        "generated_at": utc_now(),
        "company_count": len(rows),
        "success_count": sum(row["status"] in {"created", "changed", "unchanged", "resume_skipped_existing", "resume_using_legacy_cache"} for row in rows),
        "live_snapshot_count": sum(row["status"] in {"created", "changed", "unchanged", "resume_skipped_existing"} for row in rows),
        "legacy_fallback_count": sum(row["status"] == "resume_using_legacy_cache" for row in rows),
        "changed_or_created_count": sum(row["status"] in {"created", "changed"} for row in rows),
        "failure_count": sum(row["status"].startswith("fetch_failed") for row in rows),
        "production_cache_mutated": False,
    }
    write_json(output_dir / "sec_submissions_refresh_summary.json", summary)
    return summary


def canonical_json_hash(payload: dict[str, Any]) -> str:
    return sha256_text(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--sleep-seconds", type=float, default=0.12)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--resume", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = refresh_sec_submissions_shadow(
        output_dir=args.output_dir,
        db_path=args.db_path,
        limit=args.limit,
        sleep_seconds=args.sleep_seconds,
        retries=args.retries,
        resume_existing=args.resume,
    )
    print("SEC submissions metadata refreshed in shadow mode.")
    print(summary)


if __name__ == "__main__":
    main()
