"""Import analyst-checked Electronic Components revenue/product review workbook."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

try:
    import pandas as pd
except ImportError as exc:  # pragma: no cover - surfaced as a runtime setup issue.
    raise RuntimeError("pandas is required to import manual review workbooks.") from exc

from build_electronic_components_revenue_product_map import (
    REVENUE_MANUAL_OVERRIDES_JSON_PATH,
    REVENUE_PRODUCT_MAP_JSON_PATH,
)
from build_electronic_components_source_backed_full import FULL_OUTPUT_PATH, stable_id
from build_electronic_components_subsector_pipeline import REVIEW_DIR
from icb_technology_taxonomy import BASE_DIR

REVENUE_MANUAL_OVERRIDES_CSV_PATH = REVIEW_DIR / "revenue_product_manual_overrides.csv"
DEFAULT_SHEET = "Final_Output"

CSV_FIELDS = [
    "ticker",
    "company_name",
    "manual_decision",
    "verification_status",
    "manual_confidence",
    "qa_action",
    "second_pass_check",
    "source_count",
    "source_1_name",
    "source_1_revenue",
    "source_1_percent",
    "source_2_name",
    "source_2_revenue",
    "source_2_percent",
    "source_3_name",
    "source_3_revenue",
    "source_3_percent",
    "manual_notes",
    "manual_source_url",
]


def build_manual_overrides(
    workbook_path: Path,
    *,
    sheet_name: str = DEFAULT_SHEET,
    merge_existing: bool = False,
) -> dict[str, Any]:
    """Build manual override registry from the checked workbook."""
    workbook_path = workbook_path.expanduser().resolve()
    current_records = load_context_records()
    rows = pd.read_excel(workbook_path, sheet_name=sheet_name).to_dict("records")

    records = []
    skipped_rows = []
    for row_number, row in enumerate(rows, start=2):
        ticker = clean_cell(row.get("ticker")).upper()
        decision = normalize_decision(row.get("manual_decision"))
        if not ticker or not decision:
            skipped_rows.append({"row_number": row_number, "ticker": ticker, "reason": "missing_ticker_or_decision"})
            continue
        current_record = current_records.get(ticker)
        if not current_record:
            skipped_rows.append({"row_number": row_number, "ticker": ticker, "reason": "ticker_missing_from_current_map"})
            continue

        sources = []
        if decision != "needs_more_research":
            sources = build_manual_sources(row, current_record, workbook_path)

        records.append(
            {
                "ticker": ticker,
                "company_name": clean_cell(row.get("company_name")) or current_record.get("company_name", ""),
                "manual_decision": decision,
                "manual_decision_raw": clean_cell(row.get("manual_decision")),
                "source_file": str(workbook_path),
                "source_sheet": sheet_name,
                "reviewer": "manual_review",
                "reviewed_at": date.today().isoformat(),
                "notes": clean_cell(row.get("manual_notes")),
                "source_urls": clean_cell(row.get("manual_source_url")),
                "verification_status": clean_cell(row.get("verification_status")),
                "manual_confidence": clean_cell(row.get("manual_confidence")),
                "qa_action": clean_cell(row.get("qa_action")),
                "second_pass_check": clean_cell(row.get("second_pass_check")),
                "final_source_count": int_or_none(row.get("final_source_count")),
                "clear_current_sources": should_clear_current_sources(row),
                "top_revenue_sources": sources,
            }
        )

    if merge_existing and REVENUE_MANUAL_OVERRIDES_JSON_PATH.exists():
        existing_payload = load_json(REVENUE_MANUAL_OVERRIDES_JSON_PATH)
        records = merge_records(existing_payload.get("records", []), records)
        skipped_rows = existing_payload.get("skipped_rows", []) + skipped_rows

    payload = {
        "registry_id": "electronic_components_revenue_product_manual_overrides",
        "source_file": str(workbook_path),
        "source_sheet": sheet_name,
        "generated_at": date.today().isoformat(),
        "raw_row_count": len(records),
        "imported_row_count": len(rows),
        "override_count": len(records),
        "skipped_row_count": len(skipped_rows),
        "decision_counts": count_values(records, "manual_decision"),
        "source_row_count": sum(len(record.get("top_revenue_sources", [])) for record in records),
        "merge_existing": merge_existing,
        "records": records,
        "skipped_rows": skipped_rows,
    }
    write_json(REVENUE_MANUAL_OVERRIDES_JSON_PATH, payload)
    write_csv(REVENUE_MANUAL_OVERRIDES_CSV_PATH, [csv_row(record) for record in records], CSV_FIELDS)
    return payload


def load_context_records() -> dict[str, dict[str, Any]]:
    """Load company/product context without requiring a pre-existing revenue map."""
    records: dict[str, dict[str, Any]] = {}
    if FULL_OUTPUT_PATH.exists():
        full = load_json(FULL_OUTPUT_PATH)
        products_by_company = {
            product["company_id"]: product
            for product in full.get("products", [])
            if product.get("company_id")
        }
        for profile in full.get("company_profiles", []):
            ticker = profile.get("ticker", "").upper()
            product = products_by_company.get(profile.get("company_id"), {})
            if not ticker:
                continue
            records[ticker] = {
                "ticker": ticker,
                "company_name": profile.get("company_name", ""),
                "product_lane": product.get("product_lane", ""),
                "product_lane_label": product.get("product_lane_label", ""),
                "top_revenue_sources": [],
            }
    if REVENUE_PRODUCT_MAP_JSON_PATH.exists():
        revenue_map = load_json(REVENUE_PRODUCT_MAP_JSON_PATH)
        for record in revenue_map.get("company_records", []):
            ticker = record.get("ticker", "").upper()
            if ticker:
                records[ticker] = record
    return records


def merge_records(
    existing_records: list[dict[str, Any]],
    incoming_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge incoming manual reviews by ticker while preserving prior reviewed rows."""
    merged: dict[str, dict[str, Any]] = {}
    order = []
    for record in existing_records + incoming_records:
        ticker = record.get("ticker", "").upper()
        if not ticker:
            continue
        if ticker not in merged:
            order.append(ticker)
        merged[ticker] = record
    return [merged[ticker] for ticker in order]


