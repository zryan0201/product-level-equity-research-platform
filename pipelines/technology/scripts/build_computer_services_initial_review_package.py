"""Build initial manual review package for Computer Services."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_computer_services_subsector_pipeline import COMPUTER_SERVICES_DIR, REVIEW_DIR

OUTPUT_CSV = REVIEW_DIR / "computer_services_initial_manual_review_queue.csv"
SUMMARY_JSON = REVIEW_DIR / "computer_services_initial_manual_review_summary.json"
SOURCE_BACKED_PATH = COMPUTER_SERVICES_DIR / "outputs" / "source_backed_full_pipeline.json"
REVENUE_MAP_PATH = COMPUTER_SERVICES_DIR / "outputs" / "revenue_product_map.json"
NLP_DISCOVERY_PATH = COMPUTER_SERVICES_DIR / "outputs" / "nlp_comparable_discovery.json"

FIELDS = [
    "review_key",
    "review_priority",
    "review_source",
    "review_type",
    "ticker",
    "company_name",
    "product_lane",
    "product_lane_label",
    "revenue_context_status",
    "top_revenue_sources",
    "anchor_ticker",
    "peer_ticker",
    "risk_flags",
    "review_reason",
    "suggested_action",
]


def build_review_package() -> dict[str, Any]:
    """Build combined review queue from source, revenue, and NLP outputs."""
    source_payload = load_json(SOURCE_BACKED_PATH)
    revenue_payload = load_json(REVENUE_MAP_PATH)
    nlp_payload = load_json(NLP_DISCOVERY_PATH)

    rows: list[dict[str, str]] = []
    rows.extend(source_backed_rows(source_payload))
    rows.extend(revenue_gap_rows(revenue_payload))
    rows.extend(nlp_review_rows(nlp_payload))
    rows = dedupe_rows(rows)

    write_csv(OUTPUT_CSV, rows)
    summary = {
        "package_id": "computer_services_initial_manual_review_package_v1",
        "status": "generated",
        "review_row_count": len(rows),
        "priority_counts": dict(Counter(row["review_priority"] for row in rows)),
        "source_counts": dict(Counter(row["review_source"] for row in rows)),
        "type_counts": dict(Counter(row["review_type"] for row in rows)),
        "ticker_count": len({row["ticker"] for row in rows if row["ticker"]}),
        "output_csv": str(OUTPUT_CSV),
    }
    write_json(SUMMARY_JSON, summary)
    return summary


def source_backed_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Normalize source-backed review queue rows."""
    rows = []
    for item in payload.get("review_queue", []):
        rows.append(
            {
                "review_key": item.get("review_id", ""),
                "review_priority": item.get("priority", "medium"),
                "review_source": "source_backed_full",
                "review_type": item.get("review_type", ""),
                "ticker": item.get("ticker", ""),
                "company_name": item.get("company_name", ""),
                "product_lane": item.get("product_lane", ""),
                "product_lane_label": item.get("product_lane_label", ""),
                "revenue_context_status": "",
                "top_revenue_sources": "",
                "anchor_ticker": "",
                "peer_ticker": "",
                "risk_flags": "",
                "review_reason": item.get("reason", ""),
                "suggested_action": suggested_action_for_source_item(item),
            }
        )
    return rows


def revenue_gap_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Add revenue extraction rows that need early manual attention."""
    rows = []
    for record in payload.get("company_records", []):
        status = record.get("revenue_context_status", "")
        if status not in {"heuristic_lane_fallback", "source_backed_text_extraction"}:
            continue
        sources = record.get("top_revenue_sources", [])
        rows.append(
            {
                "review_key": f"review_revenue_context_{record.get('ticker', '')}",
                "review_priority": "high" if status == "heuristic_lane_fallback" else "medium",
                "review_source": "revenue_product_map",
                "review_type": "revenue_source_context_gap",
                "ticker": record.get("ticker", ""),
                "company_name": record.get("company_name", ""),
                "product_lane": record.get("product_lane", ""),
                "product_lane_label": record.get("product_lane_label", ""),
                "revenue_context_status": status,
                "top_revenue_sources": format_sources(sources),
                "anchor_ticker": "",
                "peer_ticker": "",
                "risk_flags": status,
                "review_reason": record.get("review_reason", ""),
                "suggested_action": "Verify the top 1-3 revenue sources and attach product/service names from the filing or company IR source.",
            }
        )
    return rows


def nlp_review_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Normalize NLP comparable review rows."""
    rows = []
    for item in payload.get("review_queue", []):
        rows.append(
            {
                "review_key": item.get("review_id", ""),
                "review_priority": item.get("priority", "medium"),
                "review_source": "nlp_comparable_retrieval",
                "review_type": item.get("review_type", ""),
                "ticker": item.get("anchor_ticker", ""),
                "company_name": "",
                "product_lane": "",
                "product_lane_label": "",
                "revenue_context_status": "",
                "top_revenue_sources": "",
                "anchor_ticker": item.get("anchor_ticker", ""),
                "peer_ticker": item.get("peer_ticker", ""),
                "risk_flags": " | ".join(item.get("risk_flags", [])),
                "review_reason": item.get("reason", ""),
                "suggested_action": "Keep as core/partial/adjacent/reference or reject based on product/service-level similarity, not only ICB sector.",
            }
        )
    return rows


def suggested_action_for_source_item(item: dict[str, Any]) -> str:
    """Return a concise review action."""
    review_type = item.get("review_type", "")
    if review_type == "missing_sec_filing":
        return "Find annual report/20-F/IR source or mark as non-SEC filer fallback."
    if "fit" in review_type:
        return "Confirm whether the company belongs in 10101010 Computer Services or should be reclassified."
    return "Confirm source-backed product/service lane and evidence quality."


def format_sources(sources: list[dict[str, Any]]) -> str:
    """Format top revenue sources for manual review."""
    output = []
    for source in sources[:3]:
        name = source.get("source_name", "")
        revenue = source.get("revenue_display", "")
        output.append(f"{name} ({revenue})" if revenue else name)
    return " ; ".join(item for item in output if item)


def dedupe_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe review rows while preserving first occurrence."""
    seen = set()
    output = []
    for row in rows:
        key = row.get("review_key") or "|".join(
            [row.get("review_source", ""), row.get("review_type", ""), row.get("ticker", ""), row.get("peer_ticker", "")]
        )
        if key in seen:
            continue
        seen.add(key)
        output.append({field: str(row.get(field, "") or "") for field in FIELDS})
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(output, key=lambda row: (priority_rank.get(row["review_priority"], 9), row["review_source"], row["ticker"], row["peer_ticker"]))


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
    summary = build_review_package()
    print("Computer Services initial review package written.")
    print("Review rows:", summary["review_row_count"])
    print("Priority counts:", summary["priority_counts"])
    print("Output:", summary["output_csv"])


if __name__ == "__main__":
    main()
