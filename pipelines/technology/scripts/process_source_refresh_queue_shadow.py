"""Download and extract bounded filing deltas from the shadow refresh queue."""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import ssl
import subprocess
import time
from collections import Counter
from http.client import IncompleteRead
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import certifi
from bs4 import BeautifulSoup

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    CONTINUOUS_OUTPUT_DIR,
    read_csv,
    utc_now,
    write_csv,
    write_json,
)


SUPPORTED_FORMS = {"10-K", "10-Q", "20-F", "40-F"}
ANNUAL_FORMS = {"10-K", "20-F", "40-F"}
NUMERIC_GAP_TASK = "numeric_anchor_source_backfill_or_table_hierarchy_recheck"
PRODUCT_MAPPING_GAP_TASK = "recheck_product_lane_after_new_filing_or_product_evidence"
STATUS_FIELDS = [
    "source_document_id",
    "ticker",
    "form_type",
    "filed_date",
    "source_url",
    "status",
    "local_html_path",
    "local_text_path",
    "content_hash",
    "content_size",
    "download_attempts",
    "download_method",
    "evidence_count",
    "processed_at",
    "error",
]

SELECTION_FIELDS = [
    "selection_rank",
    "source_document_id",
    "ticker",
    "company_name",
    "form_type",
    "filed_date",
    "period_end",
    "source_url",
    "priority_mode",
    "priority_tier",
    "priority_score",
    "has_verified_products",
    "has_numeric_anchor_gap",
    "has_product_mapping_gap",
    "selection_reason",
]

EVIDENCE_FIELDS = [
    "evidence_id",
    "source_document_id",
    "ticker",
    "form_type",
    "filed_date",
    "period_end",
    "evidence_type",
    "matched_keyword",
    "evidence_snippet",
    "source_url",
    "local_text_path",
    "extraction_method",
    "llm_reasoning_status",
]

PATTERNS = {
    "revenue_disclosure": re.compile(
        r"\b(disaggregated revenue|net sales|revenue by|reportable segments?|segment revenue|total revenues?)\b",
        re.I,
    ),
    "product_change": re.compile(
        r"\b(new product|new platform|product family|product portfolio)\b|"
        r"\b(?:announced|introduced|launched)(?:\s+[A-Za-z0-9&-]+){0,8}\s+"
        r"(product|platform|software|hardware|module|system|solution|service)s?\b",
        re.I,
    ),
    "business_change": re.compile(
        r"\b(acquisition|divestiture|restructuring|discontinued operations|strategic partnership)\b",
        re.I,
    ),
}

PRODUCT_CONTEXT = re.compile(
    r"\b(product|platform|software|hardware|module|system|solution|service|processor|chip|device|application|feature)s?\b",
    re.I,
)


def load_value_priority_tickers(output_dir: Path) -> tuple[set[str], set[str], set[str]]:
    """Load current downstream coverage gaps without coupling to production data."""
    verified_tickers = {
        row.get("ticker", "").upper()
        for row in read_csv(output_dir / "verified_specific_product_registry_llm_guarded.csv")
        if row.get("ticker")
    }
    machine_queue = read_csv(output_dir.parent / "product_revenue_intelligence_v2_shadow" / "machine_research_queue.csv")
    numeric_gap_tickers = {
        row.get("ticker", "").upper()
        for row in machine_queue
        if row.get("ticker") and row.get("machine_task_type") == NUMERIC_GAP_TASK
    }
    product_mapping_gap_tickers = {
        row.get("ticker", "").upper()
        for row in machine_queue
        if row.get("ticker") and row.get("machine_task_type") == PRODUCT_MAPPING_GAP_TASK
    }
    return verified_tickers, numeric_gap_tickers, product_mapping_gap_tickers