def build_manual_sources(
    row: dict[str, Any],
    current_record: dict[str, Any],
    workbook_path: Path,
) -> list[dict[str, Any]]:
    """Build normalized manual source records from final source columns."""
    sources = []
    decision = normalize_decision(row.get("manual_decision"))
    for rank in range(1, 4):
        source_name = clean_cell(row.get(f"final_source_{rank}"))
        if not source_name or source_name.lower() == "manual follow-up required":
            continue
        products = split_products(row.get(f"final_products_{rank}"))
        if not products:
            products = products_from_current_source(current_record, source_name)
        revenue = parse_revenue(row.get(f"final_revenue_{rank}"))
        percent = parse_percent(row.get(f"final_percent_{rank}"))
        evidence = manual_evidence(row, current_record, source_name, rank, workbook_path)
        if decision == "keep_current":
            evidence = matching_current_evidence(current_record, source_name) + evidence
        product_records = [
            manual_product_record(product_name, source_name, current_record, row, evidence)
            for product_name in products
        ]
        sources.append(
            {
                "rank": rank,
                "source_name": source_name,
                "revenue": revenue["value"],
                "revenue_currency": revenue["currency"],
                "revenue_unit": revenue["unit"],
                "revenue_percent": percent["value"],
                "revenue_percent_display": percent["display"],
                "revenue_known": revenue["value"] is not None or percent["value"] is not None,
                "revenue_display": revenue["display"],
                "extraction_method": "manual_revenue_product_override",
                "confidence": clean_cell(row.get("manual_confidence")) or "manual_reviewed",
                "important_products": products,
                "important_product_records": product_records,
                "evidence": evidence,
                "review_note": "Manual revenue/product review imported from analyst-checked workbook.",
            }
        )
    return sources


