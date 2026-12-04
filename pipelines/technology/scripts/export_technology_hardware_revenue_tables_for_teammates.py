"""Export simplified Technology Hardware revenue tables for teammate handoff.

The handoff intentionally keeps only two user-facing tables:
1. total revenue history with source/evidence
2. revenue breakdown rows with source/evidence and breakdown type

Forecasting feature tables, weights, and derived training artifacts are excluded.
"""

from __future__ import annotations

import csv
import json
import shutil
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR


SOURCE_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "quarterly_revenue_prediction_dataset"
)
HANDOFF_DIR = (
    BASE_DIR
    / "technology"
    / "forecasting"
    / "technology_hardware_revenue_tables_for_teammates_20260521"
)

TOTAL_SOURCE_CSV = SOURCE_DIR / "technology_hardware_total_revenue_source_ranked.csv"
BREAKDOWN_SOURCE_CSV = SOURCE_DIR / "technology_hardware_revenue_breakdown_standardized.csv"
TOTAL_OUTPUT_CSV = HANDOFF_DIR / "tables" / "technology_hardware_total_revenue_with_sources.csv"
BREAKDOWN_OUTPUT_CSV = HANDOFF_DIR / "tables" / "technology_hardware_revenue_breakdown_with_sources.csv"
SUMMARY_OUTPUT_JSON = HANDOFF_DIR / "tables" / "handoff_summary.json"
README_PATH = HANDOFF_DIR / "README.md"
ZIP_PATH = HANDOFF_DIR / "technology_hardware_revenue_tables_for_teammates_20260521.zip"

TOTAL_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "cik",
    "source_subsector_code",
    "source_subsector_label",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "revenue_total",
    "currency",
    "data_source_rank",
    "data_source_type",
    "revenue_total_status",
    "filing_form",
    "filed_date",
    "accession",
    "source_url",
    "quality_note",
]

BREAKDOWN_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "cik",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "period_scope",
    "breakdown_type",
    "revenue_source_name",
    "revenue_amount",
    "revenue_percent_of_total",
    "currency",
    "data_source_rank",
    "filing_form",
    "filed_date",
    "accession",
    "source_url",
    "source_table_title",
    "xbrl_tag",
    "xbrl_axis",
    "xbrl_member",
    "sum_to_total_check",
    "sum_to_total_status",
    "matched_total_revenue",
    "evidence_note",
]


def export_revenue_tables_for_teammates() -> dict[str, Any]:
    """Export the two simplified teammate-facing tables and package."""
    if HANDOFF_DIR.exists():
        shutil.rmtree(HANDOFF_DIR)
    (HANDOFF_DIR / "tables").mkdir(parents=True, exist_ok=True)
    (HANDOFF_DIR / "code").mkdir(parents=True, exist_ok=True)

    total_rows = simplify_total_rows(load_csv(TOTAL_SOURCE_CSV))
    breakdown_rows = simplify_breakdown_rows(load_csv(BREAKDOWN_SOURCE_CSV))

    write_csv(TOTAL_OUTPUT_CSV, total_rows, TOTAL_FIELDS)
    write_csv(BREAKDOWN_OUTPUT_CSV, breakdown_rows, BREAKDOWN_FIELDS)

    summary = build_summary(total_rows, breakdown_rows)
    write_json(SUMMARY_OUTPUT_JSON, summary)
    write_readme(summary)
    copy_code()
    write_zip()
    return summary | {
        "handoff_dir": str(HANDOFF_DIR),
        "zip_path": str(ZIP_PATH),
        "total_table": str(TOTAL_OUTPUT_CSV),
        "breakdown_table": str(BREAKDOWN_OUTPUT_CSV),
    }


def simplify_total_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Select and rename total revenue fields for handoff."""
    output = []
    for row in rows:
        output.append(
            {
                "universe_row_id": row.get("universe_row_id", ""),
                "source_row_number": row.get("source_row_number", ""),
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "cik": row.get("sec_cik", ""),
                "source_subsector_code": row.get("source_subsector_code", ""),
                "source_subsector_label": row.get("source_subsector_label", ""),
                "period_end": row.get("period_end", ""),
                "fiscal_year": row.get("fiscal_year", ""),
                "fiscal_period": row.get("fiscal_period", ""),
                "revenue_total": row.get("revenue_total", ""),
                "currency": row.get("revenue_total_unit", ""),
                "data_source_rank": row.get("strict_source_rank", ""),
                "data_source_type": row.get("strict_source_type", ""),
                "revenue_total_status": row.get("revenue_total_status", ""),
                "filing_form": row.get("filing_form", ""),
                "filed_date": row.get("filed_date", ""),
                "accession": row.get("accession", ""),
                "source_url": row.get("source_url", ""),
                "quality_note": row.get("quality_note", ""),
            }
        )
    return sorted(
        output,
        key=lambda item: (
            item["source_subsector_code"],
            item["source_row_number"],
            item["ticker"],
            item["period_end"],
            item["data_source_rank"],
        ),
    )


def simplify_breakdown_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Select and rename revenue breakdown fields for handoff."""
    output = []
    for row in rows:
        output.append(
            {
                "universe_row_id": row.get("universe_row_id", ""),
                "source_row_number": row.get("source_row_number", ""),
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "cik": row.get("cik", ""),
                "period_end": row.get("period_end", ""),
                "fiscal_year": row.get("fiscal_year", ""),
                "fiscal_period": row.get("fiscal_period", ""),
                "period_scope": row.get("period_scope", ""),
                "breakdown_type": row.get("breakdown_type", ""),
                "revenue_source_name": row.get("revenue_source_name_clean", ""),
                "revenue_amount": row.get("revenue_amount", ""),
                "revenue_percent_of_total": row.get("revenue_percent", ""),
                "currency": row.get("currency", ""),
                "data_source_rank": row.get("source_rank", ""),
                "filing_form": row.get("filing_form", ""),
                "filed_date": row.get("filed_date", ""),
                "accession": row.get("accession", ""),
                "source_url": row.get("source_url", ""),
                "source_table_title": row.get("source_table_title", ""),
                "xbrl_tag": row.get("xbrl_tag", ""),
                "xbrl_axis": row.get("xbrl_axis", ""),
                "xbrl_member": row.get("xbrl_member", ""),
                "sum_to_total_check": row.get("sum_to_total_check", ""),
                "sum_to_total_status": row.get("sum_to_total_status", ""),
                "matched_total_revenue": row.get("matched_total_revenue", ""),
                "evidence_note": row.get("evidence_note", ""),
            }
        )
    return sorted(
        output,
        key=lambda item: (
            item["universe_row_id"],
            item["ticker"],
            item["period_end"],
            item["period_scope"],
            item["breakdown_type"],
            item["revenue_source_name"],
        ),
    )