def source_value_profile(
    row: dict[str, str],
    *,
    verified_tickers: set[str],
    numeric_gap_tickers: set[str],
    product_mapping_gap_tickers: set[str],
) -> dict[str, Any]:
    """Score a filing by downstream value using deterministic, explainable rules."""
    ticker = row.get("ticker", "").upper()
    has_verified_products = ticker in verified_tickers
    has_numeric_gap = ticker in numeric_gap_tickers
    has_mapping_gap = ticker in product_mapping_gap_tickers

    if has_verified_products and has_numeric_gap:
        tier, base_score = "P0_verified_product_and_numeric_gap", 500
    elif has_verified_products and has_mapping_gap:
        tier, base_score = "P1_verified_product_and_mapping_gap", 440
    elif has_verified_products:
        tier, base_score = "P2_verified_product_company", 380
    elif has_numeric_gap:
        tier, base_score = "P3_numeric_anchor_gap", 300
    elif has_mapping_gap:
        tier, base_score = "P4_product_mapping_gap", 240
    else:
        tier, base_score = "P5_standard_periodic_filing", 100

    form_type = row.get("form_type", "")
    form_score = 40 if form_type in ANNUAL_FORMS else 30
    review_score = 10 if row.get("review_priority") == "high" else 0
    reason_parts = [tier.removeprefix(tier.split("_", 1)[0] + "_").replace("_", " ")]
    reason_parts.append("annual filing" if form_type in ANNUAL_FORMS else "quarterly filing")
    return {
        "priority_tier": tier,
        "priority_score": base_score + form_score + review_score,
        "has_verified_products": has_verified_products,
        "has_numeric_anchor_gap": has_numeric_gap,
        "has_product_mapping_gap": has_mapping_gap,
        "selection_reason": "; ".join(reason_parts),
    }


def prioritize_source_rows(
    rows: list[dict[str, str]],
    *,
    verified_tickers: set[str],
    numeric_gap_tickers: set[str],
    product_mapping_gap_tickers: set[str],
    priority_mode: str = "value_weighted",
) -> list[dict[str, str]]:
    """Rank filings reproducibly, favoring value and first-pass company breadth."""
    if priority_mode not in {"value_weighted", "recency"}:
        raise ValueError(f"Unsupported priority mode: {priority_mode}")

    def sort_key(row: dict[str, str]) -> tuple[Any, ...]:
        date_key = int(re.sub(r"[^0-9]", "", row.get("filed_date", "")) or 0)
        if priority_mode == "value_weighted":
            profile = source_value_profile(
                row,
                verified_tickers=verified_tickers,
                numeric_gap_tickers=numeric_gap_tickers,
                product_mapping_gap_tickers=product_mapping_gap_tickers,
            )
            return (-profile["priority_score"], -date_key, row.get("ticker", ""), row.get("source_document_id", ""))
        return (
            -(1 if row.get("review_priority") == "high" else 0),
            -date_key,
            row.get("ticker", ""),
            row.get("source_document_id", ""),
        )

    ranked = sorted(rows, key=sort_key)
    if priority_mode == "recency":
        return ranked

    # The first pass takes the highest-value filing for each company. This grows
    # company coverage before downloading multiple historical filings per ticker.
    first_per_ticker: list[dict[str, str]] = []
    later_per_ticker: list[dict[str, str]] = []
    seen_tickers: set[str] = set()
    for row in ranked:
        ticker = row.get("ticker", "").upper()
        if ticker and ticker not in seen_tickers:
            seen_tickers.add(ticker)
            first_per_ticker.append(row)
        else:
            later_per_ticker.append(row)
    return first_per_ticker + later_per_ticker


def filing_payload_is_complete(raw: bytes) -> bool:
    """Accept protocol-truncated bytes only when the primary HTML visibly closes."""
    if not raw:
        return False
    tail = raw[-4096:].lower()
    return b"</html>" in tail or b"</sec-document>" in tail


