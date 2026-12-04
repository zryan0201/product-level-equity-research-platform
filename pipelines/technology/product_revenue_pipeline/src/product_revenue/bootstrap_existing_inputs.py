from __future__ import annotations

import argparse
from pathlib import Path

from .utils import clean_source_name, parse_percent, parse_revenue_amount, safe_float, split_pipe, write_csv


DEFAULT_TICKERS = ["NVDA", "AMD", "INTC", "AVGO", "QCOM", "TXN", "ADI", "MPWR", "ON", "NXPI"]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
TECH_HARDWARE_DIR = PROJECT_ROOT / "technology" / "sectors" / "101020_technology_hardware_and_equipment"
FRONTEND_FINAL_DATA_DIR = (
    TECH_HARDWARE_DIR
    / "outputs"
    / "frontend_standardized_current"
    / "standardized_final_all_data"
)
FINAL_DATA_FILES = [
    FRONTEND_FINAL_DATA_DIR / "10102010_semiconductors_frontend_standardized_final_all_data.csv",
    FRONTEND_FINAL_DATA_DIR / "10102015_electronic_components_frontend_standardized_final_all_data.csv",
    FRONTEND_FINAL_DATA_DIR / "10102020_production_technology_equipment_frontend_standardized_final_all_data.csv",
    FRONTEND_FINAL_DATA_DIR / "10102030_computer_hardware_frontend_standardized_final_all_data.csv",
]
TOTAL_REVENUE_TABLE = (
    PROJECT_ROOT
    / "technology"
    / "forecasting"
    / "technology_hardware_revenue_tables_for_teammates_20260521"
    / "tables"
    / "technology_hardware_total_revenue_with_sources.csv"
)


COMPANY_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "cik",
    "fiscal_year",
    "sector",
    "subsector_code",
    "subsector",
    "exchange",
    "country",
]
PRODUCT_EVIDENCE_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "product_name",
    "product_family",
    "product_category",
    "reported_segment_guess",
    "subsector_code",
    "subsector",
    "evidence_source_name",
    "evidence_url",
    "evidence_type",
    "evidence_note",
    "evidence_strength",
    "first_seen_year",
    "active_status",
]
MANUAL_SOURCE_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "cik",
    "fiscal_year",
    "fiscal_quarter",
    "source_name",
    "source_type",
    "reported_revenue_name",
    "reported_revenue_value",
    "reported_revenue_percent",
    "currency",
    "period_type",
    "source_url",
    "evidence_note",
    "confidence_override",
]
EXTERNAL_MARKET_FIELDS = [
    "ticker",
    "fiscal_year",
    "product_category",
    "market_size",
    "market_share",
    "shipment_units",
    "asp",
    "source_name",
    "source_type",
    "evidence_note",
    "confidence",
]