def build_summary(total_rows: list[dict[str, str]], breakdown_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Build a compact handoff summary."""
    source_rank_counts = Counter(row["data_source_rank"] for row in total_rows)
    breakdown_type_counts = Counter(row["breakdown_type"] for row in breakdown_rows)
    breakdown_source_counts = Counter(row["data_source_rank"] for row in breakdown_rows)
    sum_status_counts = Counter(row["sum_to_total_status"] for row in breakdown_rows)
    return {
        "generated_at": date.today().isoformat(),
        "purpose": "teammate handoff: source + revenue + revenue breakdown only",
        "total_revenue_table_rows": len(total_rows),
        "total_revenue_universe_rows": len({row["universe_row_id"] for row in total_rows if row["universe_row_id"]}),
        "total_revenue_unique_tickers": len({row["ticker"] for row in total_rows}),
        "total_revenue_source_rank_counts": dict(source_rank_counts),
        "revenue_breakdown_table_rows": len(breakdown_rows),
        "revenue_breakdown_universe_rows": len(
            {row["universe_row_id"] for row in breakdown_rows if row["universe_row_id"]}
        ),
        "revenue_breakdown_unique_tickers": len({row["ticker"] for row in breakdown_rows}),
        "revenue_breakdown_type_counts": dict(breakdown_type_counts),
        "revenue_breakdown_data_source_counts": dict(breakdown_source_counts),
        "sum_to_total_status_counts": dict(sum_status_counts),
        "files": {
            "total_revenue_table": str(TOTAL_OUTPUT_CSV.relative_to(HANDOFF_DIR)),
            "revenue_breakdown_table": str(BREAKDOWN_OUTPUT_CSV.relative_to(HANDOFF_DIR)),
            "code": "code/export_technology_hardware_revenue_tables_for_teammates.py",
        },
    }


def write_readme(summary: dict[str, Any]) -> None:
    """Write a simple handoff README."""
    README_PATH.write_text(
        "\n".join(
            [
                "# Technology Hardware Revenue Tables Handoff",
                "",
                "This folder contains only the teammate-facing revenue tables and the code used to export them.",
                "",
                "## Tables",
                "",
                "- `tables/technology_hardware_total_revenue_with_sources.csv`: total revenue by company/period with data source and source URL.",
                "- `tables/technology_hardware_revenue_breakdown_with_sources.csv`: revenue breakdown by company/period/source with breakdown type and evidence.",
                "",
                "## Code",
                "",
                "- `code/export_technology_hardware_revenue_tables_for_teammates.py`: export script for this simplified handoff.",
                "",
                "## Key Counts",
                "",
                f"- Total revenue rows: {summary['total_revenue_table_rows']}",
                f"- Total revenue universe rows: {summary['total_revenue_universe_rows']}",
                f"- Total revenue tickers: {summary['total_revenue_unique_tickers']}",
                f"- Revenue breakdown rows: {summary['revenue_breakdown_table_rows']}",
                f"- Revenue breakdown universe rows: {summary['revenue_breakdown_universe_rows']}",
                f"- Revenue breakdown tickers: {summary['revenue_breakdown_unique_tickers']}",
                "",
                "## Important Notes",
                "",
                "- `data_source_rank` tells teammates how trustworthy the row source is.",
                "- `D_third_party_fallback` means the value is retained for coverage and should be treated as fallback.",
                "- `breakdown_type` separates product, segment, geography, end-market, and customer revenue so they are not mixed.",
                "- `sum_to_total_status` indicates whether a breakdown group reconciles to total revenue.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def copy_code() -> None:
    """Copy the relevant code into the handoff folder."""
    code_dir = HANDOFF_DIR / "code"
    shutil.copy2(Path(__file__), code_dir / Path(__file__).name)


def write_zip() -> None:
    """Zip the handoff folder contents."""
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(HANDOFF_DIR.rglob("*")):
            if path == ZIP_PATH or path.name == ".DS_Store":
                continue
            archive.write(path, path.relative_to(HANDOFF_DIR))


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def main() -> None:
    """CLI entrypoint."""
    summary = export_revenue_tables_for_teammates()
    print("Technology Hardware teammate revenue tables exported.")
    for key, value in summary.items():
        if key in {"files"}:
            continue
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