def download_filing_bytes(
    source_url: str,
    *,
    max_attempts: int = 3,
    retry_backoff_seconds: float = 0.75,
    allow_curl_fallback: bool = True,
) -> tuple[bytes, int, str, str]:
    """Download a filing with bounded retries for transient or truncated reads."""
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        request = Request(
            source_url,
            headers={
                "User-Agent": "TechnologyCapstoneContinuousIntelligence/2.0 contact: capstone-research@example.com",
                "Accept": "text/html,text/plain,*/*",
                "Accept-Encoding": "identity",
            },
        )
        try:
            context = ssl.create_default_context(cafile=certifi.where())
            with urlopen(request, timeout=60, context=context) as response:
                raw = response.read()
            return raw, attempt, "", "python_urllib"
        except IncompleteRead as exc:
            raw = exc.partial or b""
            if filing_payload_is_complete(raw):
                return raw, attempt, "", "python_urllib_structurally_complete_partial"
            last_error = f"{exc}; payload_not_structurally_complete"
        except Exception as exc:
            last_error = str(exc)
        if attempt < max_attempts:
            time.sleep(retry_backoff_seconds * (2 ** (attempt - 1)))
    if allow_curl_fallback:
        curl_path = shutil.which("curl")
        if curl_path:
            try:
                completed = subprocess.run(
                    [
                        curl_path,
                        "--silent",
                        "--show-error",
                        "--fail",
                        "--location",
                        "--retry",
                        "2",
                        "--retry-all-errors",
                        "--connect-timeout",
                        "20",
                        "--max-time",
                        "120",
                        "--user-agent",
                        "TechnologyCapstoneContinuousIntelligence/2.0 contact: capstone-research@example.com",
                        source_url,
                    ],
                    capture_output=True,
                    timeout=150,
                    check=False,
                )
            except Exception as exc:
                last_error = f"{last_error}; curl_fallback={exc}"
                return b"", max_attempts + 1, last_error, "failed_all_methods"
            if completed.returncode == 0 and filing_payload_is_complete(completed.stdout):
                return completed.stdout, max_attempts + 1, "", "curl_fallback"
            curl_error = completed.stderr.decode("utf-8", errors="replace").strip()
            if completed.returncode == 0:
                curl_error = "payload_not_structurally_complete"
            last_error = f"{last_error}; curl_fallback={curl_error or f'exit_{completed.returncode}'}"
    return b"", max_attempts + int(allow_curl_fallback), last_error, "failed_all_methods"


