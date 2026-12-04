from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from .allocation_model import OUTPUT_FIELDS, generate_product_revenue_estimates
from .confidence_scoring import score_row
from .product_catalog_builder import CATALOG_FIELDS, build_product_catalog
from .revenue_anchor_builder import ANCHOR_FIELDS, build_revenue_anchors
from .utils import read_csv, safe_float, write_csv, write_json
from .validators import VALIDATION_FIELDS, build_manual_review_queue, validate_estimates


REVIEW_QUEUE_FIELDS = [
    "universe_row_id",
    "ticker",
    "company_name",
    "subsector_code",
    "subsector",
    "fiscal_year",
    "reported_segment",
    "product_category",
    "product_family",
    "product_name",
    "estimated_product_revenue_mid",
    "method",
    "confidence_score",
    "confidence_label",
    "validation_status",
    "validation_notes",
    "review_question",
    "suggested_next_action",
]


def run_pipeline(args: argparse.Namespace) -> dict[str, object]:
    output_dir = Path(args.output_dir)
    interim_dir = output_dir.parent / "interim" if output_dir.name == "output" else output_dir / "interim"
    output_dir.mkdir(parents=True, exist_ok=True)
    interim_dir.mkdir(parents=True, exist_ok=True)

    company_rows = read_csv(args.company_master)
    product_evidence_rows = read_csv(args.product_evidence)
    manual_source_rows = read_csv(args.manual_sources)

    selected = set(args.tickers.split(",")) if args.tickers else None
    if selected:
        company_rows = [row for row in company_rows if row.get("ticker") in selected]
        product_evidence_rows = [row for row in product_evidence_rows if row.get("ticker") in selected]
        manual_source_rows = [row for row in manual_source_rows if row.get("ticker") in selected]

    product_catalog = build_product_catalog(product_evidence_rows)
    revenue_anchors = build_revenue_anchors(company_rows, manual_source_rows, str(args.fiscal_year))
    estimates = generate_product_revenue_estimates(company_rows, product_catalog, revenue_anchors, str(args.fiscal_year))
    estimates, validation_report = validate_estimates(estimates)

    for row in estimates:
        score, label = score_row(row)
        row["confidence_score"] = f"{score:.4f}"
        row["confidence_label"] = label
        if label in {"low", "needs_more_research"} and row.get("manual_review_status") == "no_review_needed":
            row["manual_review_status"] = "review_recommended"

    manual_review_queue = build_manual_review_queue(estimates)

    write_csv(interim_dir / "product_catalog.csv", product_catalog, CATALOG_FIELDS)
    write_csv(interim_dir / "revenue_anchors.csv", revenue_anchors, ANCHOR_FIELDS)
    write_csv(output_dir / "product_revenue_estimates.csv", estimates, OUTPUT_FIELDS)
    write_csv(output_dir / "manual_review_queue.csv", manual_review_queue, REVIEW_QUEUE_FIELDS)
    write_csv(output_dir / "validation_report.csv", validation_report, VALIDATION_FIELDS)
    write_optional_parquet(output_dir / "product_revenue_estimates.parquet", estimates)

    numeric_estimates = [row for row in estimates if safe_float(row.get("estimated_product_revenue_mid")) is not None]
    confidence_scores = [safe_float(row.get("confidence_score")) or 0.0 for row in estimates]
    summary = {
        "run_date": date.today().isoformat(),
        "fiscal_year": args.fiscal_year,
        "num_universe_rows": len({row.get("universe_row_id") for row in company_rows if row.get("universe_row_id")}),
        "num_companies": len({row.get("ticker") for row in company_rows}),
        "num_product_rows": len(estimates),
        "num_direct_reported": sum(1 for row in estimates if row.get("method") == "direct_reported"),
        "num_estimated": len(numeric_estimates) - sum(1 for row in estimates if row.get("method") == "direct_reported"),
        "num_needs_more_research": sum(1 for row in estimates if row.get("confidence_label") == "needs_more_research"),
        "num_validation_failures": sum(1 for row in validation_report if row.get("validation_status") == "fail"),
        "num_manual_review_rows": len(manual_review_queue),
        "average_confidence_score": round(sum(confidence_scores) / len(confidence_scores), 4) if confidence_scores else 0.0,
    }
    write_json(output_dir / "run_summary.json", summary)
    return summary


def write_optional_parquet(path: Path, rows: list[dict[str, object]]) -> None:
    try:
        import pandas as pd
    except Exception:
        return
    try:
        pd.DataFrame(rows).to_parquet(path, index=False)
    except Exception:
        return


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Estimate product-level revenue with confidence and review flags.")
    parser.add_argument("--company-master", default="data/input/company_master.csv")
    parser.add_argument("--product-evidence", default="data/input/product_evidence.csv")
    parser.add_argument("--manual-sources", default="data/input/manual_revenue_sources.csv")
    parser.add_argument("--external-market-data", default="data/input/external_market_data.csv")
    parser.add_argument("--fiscal-year", default="2025")
    parser.add_argument("--output-dir", default="data/output")
    parser.add_argument("--tickers", default="")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    summary = run_pipeline(args)
    print("Product revenue pipeline complete.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
