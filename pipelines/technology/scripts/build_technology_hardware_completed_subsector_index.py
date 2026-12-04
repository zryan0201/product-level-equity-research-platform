"""Build a sector-level index for completed Technology Hardware subsector pipelines."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
OUTPUTS_DIR = SECTOR_DIR / "outputs"

COMPLETED_SUBSECTORS = [
    {
        "subsector_code": "10102010",
        "subsector_label": "Semiconductors",
        "subsector_dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
        "app_payload_name": "semiconductors_app_payload.json",
    },
    {
        "subsector_code": "10102015",
        "subsector_label": "Electronic Components",
        "subsector_dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
        "app_payload_name": "electronic_components_app_payload.json",
    },
    {
        "subsector_code": "10102020",
        "subsector_label": "Production Technology Equipment",
        "subsector_dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
        "app_payload_name": "production_technology_equipment_app_payload.json",
    },
    {
        "subsector_code": "10102030",
        "subsector_label": "Computer Hardware",
        "subsector_dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
        "app_payload_name": "computer_hardware_app_payload.json",
    },
    {
        "subsector_code": "10102035",
        "subsector_label": "Electronic Office Equipment",
        "subsector_dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
        "app_payload_name": "electronic_office_equipment_app_payload.json",
    },
]

INDEX_JSON_PATH = OUTPUTS_DIR / "completed_subsector_pipeline_index.json"
INDEX_CSV_PATH = OUTPUTS_DIR / "completed_subsector_pipeline_index.csv"
REVENUE_PRODUCT_JSON_PATH = OUTPUTS_DIR / "completed_subsectors_revenue_product_map.json"
REVENUE_PRODUCT_CSV_PATH = OUTPUTS_DIR / "completed_subsectors_revenue_product_map.csv"
QUALITY_JSON_PATH = OUTPUTS_DIR / "completed_subsectors_quality_assessment.json"
QUALITY_CSV_PATH = OUTPUTS_DIR / "completed_subsectors_quality_assessment.csv"

INDEX_CSV_FIELDS = [
    "subsector_code",
    "subsector_label",
    "company_count",
    "source_count",
    "quality_score_average",
    "required_review_count",
    "enhancement_review_count",
    "nlp_candidate_count",
    "nlp_new_candidate_count",
    "nlp_review_queue_count",
    "app_payload_path",
    "revenue_product_map_path",
    "revenue_product_map_csv_path",
    "quality_assessment_path",
    "quality_assessment_csv_path",
    "nlp_discovery_path",
    "nlp_candidates_path",
]

REVENUE_PRODUCT_CSV_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "comparison_scope",
    "product_lane_label",
    "revenue_context_status",
    "manual_override_status",
    "source_rank",
    "source_name",
    "revenue_display",
    "revenue_amount",
    "revenue_currency",
    "revenue_unit",
    "revenue_percent",
    "revenue_known",
    "extraction_method",
    "confidence",
    "important_products",
    "product_descriptions",
    "evidence_paths",
    "evidence_snippets",
    "quality_score",
    "subsector_fit_status",
    "revenue_granularity",
    "product_detail_level",
    "business_change_risk",
    "llm_reasoning_priority",
    "recommended_next_action",
]

QUALITY_CSV_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "comparison_scope",
    "product_lane_label",
    "revenue_context_status",
    "manual_override_status",
    "subsector_fit_status",
    "revenue_granularity",
    "product_detail_level",
    "business_change_risk",
    "llm_reasoning_priority",
    "quality_review_priority",
    "quality_score",
    "qa_flags",
    "recommended_next_action",
]


def build_completed_subsector_index() -> dict[str, Any]:
    """Build sector-level completed-subsector artifacts."""
    subsector_summaries = []
    revenue_source_rows = []
    quality_rows = []
    quality_records = []

    for config in COMPLETED_SUBSECTORS:
        paths = subsector_paths(config)
        revenue_map = load_json(paths["revenue_product_map"])
        quality = load_json(paths["quality_assessment"]) if paths["quality_assessment"].exists() else {}
        nlp = load_json(paths["nlp_discovery"]) if paths["nlp_discovery"].exists() else {}
        app_payload = load_json(paths["app_payload"]) if paths["app_payload"].exists() else {}
        quality_by_ticker = {
            item.get("ticker"): item
            for item in quality.get("assessments", [])
            if item.get("ticker")
        }

        summary = build_subsector_summary(config, paths, revenue_map, quality, nlp, app_payload)
        subsector_summaries.append(summary)

        for record in revenue_map.get("company_records", []):
            assessment = quality_by_ticker.get(record.get("ticker"), {})
            revenue_source_rows.extend(flatten_revenue_sources(config, record, assessment))

        for assessment in quality.get("assessments", []):
            quality_record = {
                "subsector_code": config["subsector_code"],
                "subsector_label": config["subsector_label"],
                **assessment,
            }
            quality_records.append(quality_record)
            quality_rows.append(flatten_quality_assessment(config, assessment))

    index_payload = {
        "index_id": "technology_hardware_completed_subsector_index_v1",
        "status": "generated",
        "sector_code": "101020",
        "sector_label": "Technology Hardware and Equipment",
        "completed_subsector_count": len(subsector_summaries),
        "completed_company_count": sum(item["company_count"] for item in subsector_summaries),
        "completed_revenue_source_count": sum(item["source_count"] for item in subsector_summaries),
        "subsectors": subsector_summaries,
        "outputs": {
            "index_csv": rel(INDEX_CSV_PATH),
            "combined_revenue_product_map": rel(REVENUE_PRODUCT_JSON_PATH),
            "combined_revenue_product_map_csv": rel(REVENUE_PRODUCT_CSV_PATH),
            "combined_quality_assessment": rel(QUALITY_JSON_PATH),
            "combined_quality_assessment_csv": rel(QUALITY_CSV_PATH),
        },
    }

    revenue_product_payload = {
        "map_id": "technology_hardware_completed_subsectors_revenue_product_map_v1",
        "status": "generated",
        "sector_code": "101020",
        "sector_label": "Technology Hardware and Equipment",
        "completed_subsector_count": len(subsector_summaries),
        "company_count": index_payload["completed_company_count"],
        "source_count": len(revenue_source_rows),
        "rows": revenue_source_rows,
    }

    quality_payload = {
        "assessment_id": "technology_hardware_completed_subsectors_quality_v1",
        "status": "generated",
        "sector_code": "101020",
        "sector_label": "Technology Hardware and Equipment",
        "completed_subsector_count": len(subsector_summaries),
        "company_count": len(quality_records),
        "quality_score_average": round(
            sum(item.get("quality_score", 0) for item in quality_records) / len(quality_records),
            1,
        )
        if quality_records
        else 0,
        "subsector_fit_counts": count_values(quality_records, "subsector_fit_status"),
        "revenue_granularity_counts": count_values(quality_records, "revenue_granularity"),
        "product_detail_level_counts": count_values(quality_records, "product_detail_level"),
        "business_change_risk_counts": count_values(quality_records, "business_change_risk"),
        "llm_reasoning_priority_counts": count_values(quality_records, "llm_reasoning_priority"),
        "quality_review_priority_counts": count_values(quality_records, "quality_review_priority"),
        "assessments": quality_records,
    }

    write_json(INDEX_JSON_PATH, index_payload)
    write_csv(INDEX_CSV_PATH, [summary_csv_row(item) for item in subsector_summaries], INDEX_CSV_FIELDS)
    write_json(REVENUE_PRODUCT_JSON_PATH, revenue_product_payload)
    write_csv(REVENUE_PRODUCT_CSV_PATH, revenue_source_rows, REVENUE_PRODUCT_CSV_FIELDS)
    write_json(QUALITY_JSON_PATH, quality_payload)
    write_csv(QUALITY_CSV_PATH, quality_rows, QUALITY_CSV_FIELDS)
    return index_payload


def subsector_paths(config: dict[str, Any]) -> dict[str, Path]:
    """Return expected output paths for a completed subsector."""
    outputs_dir = config["subsector_dir"] / "outputs"
    return {
        "app_payload": outputs_dir / config["app_payload_name"],
        "revenue_product_map": outputs_dir / "revenue_product_map.json",
        "revenue_product_map_csv": outputs_dir / "revenue_product_map.csv",
        "quality_assessment": outputs_dir / "revenue_product_quality_assessment.json",
        "quality_assessment_csv": outputs_dir / "revenue_product_quality_assessment.csv",
        "llm_reasoning_packets": outputs_dir / "llm_revenue_reasoning_packets.json",
        "nlp_discovery": outputs_dir / "nlp_comparable_discovery.json",
        "nlp_candidates": outputs_dir / "nlp_comparable_candidates.json",
        "nlp_evidence_index": outputs_dir / "nlp_product_evidence_index.json",
        "nlp_review_queue": config["subsector_dir"] / "review" / "nlp_comparable_review_queue.json",
        "nlp_review_decisions_csv": config["subsector_dir"] / "review" / "nlp_comparable_review_decisions.csv",
    }


def build_subsector_summary(
    config: dict[str, Any],
    paths: dict[str, Path],
    revenue_map: dict[str, Any],
    quality: dict[str, Any],
    nlp: dict[str, Any],
    app_payload: dict[str, Any],
) -> dict[str, Any]:
    """Build one subsector-level summary row."""
    nlp_summary = nlp.get("summary", {})
    return {
        "subsector_code": config["subsector_code"],
        "subsector_label": config["subsector_label"],
        "company_count": int(revenue_map.get("company_count", 0)),
        "source_count": int(revenue_map.get("source_count", 0)),
        "status_counts": revenue_map.get("status_counts", {}),
        "manual_override_decision_counts": revenue_map.get("manual_override_decision_counts", {}),
        "companies_with_numeric_revenue_sources": revenue_map.get("companies_with_numeric_revenue_sources", 0),
        "companies_with_percentage_revenue_sources": revenue_map.get("companies_with_percentage_revenue_sources", 0),
        "companies_with_heuristic_fallback": revenue_map.get("companies_with_heuristic_fallback", 0),
        "quality_score_average": quality.get("quality_score_average", ""),
        "required_review_count": quality.get("required_review_count", ""),
        "enhancement_review_count": quality.get("enhancement_review_count", ""),
        "nlp_summary": nlp_summary,
        "app_payload_summary": app_payload.get("company_counts", {}),
        "outputs": {
            "app_payload": rel(paths["app_payload"]),
            "revenue_product_map": rel(paths["revenue_product_map"]),
            "revenue_product_map_csv": rel(paths["revenue_product_map_csv"]),
            "quality_assessment": rel(paths["quality_assessment"]),
            "quality_assessment_csv": rel(paths["quality_assessment_csv"]),
            "llm_reasoning_packets": rel(paths["llm_reasoning_packets"]),
            "nlp_discovery": rel(paths["nlp_discovery"]) if paths["nlp_discovery"].exists() else "",
            "nlp_candidates": rel(paths["nlp_candidates"]) if paths["nlp_candidates"].exists() else "",
            "nlp_evidence_index": rel(paths["nlp_evidence_index"]) if paths["nlp_evidence_index"].exists() else "",
            "nlp_review_queue": rel(paths["nlp_review_queue"]) if paths["nlp_review_queue"].exists() else "",
            "nlp_review_decisions_csv": (
                rel(paths["nlp_review_decisions_csv"])
                if paths["nlp_review_decisions_csv"].exists()
                else ""
            ),
        },
    }


def flatten_revenue_sources(
    config: dict[str, Any],
    record: dict[str, Any],
    assessment: dict[str, Any],
) -> list[dict[str, str]]:
    """Flatten top revenue sources to one row per source."""
    rows = []
    for source in record.get("top_revenue_sources", []):
        product_records = source.get("important_product_records", [])
        evidence = source.get("evidence", [])
        rows.append(
            {
                "subsector_code": config["subsector_code"],
                "subsector_label": config["subsector_label"],
                "ticker": record.get("ticker", ""),
                "company_name": record.get("company_name", ""),
                "comparison_scope": record.get("comparison_scope", ""),
                "product_lane_label": record.get("product_lane_label", ""),
                "revenue_context_status": record.get("revenue_context_status", ""),
                "manual_override_status": record.get("manual_override_status", ""),
                "source_rank": str(source.get("rank", "")),
                "source_name": source.get("source_name", ""),
                "revenue_display": source.get("revenue_display", ""),
                "revenue_amount": str(source.get("revenue", "") or ""),
                "revenue_currency": source.get("revenue_currency", ""),
                "revenue_unit": source.get("revenue_unit", ""),
                "revenue_percent": str(source.get("revenue_percent_display", "") or source.get("revenue_percent", "") or ""),
                "revenue_known": str(bool(source.get("revenue_known", False))).lower(),
                "extraction_method": source.get("extraction_method", ""),
                "confidence": source.get("confidence", ""),
                "important_products": " | ".join(source.get("important_products", [])),
                "product_descriptions": " | ".join(
                    product.get("product_description", "")
                    for product in product_records
                    if product.get("product_description")
                ),
                "evidence_paths": " | ".join(
                    item.get("local_text_path", "")
                    for item in evidence
                    if item.get("local_text_path")
                ),
                "evidence_snippets": " | ".join(
                    item.get("snippet", "")
                    for item in evidence
                    if item.get("snippet")
                ),
                "quality_score": str(assessment.get("quality_score", "")),
                "subsector_fit_status": assessment.get("subsector_fit_status", ""),
                "revenue_granularity": assessment.get("revenue_granularity", ""),
                "product_detail_level": assessment.get("product_detail_level", ""),
                "business_change_risk": assessment.get("business_change_risk", ""),
                "llm_reasoning_priority": assessment.get("llm_reasoning_priority", ""),
                "recommended_next_action": assessment.get("recommended_next_action", ""),
            }
        )
    return rows


def flatten_quality_assessment(config: dict[str, Any], assessment: dict[str, Any]) -> dict[str, str]:
    """Flatten one quality assessment row."""
    return {
        "subsector_code": config["subsector_code"],
        "subsector_label": config["subsector_label"],
        "ticker": assessment.get("ticker", ""),
        "company_name": assessment.get("company_name", ""),
        "comparison_scope": assessment.get("comparison_scope", ""),
        "product_lane_label": assessment.get("product_lane_label", ""),
        "revenue_context_status": assessment.get("revenue_context_status", ""),
        "manual_override_status": assessment.get("manual_override_status", ""),
        "subsector_fit_status": assessment.get("subsector_fit_status", ""),
        "revenue_granularity": assessment.get("revenue_granularity", ""),
        "product_detail_level": assessment.get("product_detail_level", ""),
        "business_change_risk": assessment.get("business_change_risk", ""),
        "llm_reasoning_priority": assessment.get("llm_reasoning_priority", ""),
        "quality_review_priority": assessment.get("quality_review_priority", ""),
        "quality_score": str(assessment.get("quality_score", "")),
        "qa_flags": " | ".join(assessment.get("qa_flags", [])),
        "recommended_next_action": assessment.get("recommended_next_action", ""),
    }


def summary_csv_row(summary: dict[str, Any]) -> dict[str, str]:
    """Flatten one subsector summary row."""
    outputs = summary.get("outputs", {})
    return {
        "subsector_code": summary["subsector_code"],
        "subsector_label": summary["subsector_label"],
        "company_count": str(summary["company_count"]),
        "source_count": str(summary["source_count"]),
        "quality_score_average": str(summary["quality_score_average"]),
        "required_review_count": str(summary["required_review_count"]),
        "enhancement_review_count": str(summary["enhancement_review_count"]),
        "nlp_candidate_count": str(summary.get("nlp_summary", {}).get("candidate_count", "")),
        "nlp_new_candidate_count": str(summary.get("nlp_summary", {}).get("new_candidate_count", "")),
        "nlp_review_queue_count": str(summary.get("nlp_summary", {}).get("review_queue_count", "")),
        "app_payload_path": outputs.get("app_payload", ""),
        "revenue_product_map_path": outputs.get("revenue_product_map", ""),
        "revenue_product_map_csv_path": outputs.get("revenue_product_map_csv", ""),
        "quality_assessment_path": outputs.get("quality_assessment", ""),
        "quality_assessment_csv_path": outputs.get("quality_assessment_csv", ""),
        "nlp_discovery_path": outputs.get("nlp_discovery", ""),
        "nlp_candidates_path": outputs.get("nlp_candidates", ""),
    }


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def rel(path: Path) -> str:
    """Return a project-relative path for payloads."""
    try:
        return str(path.relative_to(BASE_DIR))
    except ValueError:
        return str(path)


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
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    parse_args()
    payload = build_completed_subsector_index()
    print("Technology Hardware completed-subsector index written.")
    print("Completed subsectors:", payload["completed_subsector_count"])
    print("Completed companies:", payload["completed_company_count"])
    print("Completed revenue sources:", payload["completed_revenue_source_count"])
    print("Output:", rel(INDEX_JSON_PATH))


if __name__ == "__main__":
    main()