def process_source_refresh_queue_shadow(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    limit: int = 10,
    forms: set[str] | None = None,
    sleep_seconds: float = 0.15,
    reextract: bool = False,
    priority_mode: str = "value_weighted",
    max_download_attempts: int = 3,
    retry_backoff_seconds: float = 0.75,
    retry_failed_only: bool = False,
    allow_curl_fallback: bool = True,
) -> dict[str, Any]:
    """Process recent high-value official filings with per-document failure isolation."""
    forms = forms or SUPPORTED_FORMS
    queue = [
        row
        for row in read_csv(output_dir / "source_refresh_queue.csv")
        if row.get("source_kind") == "sec_filing"
        and row.get("form_type") in forms
        and row.get("source_url", "").startswith("https://www.sec.gov/")
    ]
    prior_status = {
        row["source_document_id"]: row
        for row in read_csv(output_dir / "processed_source_refresh_status.csv")
        if row.get("source_document_id")
    }
    if retry_failed_only:
        pending = [
            row
            for row in queue
            if prior_status.get(row["source_document_id"], {}).get("status") == "download_failed"
        ]
    else:
        pending = [
            row
            for row in queue
            if reextract or prior_status.get(row["source_document_id"], {}).get("status") != "extracted_shadow"
        ]
    verified_tickers, numeric_gap_tickers, product_mapping_gap_tickers = load_value_priority_tickers(output_dir)
    selected = prioritize_source_rows(
        pending,
        verified_tickers=verified_tickers,
        numeric_gap_tickers=numeric_gap_tickers,
        product_mapping_gap_tickers=product_mapping_gap_tickers,
        priority_mode=priority_mode,
    )
    if limit > 0:
        selected = selected[:limit]

    selection_rows = []
    for rank, row in enumerate(selected, start=1):
        profile = source_value_profile(
            row,
            verified_tickers=verified_tickers,
            numeric_gap_tickers=numeric_gap_tickers,
            product_mapping_gap_tickers=product_mapping_gap_tickers,
        )
        selection_rows.append(
            {
                **row,
                **profile,
                "selection_rank": rank,
                "priority_mode": priority_mode,
            }
        )
    write_csv(output_dir / "source_refresh_selection_manifest.csv", selection_rows, SELECTION_FIELDS)

    cache_dir = output_dir / "raw" / "processed_sec_filings"
    status_rows = list(prior_status.values())
    status_by_id = {row["source_document_id"]: row for row in status_rows}
    evidence_rows = {
        row["evidence_id"]: row
        for row in read_csv(output_dir / "filing_delta_evidence.csv")
        if row.get("evidence_id")
    }
    for source in selected:
        source_id = source["source_document_id"]
        ticker = source["ticker"]
        company_dir = cache_dir / ticker
        html_path = company_dir / f"{source_id}.html"
        text_path = company_dir / f"{source_id}.txt"
        error = ""
        raw = b""
        raw, download_attempts, error, download_method = download_filing_bytes(
            source["source_url"],
            max_attempts=max_download_attempts,
            retry_backoff_seconds=retry_backoff_seconds,
            allow_curl_fallback=allow_curl_fallback,
        )
        processed_at = utc_now()
        extracted_rows: list[dict[str, str]] = []
        if raw:
            company_dir.mkdir(parents=True, exist_ok=True)
            html_path.write_bytes(raw)
            text = extract_filing_text(raw)
            text_path.write_text(text, encoding="utf-8")
            evidence_rows = {
                key: value
                for key, value in evidence_rows.items()
                if value.get("source_document_id") != source_id
            }
            extracted_rows = extract_evidence_windows(source=source, text=text, local_text_path=text_path)
            for evidence in extracted_rows:
                evidence_rows[evidence["evidence_id"]] = evidence
            status = "extracted_shadow"
            content_hash = hashlib.sha256(raw).hexdigest()
        else:
            status = "download_failed"
            content_hash = ""
        status_by_id[source_id] = {
            "source_document_id": source_id,
            "ticker": ticker,
            "form_type": source.get("form_type", ""),
            "filed_date": source.get("filed_date", ""),
            "source_url": source.get("source_url", ""),
            "status": status,
            "local_html_path": str(html_path) if raw else "",
            "local_text_path": str(text_path) if raw else "",
            "content_hash": content_hash,
            "content_size": len(raw),
            "download_attempts": download_attempts,
            "download_method": download_method,
            "evidence_count": len(extracted_rows),
            "processed_at": processed_at,
            "error": error,
        }
        write_csv(output_dir / "processed_source_refresh_status.csv", status_by_id.values(), STATUS_FIELDS)
        write_csv(output_dir / "filing_delta_evidence.csv", evidence_rows.values(), EVIDENCE_FIELDS)
        time.sleep(sleep_seconds)

    summary = {
        "status": "shadow_source_processing_complete",
        "generated_at": utc_now(),
        "selected_count": len(selected),
        "selected_company_count": len({row.get("ticker", "").upper() for row in selected if row.get("ticker")}),
        "priority_mode": priority_mode,
        "retry_failed_only": retry_failed_only,
        "selected_priority_tiers": dict(Counter(row["priority_tier"] for row in selection_rows)),
        "selected_forms": dict(Counter(row.get("form_type", "") for row in selected)),
        "selected_verified_product_company_count": sum(bool(row["has_verified_products"]) for row in selection_rows),
        "selected_numeric_gap_company_count": sum(bool(row["has_numeric_anchor_gap"]) for row in selection_rows),
        "selected_product_mapping_gap_company_count": sum(bool(row["has_product_mapping_gap"]) for row in selection_rows),
        "extracted_count": sum(status_by_id.get(row["source_document_id"], {}).get("status") == "extracted_shadow" for row in selected),
        "failed_count": sum(status_by_id.get(row["source_document_id"], {}).get("status") == "download_failed" for row in selected),
        "retry_recovered_count": sum(
            status_by_id.get(row["source_document_id"], {}).get("status") == "extracted_shadow"
            and int(status_by_id.get(row["source_document_id"], {}).get("download_attempts") or 1) > 1
            for row in selected
        ),
        "curl_fallback_recovered_count": sum(
            status_by_id.get(row["source_document_id"], {}).get("status") == "extracted_shadow"
            and status_by_id.get(row["source_document_id"], {}).get("download_method") == "curl_fallback"
            for row in selected
        ),
        "cumulative_extracted_source_count": sum(row.get("status") == "extracted_shadow" for row in status_by_id.values()),
        "cumulative_evidence_count": len(evidence_rows),
        "production_filing_cache_mutated": False,
    }
    write_json(output_dir / "source_refresh_processing_summary.json", summary)
    return summary