def bootstrap_inputs(args: argparse.Namespace) -> dict[str, int]:
    import csv

    tickers = set(args.tickers.split(",")) if args.tickers else None
    universe_id_map, total_anchor_rows = load_total_revenue_annual_anchors(args.fiscal_year)
    source_rows = []
    for path in FINAL_DATA_FILES:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if tickers and row.get("ticker") not in tickers:
                    continue
                row["source_file"] = path.name
                source_rows.append(row)

    company_rows = []
    evidence_rows = []
    manual_rows = []
    for row in source_rows:
        ticker = row.get("ticker", "")
        subsector_code = row.get("subsector_code", "")
        subsector_label = row.get("subsector_label", "")
        universe_row_id = universe_id_map.get((subsector_code, ticker)) or make_universe_row_id(row)
        source_row_number = universe_row_id.rsplit(":", 1)[-1] if ":" in universe_row_id else row.get("rank", "")
        company_rows.append(
            {
                "universe_row_id": universe_row_id,
                "source_row_number": source_row_number,
                "ticker": ticker,
                "company_name": row.get("company_name", ""),
                "cik": row.get("sec_cik", ""),
                "fiscal_year": args.fiscal_year,
                "sector": "Technology Hardware and Equipment",
                "subsector_code": subsector_code,
                "subsector": subsector_label,
                "exchange": "",
                "country": "US",
            }
        )
        source_urls = row.get("manual_revenue_override_source_urls") or row.get("manual_accuracy_source_urls", "")
        source_items = collect_source_items(row)
        derived_total_anchor = build_derived_total_anchor(row, universe_row_id, source_row_number, args.fiscal_year, source_urls, source_items)
        if derived_total_anchor:
            manual_rows.append(derived_total_anchor)
        elif total_anchor_rows.get(universe_row_id):
            manual_rows.append(total_anchor_rows[universe_row_id])
        for source in source_items:
            source_name = source["source_name"]
            products = source["products"]
            descriptions = source["descriptions"]
            revenue_raw = source["revenue_raw"]
            percent_raw = source["percent_raw"]
            index = source["index"]
            if source_name:
                manual_rows.append(
                    {
                        "universe_row_id": universe_row_id,
                        "source_row_number": source_row_number,
                        "ticker": ticker,
                        "company_name": row.get("company_name", ""),
                        "cik": row.get("sec_cik", ""),
                        "fiscal_year": args.fiscal_year,
                        "fiscal_quarter": "",
                        "source_name": "existing_subsector_final_all_data",
                        "source_type": infer_source_type(source_name),
                        "reported_revenue_name": source_name,
                        "reported_revenue_value": revenue_raw,
                        "reported_revenue_percent": percent_raw,
                        "currency": "USD",
                        "period_type": "annual",
                        "source_url": source_urls,
                        "evidence_note": row.get(f"source_{index}_evidence_snippets", "") or row.get("manual_revenue_override_notes", ""),
                        "confidence_override": "0.80" if parse_revenue_amount(revenue_raw) is not None else "0.35",
                    }
                )
            for product_index, product in enumerate(products):
                note = descriptions[product_index] if product_index < len(descriptions) else ""
                evidence_rows.append(
                    {
                        "universe_row_id": universe_row_id,
                        "source_row_number": source_row_number,
                        "ticker": ticker,
                        "company_name": row.get("company_name", ""),
                        "product_name": product,
                        "product_family": product,
                        "product_category": source_name or row.get("product_lane_label", ""),
                        "reported_segment_guess": source_name,
                        "subsector_code": subsector_code,
                        "subsector": subsector_label,
                        "evidence_source_name": "existing_subsector_final_all_data",
                        "evidence_url": source_urls,
                        "evidence_type": "manual research",
                        "evidence_note": note,
                        "evidence_strength": "high" if note else "medium",
                        "first_seen_year": args.fiscal_year,
                        "active_status": "active",
                    }
                )

    input_dir = Path(args.output_dir)
    input_dir.mkdir(parents=True, exist_ok=True)
    write_csv(input_dir / "company_master.csv", company_rows, COMPANY_FIELDS)
    write_csv(input_dir / "product_evidence.csv", evidence_rows, PRODUCT_EVIDENCE_FIELDS)
    write_csv(input_dir / "manual_revenue_sources.csv", manual_rows, MANUAL_SOURCE_FIELDS)
    write_csv(input_dir / "external_market_data.csv", [], EXTERNAL_MARKET_FIELDS)
    return {
        "companies": len(company_rows),
        "unique_tickers": len({row["ticker"] for row in company_rows}),
        "product_evidence_rows": len(evidence_rows),
        "manual_revenue_source_rows": len(manual_rows),
        "total_revenue_anchor_rows": sum(1 for row in manual_rows if row.get("source_type") == "total_revenue"),
        "derived_total_revenue_anchor_rows": sum(
            1
            for row in manual_rows
            if row.get("source_type") == "total_revenue" and row.get("source_name") == "derived_from_existing_revenue_sources"
        ),
    }


def collect_source_items(row: dict[str, str]) -> list[dict[str, object]]:
    sources = []
    for index in range(1, 4):
        source_name = clean_source_name(row.get(f"source_{index}_name", ""))
        if not source_name or source_name.lower().startswith("source "):
            continue
        sources.append(
            {
                "index": index,
                "source_name": source_name,
                "products": split_pipe(row.get(f"source_{index}_products", "")),
                "descriptions": split_pipe(row.get(f"source_{index}_product_descriptions", "")),
                "revenue_raw": row.get(f"source_{index}_revenue", ""),
                "percent_raw": row.get(f"source_{index}_percent", ""),
                "amount": parse_revenue_amount(row.get(f"source_{index}_revenue", "")),
            }
        )
    return sources


def build_derived_total_anchor(
    row: dict[str, str],
    universe_row_id: str,
    source_row_number: str,
    fiscal_year: str,
    source_urls: str,
    source_items: list[dict[str, object]],
) -> dict[str, str] | None:
    anchors = []
    percent_sum = 0.0
    for source in source_items:
        amount = source.get("amount")
        percent = parse_percent(str(source.get("percent_raw", "")))
        if percent is None or percent <= 0:
            continue
        percent_sum += percent
        if amount is None:
            continue
        anchors.append(float(amount) / (percent / 100.0))
    if not anchors or not (95.0 <= percent_sum <= 105.0):
        return None
    derived_total = sum(anchors) / len(anchors)
    return {
        "universe_row_id": universe_row_id,
        "source_row_number": source_row_number,
        "ticker": row.get("ticker", ""),
        "company_name": row.get("company_name", ""),
        "cik": row.get("sec_cik", ""),
        "fiscal_year": str(fiscal_year),
        "fiscal_quarter": "",
        "source_name": "derived_from_existing_revenue_sources",
        "source_type": "total_revenue",
        "reported_revenue_name": "Total Revenue",
        "reported_revenue_value": f"{derived_total:.2f}",
        "reported_revenue_percent": "100",
        "currency": "USD",
        "period_type": "annual",
        "source_url": source_urls,
        "evidence_note": f"Derived from existing top revenue sources because their reported percentages sum to {percent_sum:.2f}%.",
        "confidence_override": "0.80",
    }