def manual_product_record(
    product_name: str,
    source_name: str,
    current_record: dict[str, Any],
    row: dict[str, Any],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build one manually reviewed product record."""
    ticker = current_record["ticker"]
    product_lane = current_record.get("product_lane", "")
    product_lane_label = current_record.get("product_lane_label", "")
    notes = clean_cell(row.get("manual_notes"))
    verification = clean_cell(row.get("verification_status"))
    description_parts = [
        f"{product_name} is manually reviewed under {source_name} for {current_record['company_name']}.",
        f"The pipeline maps it to {product_lane_label}.",
    ]
    if verification:
        description_parts.append(f"Verification status: {verification}.")
    if notes:
        description_parts.append(notes)
    return {
        "product_id": stable_id(ticker, source_name, product_name, product_lane),
        "product_name": product_name,
        "product_description": " ".join(description_parts),
        "product_lane": product_lane,
        "product_lane_label": product_lane_label,
        "matched_terms": [],
        "evidence": evidence,
    }


def manual_evidence(
    row: dict[str, Any],
    current_record: dict[str, Any],
    source_name: str,
    rank: int,
    workbook_path: Path,
) -> list[dict[str, Any]]:
    """Build manual-review provenance evidence."""
    ticker = current_record["ticker"]
    notes = clean_cell(row.get("manual_notes"))
    url = clean_cell(row.get("manual_source_url"))
    verification = clean_cell(row.get("verification_status"))
    qa_action = clean_cell(row.get("qa_action"))
    return [
        {
            "source_id": stable_id("manual_revenue_override", ticker, rank, source_name),
            "evidence_role": "manual_revenue_product_override",
            "matched_term": source_name,
            "matched_anchor": verification or qa_action or source_name,
            "match_level": "manual_review",
            "snippet": notes,
            "source_url": url,
            "local_workbook_path": str(workbook_path),
        }
    ]


def matching_current_evidence(current_record: dict[str, Any], source_name: str) -> list[dict[str, Any]]:
    """Carry current source-backed evidence when the manual review keeps the same source."""
    normalized = normalize_label(source_name)
    for source in current_record.get("top_revenue_sources", []):
        if normalize_label(source.get("source_name", "")) == normalized:
            return source.get("evidence", [])
    return []


def products_from_current_source(current_record: dict[str, Any], source_name: str) -> list[str]:
    """Use existing products when the manual row keeps the current source but leaves products blank."""
    normalized = normalize_label(source_name)
    for source in current_record.get("top_revenue_sources", []):
        if normalize_label(source.get("source_name", "")) == normalized:
            return source.get("important_products", [])
    return []


def parse_revenue(value: Any) -> dict[str, Any]:
    """Parse a display revenue value while preserving the original label."""
    text = clean_cell(value)
    if not text or is_not_disclosed(text):
        return {"value": None, "currency": "", "unit": "", "display": ""}
    currency_match = re.search(r"\b(USD|EUR|GBP|JPY|CNY|CAD|AUD)\b", text, re.IGNORECASE)
    number_match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", text)
    unit_match = re.search(r"\b(billion|million|thousand|as_reported)\b", text, re.IGNORECASE)
    parsed = None
    if number_match:
        parsed = float(number_match.group(0).replace(",", ""))
    return {
        "value": parsed,
        "currency": currency_match.group(1).upper() if currency_match else "",
        "unit": unit_match.group(1).lower() if unit_match else "",
        "display": text,
    }


def parse_percent(value: Any) -> dict[str, Any]:
    """Parse a percentage value while preserving the original label."""
    text = clean_cell(value)
    if not text or is_not_disclosed(text):
        return {"value": None, "display": ""}
    match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", text)
    return {"value": float(match.group(0).replace(",", "")) if match else None, "display": text}


def split_products(value: Any) -> list[str]:
    """Split workbook product cells into product names."""
    text = clean_cell(value)
    if not text or text.lower() == "see original product context":
        return []
    return [part.strip() for part in re.split(r"\s*\|\s*", text) if part.strip()]


def should_clear_current_sources(row: dict[str, Any]) -> bool:
    """Return whether a needs-more-research row should remove bad current sources."""
    if normalize_decision(row.get("manual_decision")) != "needs_more_research":
        return False
    context = " ".join(
        clean_cell(row.get(field))
        for field in ["verification_status", "qa_action", "second_pass_check", "manual_notes"]
    ).lower()
    bad_context_terms = [
        "invalid_financial_row",
        "false_financial",
        "non_operating",
        "balance item",
        "related-party balance",
        "unstable_product_context",
        "too unstable",
    ]
    return any(term in context for term in bad_context_terms)


def normalize_decision(value: Any) -> str:
    """Normalize manual decision labels."""
    decision = clean_cell(value).lower().replace(" ", "_")
    if decision.startswith("verified_replace") or "replace_bad" in decision:
        return "replace"
    if decision.startswith("verified_keep"):
        return "keep_current"
    if decision.startswith("keep_needs_more_research"):
        return "needs_more_research"
    aliases = {
        "keep": "keep_current",
        "keep_current": "keep_current",
        "replace": "replace",
        "revise": "replace",
        "reject": "reject",
        "needs_more_research": "needs_more_research",
        "need_more_research": "needs_more_research",
    }
    return aliases.get(decision, decision)


def clean_cell(value: Any) -> str:
    """Convert workbook cells into clean strings."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none"}:
        return ""
    return re.sub(r"\s+", " ", text)