def extract_filing_text(raw: bytes) -> str:
    soup = BeautifulSoup(raw, "html.parser")
    for element in soup(["script", "style", "noscript", "svg"]):
        element.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()


def extract_evidence_windows(
    *,
    source: dict[str, str],
    text: str,
    local_text_path: Path,
    max_per_type: int = 3,
) -> list[dict[str, str]]:
    rows = []
    for evidence_type, pattern in PATTERNS.items():
        seen_snippets: set[str] = set()
        for match in pattern.finditer(text):
            start = max(0, match.start() - 260)
            end = min(len(text), match.end() + 420)
            snippet = re.sub(r"\s+", " ", text[start:end]).strip()
            snippet_key = snippet[:180].lower()
            if len(snippet) < 80 or snippet_key in seen_snippets:
                continue
            if evidence_type == "product_change":
                local_context = text[max(0, match.start() - 120) : min(len(text), match.end() + 220)]
                if not PRODUCT_CONTEXT.search(local_context):
                    continue
                if re.search(
                    r"\b(launched against|announced (?:the )?(?:appointment|retirement|restructuring|plan|program|initiative))\b",
                    local_context,
                    re.I,
                ):
                    continue
            seen_snippets.add(snippet_key)
            evidence_id = f"{source['source_document_id']}|{evidence_type}|{len(rows) + 1}"
            rows.append(
                {
                    "evidence_id": evidence_id,
                    "source_document_id": source["source_document_id"],
                    "ticker": source.get("ticker", ""),
                    "form_type": source.get("form_type", ""),
                    "filed_date": source.get("filed_date", ""),
                    "period_end": source.get("period_end", ""),
                    "evidence_type": evidence_type,
                    "matched_keyword": match.group(0),
                    "evidence_snippet": snippet[:900],
                    "source_url": source.get("source_url", ""),
                    "local_text_path": str(local_text_path),
                    "extraction_method": "deterministic_keyword_window_v1",
                    "llm_reasoning_status": "packet_ready_not_executed",
                }
            )
            if sum(row["evidence_type"] == evidence_type for row in rows) >= max_per_type:
                break
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--forms", default="10-K,10-Q,20-F,40-F")
    parser.add_argument("--sleep-seconds", type=float, default=0.15)
    parser.add_argument("--reextract", action="store_true")
    parser.add_argument("--priority-mode", choices=("value_weighted", "recency"), default="value_weighted")
    parser.add_argument("--max-download-attempts", type=int, default=3)
    parser.add_argument("--retry-backoff-seconds", type=float, default=0.75)
    parser.add_argument("--retry-failed-only", action="store_true")
    parser.add_argument("--no-curl-fallback", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = process_source_refresh_queue_shadow(
        output_dir=args.output_dir,
        limit=args.limit,
        forms={value.strip() for value in args.forms.split(",") if value.strip()},
        sleep_seconds=args.sleep_seconds,
        reextract=args.reextract,
        priority_mode=args.priority_mode,
        max_download_attempts=args.max_download_attempts,
        retry_backoff_seconds=args.retry_backoff_seconds,
        retry_failed_only=args.retry_failed_only,
        allow_curl_fallback=not args.no_curl_fallback,
    )
    print("Source refresh queue processed in shadow mode.")
    print(summary)


if __name__ == "__main__":
    main()