def load_total_revenue_annual_anchors(fiscal_year: str) -> tuple[dict[tuple[str, str], str], dict[str, dict[str, str]]]:
    import csv

    universe_id_map: dict[tuple[str, str], str] = {}
    grouped: dict[str, list[dict[str, str]]] = {}
    if not TOTAL_REVENUE_TABLE.exists():
        return universe_id_map, {}
    with TOTAL_REVENUE_TABLE.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            universe_row_id = row.get("universe_row_id", "")
            key = (row.get("source_subsector_code", ""), row.get("ticker", ""))
            if universe_row_id:
                universe_id_map[key] = universe_row_id
            if row.get("fiscal_year") == str(fiscal_year) and universe_row_id:
                grouped.setdefault(universe_row_id, []).append(row)

    anchors = {}
    for universe_row_id, rows in grouped.items():
        amount, evidence = annual_total_from_quarter_rows(rows)
        if amount is None or not evidence:
            continue
        first = evidence[0]
        anchors[universe_row_id] = {
            "universe_row_id": universe_row_id,
            "source_row_number": first.get("source_row_number", ""),
            "ticker": first.get("ticker", ""),
            "company_name": first.get("company_name", ""),
            "cik": first.get("cik", ""),
            "fiscal_year": str(fiscal_year),
            "fiscal_quarter": "",
            "source_name": "technology_hardware_total_revenue_with_sources",
            "source_type": "total_revenue",
            "reported_revenue_name": "Total Revenue",
            "reported_revenue_value": f"{amount:.2f}",
            "reported_revenue_percent": "100",
            "currency": first.get("currency", "USD") or "USD",
            "period_type": "annual",
            "source_url": " | ".join(sorted({row.get("source_url", "") for row in evidence if row.get("source_url", "")}))[:2000],
            "evidence_note": "Annual total revenue derived from fiscal-year quarterly revenue rows in the prediction revenue table.",
            "confidence_override": "0.90",
        }
    return universe_id_map, anchors


def annual_total_from_quarter_rows(rows: list[dict[str, str]]) -> tuple[float | None, list[dict[str, str]]]:
    fy_rows = [row for row in rows if row.get("fiscal_period") == "FY" and safe_float(row.get("revenue_total")) is not None]
    if fy_rows:
        selected = max(fy_rows, key=lambda row: safe_float(row.get("revenue_total")) or 0.0)
        return safe_float(selected.get("revenue_total")), [selected]

    seen = set()
    evidence = []
    total = 0.0
    for row in rows:
        period = row.get("fiscal_period", "")
        if not period.startswith("Q"):
            continue
        amount = safe_float(row.get("revenue_total"))
        if amount is None:
            continue
        key = (row.get("period_end", ""), period, row.get("revenue_total", ""))
        if key in seen:
            continue
        seen.add(key)
        evidence.append(row)
        total += amount
    return (total, evidence) if evidence else (None, [])


def make_universe_row_id(row: dict[str, str]) -> str:
    subsector_code = row.get("subsector_code", "")
    ticker = row.get("ticker", "")
    rank = row.get("rank") or row.get("source_row_number") or "0"
    try:
        suffix = f"{int(float(rank)):04d}"
    except ValueError:
        suffix = str(rank).zfill(4)
    return f"{subsector_code}:{ticker}:{suffix}"


def infer_source_type(source_name: str) -> str:
    lowered = source_name.lower()
    if "licens" in lowered or "software" in lowered or "service" in lowered:
        return "product_or_service_revenue"
    if "geograph" in lowered or "china" in lowered or "us " in lowered or "international" in lowered:
        return "geographic_revenue"
    return "segment_revenue"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create product-revenue inputs from the four completed Technology Hardware pipelines.")
    parser.add_argument("--fiscal-year", default="2025")
    parser.add_argument("--tickers", default="", help="Optional comma-separated ticker subset. Leave blank for all four subsectors.")
    parser.add_argument("--output-dir", default="data/input")
    return parser


def main() -> None:
    summary = bootstrap_inputs(build_parser().parse_args())
    print("Product revenue MVP inputs created.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