def is_not_disclosed(text: str) -> bool:
    """Return whether a cell explicitly means no disclosed revenue value."""
    lowered = text.lower()
    return "not disclosed" in lowered or lowered in {"n/a", "na", "-"}


def int_or_none(value: Any) -> int | None:
    """Parse optional integer cells."""
    text = clean_cell(value)
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def normalize_label(value: str) -> str:
    """Normalize labels for source matching."""
    return re.sub(r"\s+", " ", str(value or "").lower()).strip(" -*:")


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def csv_row(record: dict[str, Any]) -> dict[str, str]:
    """Flatten one override record for audit CSV."""
    row = {
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "manual_decision": record["manual_decision"],
        "verification_status": record.get("verification_status", ""),
        "manual_confidence": record.get("manual_confidence", ""),
        "qa_action": record.get("qa_action", ""),
        "second_pass_check": record.get("second_pass_check", ""),
        "source_count": str(len(record.get("top_revenue_sources", []))),
        "manual_notes": record.get("notes", ""),
        "manual_source_url": record.get("source_urls", ""),
    }
    for index in range(3):
        source = record.get("top_revenue_sources", [])[index] if index < len(record.get("top_revenue_sources", [])) else {}
        prefix = f"source_{index + 1}"
        row[f"{prefix}_name"] = source.get("source_name", "")
        row[f"{prefix}_revenue"] = source.get("revenue_display", "")
        row[f"{prefix}_percent"] = source.get("revenue_percent_display", "")
    return row


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path, help="Path to completed manual revenue review workbook.")
    parser.add_argument("--sheet", default=DEFAULT_SHEET, help="Sheet name to import.")
    parser.add_argument(
        "--merge-existing",
        action="store_true",
        help="Merge workbook rows into the existing override registry by ticker.",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_manual_overrides(args.workbook, sheet_name=args.sheet, merge_existing=args.merge_existing)
    print("Electronic Components manual revenue overrides written.")
    print("Raw rows:", payload["raw_row_count"])
    print("Imported rows:", payload["imported_row_count"])
    print("Overrides:", payload["override_count"])
    print("Decision counts:", payload["decision_counts"])
    print("Source rows:", payload["source_row_count"])
    print("Output:", str(REVENUE_MANUAL_OVERRIDES_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
