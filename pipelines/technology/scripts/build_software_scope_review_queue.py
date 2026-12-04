"""Build a company-level manual review queue for the Software subsector."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_software_subsector_pipeline import SOFTWARE_DIR
from icb_technology_taxonomy import BASE_DIR


OUTPUT_DIR = SOFTWARE_DIR / "review" / f"scope_review_{date.today().strftime('%Y%m%d')}"
FULL_PATH = SOFTWARE_DIR / "outputs" / "source_backed_full_pipeline.json"
REVENUE_MAP_PATH = SOFTWARE_DIR / "outputs" / "revenue_product_map.json"
NLP_PATH = SOFTWARE_DIR / "outputs" / "nlp_comparable_discovery.json"
MANUAL_ACCURACY_PATH = SOFTWARE_DIR / "outputs" / "manual_accuracy_review_registry.json"
OUTPUT_CSV = OUTPUT_DIR / f"software_scope_manual_review_queue_{date.today().strftime('%Y%m%d')}.csv"
HIGH_PRIORITY_CSV = OUTPUT_DIR / f"software_high_priority_manual_review_queue_{date.today().strftime('%Y%m%d')}.csv"
SUMMARY_JSON = OUTPUT_DIR / f"software_scope_manual_review_summary_{date.today().strftime('%Y%m%d')}.json"

FIELDS = [
    "review_priority",
    "review_bucket",
    "ticker",
    "company_name",
    "rank",
    "market_cap_usd_approx",
    "icb_subsector_code",
    "icb_subsector_label",
    "product_lane",
    "product_lane_label",
    "source_backed_status",
    "annual_filing_form_type",
    "annual_filing_date",
    "revenue_context_status",
    "source_1_name",
    "source_1_revenue",
    "source_1_percent",
    "source_1_products",
    "source_1_product_descriptions",
    "source_1_confidence",
    "source_1_extraction_method",
    "source_2_name",
    "source_2_revenue",
    "source_2_percent",
    "source_2_products",
    "source_2_product_descriptions",
    "source_2_confidence",
    "source_2_extraction_method",
    "source_3_name",
    "source_3_revenue",
    "source_3_percent",
    "source_3_products",
    "source_3_product_descriptions",
    "source_3_confidence",
    "source_3_extraction_method",
    "product_entities",
    "product_entity_descriptions",
    "nlp_top_candidates",
    "risk_flags",
    "suggested_manual_question",
    "suggested_next_action",
    "manual_accuracy_decision",
    "manual_effective_scope_status",
    "manual_corrected_fit_status",
    "manual_confidence",
    "reviewer_final_decision",
    "reviewer_corrected_fit_status",
    "reviewer_keep_in_active_display",
    "reviewer_business_lane",
    "reviewer_revenue_source_status",
    "reviewer_corrected_source_1_name",
    "reviewer_corrected_source_1_revenue_or_metric",
    "reviewer_corrected_source_2_name",
    "reviewer_corrected_source_2_revenue_or_metric",
    "reviewer_corrected_source_3_name",
    "reviewer_corrected_source_3_revenue_or_metric",
    "reviewer_notes",
    "reviewer_source_url",
    "reviewer_confidence",
    "reviewer_completion_status",
    "reviewer_completed_at",
]


def build_scope_review_queue() -> dict[str, Any]:
    """Build the company-level Software manual review queue."""
    full_payload = load_json(FULL_PATH)
    revenue_payload = load_json(REVENUE_MAP_PATH)
    nlp_payload = load_json(NLP_PATH)
    manual_index = load_manual_accuracy_index()

    revenue_by_ticker = {
        record["ticker"].upper(): record
        for record in revenue_payload.get("company_records", [])
        if record.get("ticker")
    }
    product_by_ticker = {
        product["ticker"].upper(): product
        for product in full_payload.get("products", [])
        if product.get("ticker")
    }
    review_flags_by_ticker = review_flags(full_payload)
    nlp_by_ticker = nlp_top_candidates(nlp_payload)

    rows = []
    for profile in full_payload.get("company_profiles", []):
        ticker = profile["ticker"].upper()
        revenue_record = revenue_by_ticker.get(ticker, {})
        product = product_by_ticker.get(ticker, {})
        flags = review_flags_by_ticker.get(ticker, [])
        flags.extend(revenue_flags(revenue_record))
        flags.extend(nlp_flags(nlp_by_ticker.get(ticker, [])))
        flags = dedupe(flags)
        manual_record = manual_index.get(ticker, {})

        row = {
            "review_priority": priority_for(profile, product, revenue_record, flags, manual_record),
            "review_bucket": bucket_for(profile, product, revenue_record, flags, manual_record),
            "ticker": ticker,
            "company_name": profile.get("company_name", ""),
            "rank": profile.get("rank", ""),
            "market_cap_usd_approx": profile.get("market_cap_usd_approx", ""),
            "icb_subsector_code": profile.get("icb_subsector_code", ""),
            "icb_subsector_label": profile.get("icb_subsector_label", ""),
            "product_lane": profile.get("product_lane", ""),
            "product_lane_label": profile.get("product_lane_label", ""),
            "source_backed_status": product.get("source_backed_status", profile.get("source_backed_status", "")),
            "annual_filing_form_type": profile.get("annual_filing_form_type", ""),
            "annual_filing_date": profile.get("annual_filing_date", ""),
            "revenue_context_status": revenue_record.get("revenue_context_status", ""),
            "product_entities": " | ".join(source_products(revenue_record)),
            "product_entity_descriptions": " | ".join(source_product_descriptions(revenue_record)),
            "nlp_top_candidates": format_nlp(nlp_by_ticker.get(ticker, [])),
            "risk_flags": " | ".join(flags),
            "suggested_manual_question": manual_question(profile, revenue_record, flags),
            "suggested_next_action": next_action(profile, revenue_record, flags),
            "manual_accuracy_decision": manual_record.get("manual_accuracy_decision", ""),
            "manual_effective_scope_status": manual_record.get("manual_effective_scope_status", ""),
            "manual_corrected_fit_status": manual_record.get("corrected_fit_status", ""),
            "manual_confidence": manual_record.get("manual_confidence", ""),
            "reviewer_final_decision": "",
            "reviewer_corrected_fit_status": "",
            "reviewer_keep_in_active_display": "",
            "reviewer_business_lane": "",
            "reviewer_revenue_source_status": "",
            "reviewer_corrected_source_1_name": "",
            "reviewer_corrected_source_1_revenue_or_metric": "",
            "reviewer_corrected_source_2_name": "",
            "reviewer_corrected_source_2_revenue_or_metric": "",
            "reviewer_corrected_source_3_name": "",
            "reviewer_corrected_source_3_revenue_or_metric": "",
            "reviewer_notes": "",
            "reviewer_source_url": "",
            "reviewer_confidence": "",
            "reviewer_completion_status": "",
            "reviewer_completed_at": "",
        }
        row.update(source_columns(revenue_record))
        rows.append({field: str(row.get(field, "") or "") for field in FIELDS})

    rows = sorted(rows, key=sort_key)
    high_rows = [row for row in rows if row["review_priority"].startswith("high")]
    write_csv(OUTPUT_CSV, rows)
    write_csv(HIGH_PRIORITY_CSV, high_rows)
    summary = {
        "queue_id": "software_scope_manual_review_queue_v1",
        "status": "generated",
        "row_count": len(rows),
        "high_priority_row_count": len(high_rows),
        "priority_counts": dict(Counter(row["review_priority"] for row in rows)),
        "bucket_counts": dict(Counter(row["review_bucket"] for row in rows)),
        "revenue_context_counts": dict(Counter(row["revenue_context_status"] for row in rows)),
        "output_csv": str(OUTPUT_CSV.relative_to(BASE_DIR)),
        "high_priority_csv": str(HIGH_PRIORITY_CSV.relative_to(BASE_DIR)),
    }
    write_json(SUMMARY_JSON, summary)
    return summary


def review_flags(payload: dict[str, Any]) -> dict[str, list[str]]:
    """Collect source-backed review flags by ticker."""
    flags: dict[str, list[str]] = defaultdict(list)
    for item in payload.get("review_queue", []):
        ticker = str(item.get("ticker", "")).upper()
        if not ticker:
            continue
        flags[ticker].append(str(item.get("review_type", "")))
    return flags


def revenue_flags(record: dict[str, Any]) -> list[str]:
    """Return revenue-map risk flags."""
    status = record.get("revenue_context_status", "")
    flags = []
    if status == "heuristic_lane_fallback":
        flags.append("revenue_heuristic_lane_fallback")
    if status == "source_backed_text_extraction":
        flags.append("revenue_text_only_no_numeric_amount")
    if not record.get("top_revenue_sources"):
        flags.append("missing_top_revenue_sources")
    if not any(source.get("revenue_known") for source in record.get("top_revenue_sources", [])):
        flags.append("no_numeric_source_level_revenue")
    return flags


def nlp_flags(candidates: list[dict[str, Any]]) -> list[str]:
    """Return high-level NLP risk flags for one ticker."""
    output = []
    for candidate in candidates[:3]:
        for flag in candidate.get("risk_flags", []):
            if flag in {"cross_taxonomy", "anchor_generic_or_incomplete_product_evidence", "peer_generic_or_incomplete_product_evidence"}:
                output.append(flag)
    return output


def nlp_top_candidates(payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Group top NLP candidates by anchor ticker."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in payload.get("candidate_records", []):
        ticker = str(candidate.get("anchor_ticker", "")).upper()
        if ticker:
            grouped[ticker].append(candidate)
    for ticker, rows in grouped.items():
        grouped[ticker] = sorted(rows, key=lambda row: float(row.get("hybrid_score") or 0), reverse=True)[:8]
    return grouped


def load_manual_accuracy_index() -> dict[str, dict[str, str]]:
    """Load manual accuracy records keyed by ticker."""
    if not MANUAL_ACCURACY_PATH.exists():
        return {}
    payload = load_json(MANUAL_ACCURACY_PATH)
    return {
        str(record.get("ticker", "")).upper(): record
        for record in payload.get("records", [])
        if record.get("ticker")
    }


def source_columns(record: dict[str, Any]) -> dict[str, str]:
    """Flatten top three source records."""
    output: dict[str, str] = {}
    sources = record.get("top_revenue_sources", [])
    for index in range(1, 4):
        source = sources[index - 1] if index <= len(sources) else {}
        output[f"source_{index}_name"] = source.get("source_name", "")
        output[f"source_{index}_revenue"] = revenue_display(source)
        output[f"source_{index}_percent"] = percent_display(source)
        output[f"source_{index}_products"] = " | ".join(source.get("important_products", [])[:8])
        output[f"source_{index}_product_descriptions"] = " | ".join(product_descriptions(source)[:6])
        output[f"source_{index}_confidence"] = source.get("confidence", "")
        output[f"source_{index}_extraction_method"] = source.get("extraction_method", "")
    return output


def source_products(record: dict[str, Any]) -> list[str]:
    """Return distinct product names from top sources."""
    values = []
    for source in record.get("top_revenue_sources", []):
        values.extend(source.get("important_products", []))
    return dedupe(values)[:20]


def source_product_descriptions(record: dict[str, Any]) -> list[str]:
    """Return distinct product descriptions from top sources."""
    values = []
    for source in record.get("top_revenue_sources", []):
        values.extend(product_descriptions(source))
    return dedupe(values)[:12]


def product_descriptions(source: dict[str, Any]) -> list[str]:
    """Return product descriptions for one source."""
    return [
        record.get("product_description", "")
        for record in source.get("important_product_records", [])
        if record.get("product_description")
    ]


def revenue_display(source: dict[str, Any]) -> str:
    """Return the best revenue display string."""
    if source.get("revenue_display"):
        return str(source["revenue_display"])
    if source.get("revenue") is None:
        return ""
    pieces = [str(source.get("revenue_currency") or "USD"), str(source.get("revenue"))]
    if source.get("revenue_unit"):
        pieces.append(str(source["revenue_unit"]))
    return " ".join(pieces)


def percent_display(source: dict[str, Any]) -> str:
    """Return revenue percent as text."""
    value = source.get("revenue_percent")
    return "" if value is None else str(value)


def format_nlp(candidates: list[dict[str, Any]]) -> str:
    """Format top NLP candidates for review."""
    values = []
    for candidate in candidates[:8]:
        peer = candidate.get("peer_ticker", "")
        score = candidate.get("hybrid_score", "")
        tier = candidate.get("peer_tier", "")
        risks = ",".join(candidate.get("risk_flags", [])[:3])
        values.append(f"{peer}({tier},{score},{risks})")
    return " | ".join(values)


def priority_for(
    profile: dict[str, Any],
    product: dict[str, Any],
    revenue_record: dict[str, Any],
    flags: list[str],
    manual_record: dict[str, str],
) -> str:
    """Assign review priority."""
    manual_scope = manual_record.get("manual_effective_scope_status", "")
    if manual_record:
        if manual_scope == "reclassify_out_of_current_subsector":
            return "manual_excluded_no_followup"
        if manual_scope == "current_subsector_adjacent_reference":
            return "manual_adjacent_reference_no_followup"
        if manual_record.get("third_pass_needs_followup") == "yes":
            return "manual_validated_numeric_followup"
        return "manual_validated_no_followup"
    lane = profile.get("product_lane", "")
    status = revenue_record.get("revenue_context_status", "")
    if lane == "software_general_review" or "missing_sec_filing" in flags or status == "heuristic_lane_fallback":
        return "high_verify_scope_or_revenue"
    if any(flag in flags for flag in ("missing_product_source_evidence", "generic_source_evidence", "cross_taxonomy")):
        return "high_verify_product_evidence"
    if "no_numeric_source_level_revenue" in flags or status == "source_backed_text_extraction":
        return "medium_verify_revenue_source"
    if product.get("source_backed_status") != "lane_keyword":
        return "medium_verify_product_lane"
    return "low_machine_classified_ok"


def bucket_for(
    profile: dict[str, Any],
    product: dict[str, Any],
    revenue_record: dict[str, Any],
    flags: list[str],
    manual_record: dict[str, str],
) -> str:
    """Assign review bucket."""
    manual_scope = manual_record.get("manual_effective_scope_status", "")
    if manual_record:
        if manual_scope == "reclassify_out_of_current_subsector":
            return "manual_excluded_from_core_software"
        if manual_scope == "current_subsector_adjacent_reference":
            return "manual_adjacent_or_future_subsector"
        if manual_record.get("third_pass_needs_followup") == "yes":
            return "manual_validated_current_software_numeric_followup"
        return "manual_validated_current_software"
    if profile.get("product_lane") == "software_general_review":
        return "scope_lane_unclear"
    if revenue_record.get("revenue_context_status") in {"heuristic_lane_fallback", "source_backed_text_extraction"}:
        return "revenue_source_needs_review"
    if any(flag in flags for flag in ("missing_product_source_evidence", "generic_source_evidence")):
        return "product_evidence_needs_review"
    if any(flag in flags for flag in ("cross_taxonomy", "anchor_generic_or_incomplete_product_evidence", "peer_generic_or_incomplete_product_evidence")):
        return "comparable_candidate_needs_review"
    return "machine_classified_confirmation"


def manual_question(profile: dict[str, Any], revenue_record: dict[str, Any], flags: list[str]) -> str:
    """Return a concise review question."""
    if profile.get("product_lane") == "software_general_review":
        return "Should this company remain in 10101015 Software, move to another subsector, or become adjacent/reference only?"
    if revenue_record.get("revenue_context_status") == "heuristic_lane_fallback":
        return "Can you verify the top 1-3 software revenue sources and attach better product names or source URLs?"
    if "no_numeric_source_level_revenue" in flags:
        return "Are these product/source names correct even though source-level revenue amount was not extracted?"
    return "Confirm product-lane fit and top product/revenue-source quality."


def next_action(profile: dict[str, Any], revenue_record: dict[str, Any], flags: list[str]) -> str:
    """Return suggested manual action."""
    if "missing_sec_filing" in flags:
        return "Add annual report/20-F/IR source URL or mark as non-SEC/source unavailable."
    if revenue_record.get("revenue_context_status") == "heuristic_lane_fallback":
        return "Fill reviewer_corrected_source_* fields and mark reviewer_revenue_source_status."
    return "Fill reviewer decision fields only where the machine row is wrong or needs promotion/demotion."


def sort_key(row: dict[str, str]) -> tuple[int, int, int, str]:
    """Sort high-risk rows first."""
    priority_rank = {
        "manual_validated_no_followup": 4,
        "manual_validated_numeric_followup": 4,
        "manual_adjacent_reference_no_followup": 5,
        "manual_excluded_no_followup": 6,
        "high_verify_scope_or_revenue": 0,
        "high_verify_product_evidence": 1,
        "medium_verify_revenue_source": 2,
        "medium_verify_product_lane": 3,
        "low_machine_classified_ok": 7,
    }
    bucket_rank = {
        "manual_validated_current_software": 4,
        "manual_validated_current_software_numeric_followup": 4,
        "manual_adjacent_or_future_subsector": 5,
        "manual_excluded_from_core_software": 6,
        "scope_lane_unclear": 0,
        "revenue_source_needs_review": 1,
        "product_evidence_needs_review": 2,
        "comparable_candidate_needs_review": 3,
        "machine_classified_confirmation": 7,
    }
    rank = int(row["rank"]) if str(row.get("rank", "")).isdigit() else 10**9
    return (
        priority_rank.get(row["review_priority"], 9),
        bucket_rank.get(row["review_bucket"], 9),
        rank,
        row["ticker"],
    )


def dedupe(values: list[Any]) -> list[str]:
    """Dedupe text values while preserving order."""
    seen = set()
    output = []
    for value in values:
        text = " ".join(str(value or "").split()).strip()
        if not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        output.append(text)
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


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    summary = build_scope_review_queue()
    print("Software company-level scope review queue written.")
    print("Rows:", summary["row_count"])
    print("High priority rows:", summary["high_priority_row_count"])
    print("Priority counts:", summary["priority_counts"])
    print("Output:", summary["output_csv"])


if __name__ == "__main__":
    main()
