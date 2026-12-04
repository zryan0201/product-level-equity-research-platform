"""Build stricter revenue quality layers for Technology Hardware forecasting.

Outputs:
- total revenue source-ranked panel
- third-party fallback replacement queue
- standardized revenue breakdown table
- improvement summary
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zipfile import ZipFile

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR


FORECAST_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "quarterly_revenue_prediction_dataset"
)
SEC_FINANCIAL_DATASET_DIR = BASE_DIR / "data" / "raw" / "sec" / "financial_statement_data_sets"

TOTAL_REVENUE_CSV = FORECAST_DIR / "technology_hardware_5y_quarterly_total_revenue.csv"
SOURCE_REVENUE_CSV = FORECAST_DIR / "technology_hardware_5y_quarterly_revenue_sources.csv"
MODEL_PANEL_CSV = FORECAST_DIR / "technology_hardware_5y_quarterly_model_panel.csv"
HIGH_CONFIDENCE_BREAKDOWN_CSV = FORECAST_DIR / "technology_hardware_deep_source_breakdown_high_confidence.csv"

TOTAL_SOURCE_RANKED_CSV = FORECAST_DIR / "technology_hardware_total_revenue_source_ranked.csv"
SEC_REPLACEMENT_QUEUE_CSV = FORECAST_DIR / "technology_hardware_total_revenue_sec_replacement_queue.csv"
BREAKDOWN_STANDARDIZED_CSV = FORECAST_DIR / "technology_hardware_revenue_breakdown_standardized.csv"
BREAKDOWN_SUMMARY_CSV = FORECAST_DIR / "technology_hardware_revenue_breakdown_standardized_summary.csv"
BREAKDOWN_FEATURES_CSV = FORECAST_DIR / "technology_hardware_revenue_breakdown_model_features.csv"
QUALITY_SUMMARY_JSON = FORECAST_DIR / "technology_hardware_revenue_quality_layer_summary.json"
QUALITY_SUMMARY_CSV = FORECAST_DIR / "technology_hardware_revenue_quality_layer_summary.csv"

THIRD_PARTY_STATUSES = {
    "yfinance_quarterly_total_revenue",
    "stockanalysis_quarterly_total_revenue",
}

TOTAL_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "source_subsector_code",
    "source_subsector_label",
    "active_universe_role",
    "active_subsector_code",
    "active_subsector_label",
    "effective_scope_status",
    "sec_cik",
    "quarter_index_ascending",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "revenue_total",
    "revenue_total_unit",
    "revenue_total_status",
    "revenue_total_concept",
    "revenue_total_concept_label",
    "filing_form",
    "filed_date",
    "accession",
    "source_url",
    "strict_source_rank",
    "strict_source_type",
    "core_training_eligible",
    "model_weight_hint",
    "quality_note",
]

QUEUE_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "sec_cik",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "fallback_status",
    "fallback_value",
    "fallback_unit",
    "fallback_source_url",
    "fallback_source_rank",
    "replacement_priority",
    "sec_companyfacts_replacement_status",
    "nearest_sec_period_end",
    "nearest_sec_value",
    "nearest_sec_status",
    "nearest_sec_day_gap",
    "sec_financial_statement_dataset_status",
    "sec_financial_statement_dataset_value",
    "sec_financial_statement_dataset_tag",
    "sec_financial_statement_dataset_zip",
    "recommended_action",
    "evidence_note",
]

REVENUE_TAGS = {
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
    "SalesRevenueServicesNet",
    "OperatingRevenue",
    "OperatingRevenues",
    "NetSales",
    "Revenue",
}

BREAKDOWN_FIELDS = [
    "ticker",
    "company_name",
    "cik",
    "universe_row_id",
    "source_row_number",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "period_scope",
    "breakdown_type",
    "revenue_source_name_raw",
    "revenue_source_name_clean",
    "revenue_amount",
    "revenue_percent",
    "currency",
    "unit",
    "source_rank",
    "filing_form",
    "accession",
    "filed_date",
    "source_url",
    "source_table_title",
    "xbrl_tag",
    "xbrl_axis",
    "xbrl_member",
    "sum_to_total_check",
    "sum_to_total_status",
    "matched_total_revenue",
    "matched_total_revenue_source_rank",
    "evidence_note",
]

BREAKDOWN_SUMMARY_FIELDS = [
    "ticker",
    "company_name",
    "period_scope",
    "breakdown_type",
    "source_rank",
    "row_count",
    "period_count",
    "latest_period_end",
    "high_confidence_sum_count",
    "usable_sum_count",
    "needs_review_sum_count",
]

BREAKDOWN_FEATURE_FIELDS = [
    "ticker",
    "company_name",
    "universe_row_id",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "period_scope",
    "breakdown_type",
    "source_rank",
    "sum_to_total_status",
    "source_count",
    "total_breakdown_revenue",
    "matched_total_revenue",
    "largest_source_name",
    "largest_source_share",
    "top_2_source_concentration",
    "hardware_revenue_share",
    "service_revenue_share",
    "data_center_exposure",
    "automotive_exposure",
    "industrial_exposure",
    "consumer_exposure",
    "feature_quality_note",
]


def build_revenue_quality_layers() -> dict[str, Any]:
    """Build all stricter quality outputs."""
    total_rows = load_csv(TOTAL_REVENUE_CSV)
    source_rows = load_csv(SOURCE_REVENUE_CSV)
    high_confidence_rows = load_csv(HIGH_CONFIDENCE_BREAKDOWN_CSV)

    total_ranked_rows = [rank_total_row(row) for row in total_rows]
    write_csv(TOTAL_SOURCE_RANKED_CSV, total_ranked_rows, TOTAL_FIELDS)

    replacement_queue = build_replacement_queue(total_ranked_rows)
    write_csv(SEC_REPLACEMENT_QUEUE_CSV, replacement_queue, QUEUE_FIELDS)

    breakdown_rows = build_standardized_breakdown_rows(source_rows, high_confidence_rows, total_ranked_rows)
    breakdown_rows = attach_sum_to_total_checks(breakdown_rows, total_ranked_rows)
    write_csv(BREAKDOWN_STANDARDIZED_CSV, breakdown_rows, BREAKDOWN_FIELDS)

    breakdown_summary = build_breakdown_summary(breakdown_rows)
    write_csv(BREAKDOWN_SUMMARY_CSV, breakdown_summary, BREAKDOWN_SUMMARY_FIELDS)

    breakdown_features = build_breakdown_features(breakdown_rows)
    write_csv(BREAKDOWN_FEATURES_CSV, breakdown_features, BREAKDOWN_FEATURE_FIELDS)

    summary = build_summary(total_ranked_rows, replacement_queue, breakdown_rows, breakdown_summary, breakdown_features)
    write_json(QUALITY_SUMMARY_JSON, summary)
    write_summary_csv(summary)
    return summary


def rank_total_row(row: dict[str, str]) -> dict[str, str]:
    """Add strict source ranking to one total revenue row."""
    status = row.get("revenue_total_status", "")
    form = row.get("filing_form", "")
    if status == "reported_quarter":
        strict_rank = "A_sec_reported_quarter"
        source_type = "sec_companyfacts_xbrl"
        eligible = "yes"
        weight = "1.00"
        note = "Direct quarterly SEC/XBRL companyfacts value."
    elif status == "derived_q4_from_annual_less_q1_q3":
        strict_rank = "A_sec_derived_q4_from_annual"
        source_type = "sec_companyfacts_xbrl_derived"
        eligible = "yes"
        weight = "0.95"
        note = "Q4 derived from SEC/XBRL annual less Q1-Q3 within the same annual period."
    elif form in {"8-K", "6-K"} and "earning" in row.get("source_url", "").lower():
        strict_rank = "B_company_8k_earnings_release"
        source_type = "company_earnings_release"
        eligible = "yes"
        weight = "0.90"
        note = "Company earnings-release source."
    elif form in {"IR", "SUPPLEMENT"}:
        strict_rank = "C_company_ir_supplement"
        source_type = "company_ir_supplement"
        eligible = "yes_with_source_flag"
        weight = "0.80"
        note = "Company IR supplement source."
    elif status in THIRD_PARTY_STATUSES:
        strict_rank = "D_third_party_fallback"
        source_type = "third_party_fallback"
        eligible = "coverage_only"
        weight = "0.35"
        note = "Third-party fallback retained for coverage; queue for SEC replacement before core training."
    else:
        strict_rank = "unranked"
        source_type = "unknown"
        eligible = "review"
        weight = "0.00"
        note = "Unrecognized source status; review before modeling."
    output = {field: row.get(field, "") for field in TOTAL_FIELDS}
    output.update(
        {
            "strict_source_rank": strict_rank,
            "strict_source_type": source_type,
            "core_training_eligible": eligible,
            "model_weight_hint": weight,
            "quality_note": note,
        }
    )
    return output


def build_replacement_queue(total_ranked_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Create a queue for replacing third-party total revenue fallbacks with SEC sources."""
    fs_dataset_index = load_sec_financial_statement_dataset_index()
    sec_rows_by_key: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    sec_rows_by_universe: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in total_ranked_rows:
        if row["strict_source_rank"].startswith("A_sec"):
            sec_rows_by_key[(row["universe_row_id"], row["period_end"])].append(row)
            sec_rows_by_universe[row["universe_row_id"]].append(row)

    queue = []
    for row in total_ranked_rows:
        if row.get("revenue_total_status") not in THIRD_PARTY_STATUSES:
            continue
        exact_matches = sec_rows_by_key.get((row["universe_row_id"], row["period_end"]), [])
        nearest = nearest_sec_row(row, sec_rows_by_universe.get(row["universe_row_id"], []))
        if exact_matches:
            replacement_status = "replace_with_exact_sec_companyfacts"
            recommended = "replace_before_modeling"
            note = "Exact-period SEC companyfacts row exists; third-party fallback should not be used."
            nearest_row = exact_matches[0]
            gap = 0
        elif nearest and nearest[1] <= 45:
            replacement_status = "review_near_period_sec_companyfacts"
            recommended = "manual_period_alignment_review"
            note = "Nearby SEC companyfacts row exists; fiscal-calendar alignment may explain date gap."
            nearest_row, gap = nearest
        else:
            replacement_status = "no_sec_companyfacts_period_match"
            recommended = "keep_as_D_fallback_or_try_sec_notes_dataset"
            note = "No exact/near SEC companyfacts match in current cache; keep as D fallback unless SEC Notes/Financial Statement Data Set finds a value."
            nearest_row, gap = (nearest[0], nearest[1]) if nearest else ({}, "")
        fs_match = find_sec_financial_dataset_match(row, fs_dataset_index)
        if fs_match:
            fs_status = fs_match["match_status"]
            if fs_match["match_status"] == "exact":
                recommended = "replace_with_sec_financial_statement_dataset"
                note = "SEC Financial Statement Data Set exact-period revenue fact found; replace third-party fallback before core modeling."
            elif recommended.startswith("keep_as_D"):
                recommended = "review_sec_financial_statement_dataset_near_match"
                note = "SEC Financial Statement Data Set near-period revenue fact found; review fiscal-calendar alignment."
        else:
            fs_status = "no_cached_sec_financial_dataset_match"
            fs_match = {}
        queue.append(
            {
                "universe_row_id": row["universe_row_id"],
                "source_row_number": row["source_row_number"],
                "ticker": row["ticker"],
                "company_name": row["company_name"],
                "sec_cik": row["sec_cik"],
                "period_end": row["period_end"],
                "fiscal_year": row["fiscal_year"],
                "fiscal_period": row["fiscal_period"],
                "fallback_status": row["revenue_total_status"],
                "fallback_value": row["revenue_total"],
                "fallback_unit": row["revenue_total_unit"],
                "fallback_source_url": row["source_url"],
                "fallback_source_rank": row["strict_source_rank"],
                "replacement_priority": "high" if row.get("sec_cik") else "medium_nonstandard_filer",
                "sec_companyfacts_replacement_status": replacement_status,
                "nearest_sec_period_end": nearest_row.get("period_end", ""),
                "nearest_sec_value": nearest_row.get("revenue_total", ""),
                "nearest_sec_status": nearest_row.get("revenue_total_status", ""),
                "nearest_sec_day_gap": str(gap),
                "sec_financial_statement_dataset_status": fs_status,
                "sec_financial_statement_dataset_value": fs_match.get("value", ""),
                "sec_financial_statement_dataset_tag": fs_match.get("tag", ""),
                "sec_financial_statement_dataset_zip": fs_match.get("dataset_zip", ""),
                "recommended_action": recommended,
                "evidence_note": note,
            }
        )
    return queue


def load_sec_financial_statement_dataset_index() -> dict[tuple[str, str], list[dict[str, str]]]:
    """Load cached SEC Financial Statement Data Set revenue facts, if available."""
    index: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    if not SEC_FINANCIAL_DATASET_DIR.exists():
        return index
    for zip_path in sorted(SEC_FINANCIAL_DATASET_DIR.glob("*.zip")):
        try:
            with ZipFile(zip_path) as archive:
                sub_by_adsh = load_sec_dataset_submissions(archive)
                for fact in iter_sec_dataset_revenue_facts(archive, sub_by_adsh, zip_path.name):
                    index[(fact["cik"].zfill(10), fact["period_end"])].append(fact)
        except Exception:
            continue
    return index


def load_sec_dataset_submissions(archive: ZipFile) -> dict[str, dict[str, str]]:
    """Load sub.txt rows keyed by accession."""
    output = {}
    with archive.open("sub.txt") as handle:
        reader = csv.DictReader((line.decode("latin1") for line in handle), delimiter="\t")
        for row in reader:
            output[row.get("adsh", "")] = row
    return output


def iter_sec_dataset_revenue_facts(
    archive: ZipFile,
    sub_by_adsh: dict[str, dict[str, str]],
    zip_name: str,
) -> list[dict[str, str]]:
    """Iterate company-level quarterly revenue facts from num.txt."""
    output = []
    with archive.open("num.txt") as handle:
        reader = csv.DictReader((line.decode("latin1") for line in handle), delimiter="\t")
        for row in reader:
            tag = row.get("tag", "")
            if tag not in REVENUE_TAGS:
                continue
            if row.get("segments"):
                continue
            if row.get("qtrs") not in {"1", "0"}:
                continue
            sub = sub_by_adsh.get(row.get("adsh", ""), {})
            cik = str(sub.get("cik", "")).zfill(10)
            period_end = sec_dataset_date(row.get("ddate", ""))
            if not (cik and period_end and row.get("value")):
                continue
            output.append(
                {
                    "cik": cik,
                    "period_end": period_end,
                    "value": row.get("value", ""),
                    "tag": tag,
                    "adsh": row.get("adsh", ""),
                    "form": sub.get("form", ""),
                    "filed": sub.get("filed", ""),
                    "dataset_zip": zip_name,
                    "match_status": "",
                }
            )
    return output


def find_sec_financial_dataset_match(
    row: dict[str, str],
    fs_dataset_index: dict[tuple[str, str], list[dict[str, str]]],
) -> dict[str, str] | None:
    """Find exact or near SEC Financial Statement Data Set replacement."""
    cik = str(row.get("sec_cik", "")).zfill(10)
    period_end = row.get("period_end", "")
    exact = fs_dataset_index.get((cik, period_end), [])
    if exact:
        return exact[0] | {"match_status": "exact"}
    target = parse_date(period_end)
    if not target or not cik:
        return None
    nearby = []
    for (fact_cik, fact_period), facts in fs_dataset_index.items():
        if fact_cik != cik:
            continue
        parsed = parse_date(fact_period)
        if not parsed:
            continue
        gap = abs((parsed - target).days)
        if gap <= 45:
            nearby.append((gap, facts[0]))
    if nearby:
        gap, fact = min(nearby, key=lambda item: item[0])
        return fact | {"match_status": f"near_{gap}_days"}
    return None


def sec_dataset_date(value: str) -> str:
    """Convert SEC dataset YYYYMMDD to YYYY-MM-DD."""
    text = str(value or "")
    if not re.fullmatch(r"\d{8}", text):
        return ""
    return f"{text[:4]}-{text[4:6]}-{text[6:]}"


def nearest_sec_row(row: dict[str, str], sec_rows: list[dict[str, str]]) -> tuple[dict[str, str], int] | None:
    """Return nearest SEC row by period-end day gap."""
    target = parse_date(row.get("period_end"))
    if not target:
        return None
    candidates = []
    for sec_row in sec_rows:
        period = parse_date(sec_row.get("period_end"))
        if not period:
            continue
        candidates.append((sec_row, abs((period - target).days)))
    return min(candidates, key=lambda item: item[1]) if candidates else None


def build_standardized_breakdown_rows(
    source_rows: list[dict[str, str]],
    high_confidence_rows: list[dict[str, str]],
    total_ranked_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Build standardized source/product breakdown rows."""
    output = []
    output.extend(standardized_xbrl_source_rows(source_rows))
    output.extend(standardized_filing_table_rows(high_confidence_rows))
    return dedupe_breakdown_rows(output)


def standardized_xbrl_source_rows(source_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Standardize source revenue rows from XBRL companyfacts matching."""
    output = []
    for row in source_rows:
        amount = parse_number(row.get("source_revenue"))
        if amount is None:
            continue
        source_name = row.get("revenue_source_name", "")
        clean_name = clean_breakdown_name(source_name)
        output.append(
            {
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "cik": row.get("sec_cik", ""),
                "universe_row_id": row.get("universe_row_id", ""),
                "source_row_number": row.get("source_row_number", ""),
                "period_end": row.get("period_end", ""),
                "fiscal_year": row.get("fiscal_year", ""),
                "fiscal_period": row.get("fiscal_period", ""),
                "period_scope": "quarterly",
                "breakdown_type": classify_breakdown_type(source_name, row.get("source_concept_label", ""), row.get("source_concept", "")),
                "revenue_source_name_raw": source_name,
                "revenue_source_name_clean": clean_name,
                "revenue_amount": value_text(amount),
                "revenue_percent": "",
                "currency": row.get("source_revenue_unit", ""),
                "unit": row.get("source_revenue_unit", ""),
                "source_rank": "A_sec_xbrl_companyfacts_dimension",
                "filing_form": row.get("filing_form", ""),
                "accession": row.get("accession", ""),
                "filed_date": row.get("filed_date", ""),
                "source_url": row.get("source_url", ""),
                "source_table_title": row.get("source_concept_label", ""),
                "xbrl_tag": row.get("source_concept", ""),
                "xbrl_axis": "",
                "xbrl_member": "",
                "sum_to_total_check": "",
                "sum_to_total_status": "",
                "matched_total_revenue": "",
                "matched_total_revenue_source_rank": "",
                "evidence_note": "XBRL companyfacts concept matched to pipeline revenue source.",
            }
        )
    return output


def standardized_filing_table_rows(high_confidence_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Standardize high-confidence source breakdown rows from filing tables."""
    output = []
    for row in high_confidence_rows:
        amount = parse_number(row.get("value_scaled"))
        if amount is None:
            continue
        source_name = row.get("source_name", "")
        clean_name = clean_breakdown_name(source_name)
        period_end = row.get("period_end", "")
        fiscal_year, fiscal_period = fiscal_from_period(period_end, row.get("period_scope", ""))
        output.append(
            {
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "cik": "",
                "universe_row_id": row.get("universe_row_id", ""),
                "source_row_number": row.get("source_row_number", ""),
                "period_end": period_end,
                "fiscal_year": fiscal_year,
                "fiscal_period": fiscal_period,
                "period_scope": row.get("period_scope", ""),
                "breakdown_type": classify_breakdown_type(source_name, row.get("row_label", ""), row.get("column_label", "")),
                "revenue_source_name_raw": source_name,
                "revenue_source_name_clean": clean_name,
                "revenue_amount": value_text(amount),
                "revenue_percent": "",
                "currency": row.get("unit", ""),
                "unit": row.get("unit", ""),
                "source_rank": "B_sec_filing_table_high_confidence",
                "filing_form": row.get("form_type", ""),
                "accession": row.get("accession", ""),
                "filed_date": row.get("filing_date", ""),
                "source_url": row.get("source_url", ""),
                "source_table_title": infer_table_title(row),
                "xbrl_tag": "",
                "xbrl_axis": "",
                "xbrl_member": "",
                "sum_to_total_check": "",
                "sum_to_total_status": "",
                "matched_total_revenue": "",
                "matched_total_revenue_source_rank": "",
                "evidence_note": f"High-confidence SEC filing-table extraction ({row.get('match_type', '')}); original confidence={row.get('confidence', '')}.",
            }
        )
    return output


def attach_sum_to_total_checks(
    breakdown_rows: list[dict[str, str]],
    total_ranked_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Attach group-level sum-to-total checks to standardized breakdown rows."""
    total_exact: dict[tuple[str, str], dict[str, str]] = {}
    total_by_universe: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in total_ranked_rows:
        total_exact[(row["universe_row_id"], row["period_end"])] = row
        total_by_universe[row["universe_row_id"]].append(row)

    groups: dict[tuple[str, str, str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in breakdown_rows:
        key = (
            row["universe_row_id"],
            row["period_end"],
            row["period_scope"],
            row["breakdown_type"],
            row["source_rank"],
            row["accession"],
        )
        groups[key].append(row)

    group_checks = {}
    for key, rows in groups.items():
        universe_id, period_end, period_scope, _breakdown_type, _source_rank, _accession = key
        total_row = total_exact.get((universe_id, period_end))
        total_basis = "quarter_exact"
        if not total_row and period_scope == "annual":
            total_row = annual_total_from_quarters(total_by_universe.get(universe_id, []), period_end)
            total_basis = "annual_from_last_four_quarters"
        total_value = parse_number(total_row.get("revenue_total")) if total_row else None
        group_sum = sum(parse_number(row.get("revenue_amount")) or 0 for row in rows)
        if total_value and total_value != 0:
            ratio = group_sum / total_value
            status = sum_to_total_status(ratio)
            ratio_text = f"{ratio:.4f}"
            total_text = value_text(total_value)
            rank = total_row.get("strict_source_rank", "")
            note = f"Group sum / matched total using {total_basis}."
        else:
            ratio_text = ""
            status = "no_total_match"
            total_text = ""
            rank = ""
            note = "No comparable total revenue period found for sum-to-total check."
        group_checks[key] = (ratio_text, status, total_text, rank, note)

    for row in breakdown_rows:
        key = (
            row["universe_row_id"],
            row["period_end"],
            row["period_scope"],
            row["breakdown_type"],
            row["source_rank"],
            row["accession"],
        )
        ratio, status, total_text, rank, note = group_checks[key]
        amount = parse_number(row.get("revenue_amount"))
        total = parse_number(total_text)
        row["revenue_percent"] = f"{amount / total:.4f}" if amount is not None and total else ""
        row["sum_to_total_check"] = ratio
        row["sum_to_total_status"] = status
        row["matched_total_revenue"] = total_text
        row["matched_total_revenue_source_rank"] = rank
        row["evidence_note"] = f"{row['evidence_note']} {note}"
    return breakdown_rows


def annual_total_from_quarters(rows: list[dict[str, str]], period_end: str) -> dict[str, str] | None:
    """Approximate annual total by summing the latest four quarters ending at period_end."""
    target = parse_date(period_end)
    if not target:
        return None
    eligible = []
    for row in rows:
        row_date = parse_date(row.get("period_end"))
        if row_date and target - timedelta(days=400) <= row_date <= target:
            value = parse_number(row.get("revenue_total"))
            if value is not None:
                eligible.append((row_date, row, value))
    eligible = sorted(eligible, key=lambda item: item[0])[-4:]
    if len(eligible) < 4:
        return None
    total_value = sum(item[2] for item in eligible)
    latest = eligible[-1][1]
    return latest | {
        "revenue_total": value_text(total_value),
        "strict_source_rank": "derived_annual_total_from_four_quarters",
    }


def sum_to_total_status(ratio: float) -> str:
    """Classify a sum-to-total ratio."""
    if 0.98 <= ratio <= 1.02:
        return "high_confidence"
    if 0.90 <= ratio <= 1.10:
        return "usable_needs_review"
    return "outside_range_review"


def build_breakdown_summary(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Build summary metrics for standardized breakdown rows."""
    groups: dict[tuple[str, str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["ticker"], row["company_name"], row["period_scope"], row["breakdown_type"], row["source_rank"])].append(row)
    output = []
    for key, group_rows in sorted(groups.items()):
        ticker, company_name, period_scope, breakdown_type, source_rank = key
        statuses = Counter(row.get("sum_to_total_status", "") for row in group_rows)
        periods = sorted({row.get("period_end", "") for row in group_rows if row.get("period_end")})
        output.append(
            {
                "ticker": ticker,
                "company_name": company_name,
                "period_scope": period_scope,
                "breakdown_type": breakdown_type,
                "source_rank": source_rank,
                "row_count": str(len(group_rows)),
                "period_count": str(len(periods)),
                "latest_period_end": periods[-1] if periods else "",
                "high_confidence_sum_count": str(statuses["high_confidence"]),
                "usable_sum_count": str(statuses["usable_needs_review"]),
                "needs_review_sum_count": str(statuses["outside_range_review"] + statuses["no_total_match"]),
            }
        )
    return output


def build_breakdown_features(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Build model-ready feature rows from reliable breakdown groups."""
    reliable_statuses = {"high_confidence", "usable_needs_review"}
    groups: dict[tuple[str, str, str, str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row.get("sum_to_total_status") not in reliable_statuses:
            continue
        key = (
            row["ticker"],
            row["universe_row_id"],
            row["period_end"],
            row["period_scope"],
            row["breakdown_type"],
            row["source_rank"],
            row["accession"],
        )
        groups[key].append(row)
    output = []
    for group_rows in groups.values():
        by_source: dict[str, tuple[dict[str, str], float]] = {}
        for row in group_rows:
            amount = parse_number(row.get("revenue_amount")) or 0
            if amount <= 0:
                continue
            source = row["revenue_source_name_clean"]
            current = by_source.get(source)
            if not current or amount > current[1]:
                by_source[source] = (row, amount)
        amounts = list(by_source.values())
        if not amounts:
            continue
        total_breakdown = sum(amount for _row, amount in amounts)
        matched_total = parse_number(group_rows[0].get("matched_total_revenue")) or total_breakdown
        if not matched_total:
            continue
        sorted_amounts = sorted(amounts, key=lambda item: item[1], reverse=True)
        largest_row, largest_amount = sorted_amounts[0]
        top2_amount = sum(amount for _row, amount in sorted_amounts[:2])
        output.append(
            {
                "ticker": largest_row["ticker"],
                "company_name": largest_row["company_name"],
                "universe_row_id": largest_row["universe_row_id"],
                "period_end": largest_row["period_end"],
                "fiscal_year": largest_row["fiscal_year"],
                "fiscal_period": largest_row["fiscal_period"],
                "period_scope": largest_row["period_scope"],
                "breakdown_type": largest_row["breakdown_type"],
                "source_rank": largest_row["source_rank"],
                "sum_to_total_status": largest_row["sum_to_total_status"],
                "source_count": str(len({row["revenue_source_name_clean"] for row, _amount in amounts})),
                "total_breakdown_revenue": value_text(total_breakdown),
                "matched_total_revenue": value_text(matched_total),
                "largest_source_name": largest_row["revenue_source_name_clean"],
                "largest_source_share": ratio_text(largest_amount, matched_total),
                "top_2_source_concentration": ratio_text(top2_amount, matched_total),
                "hardware_revenue_share": thematic_share(amounts, matched_total, {"hardware", "product", "system", "device", "equipment", "platform"}),
                "service_revenue_share": thematic_share(amounts, matched_total, {"service", "services", "support", "subscription", "field"}),
                "data_center_exposure": thematic_share(amounts, matched_total, {"data center", "datacenter", "compute", "hpc", "high performance"}),
                "automotive_exposure": thematic_share(amounts, matched_total, {"automotive", "auto"}),
                "industrial_exposure": thematic_share(amounts, matched_total, {"industrial", "factory", "manufacturing"}),
                "consumer_exposure": thematic_share(amounts, matched_total, {"consumer", "smartphone", "phone", "iphone", "gaming", "wearables"}),
                "feature_quality_note": "Derived from standardized breakdown rows that passed high-confidence or usable sum-to-total checks.",
            }
        )
    return sorted(output, key=lambda row: (row["ticker"], row["period_end"], row["breakdown_type"], row["source_rank"]))


def thematic_share(amounts: list[tuple[dict[str, str], float]], total: float, terms: set[str]) -> str:
    """Compute a thematic share by matching source names to term set."""
    matched = 0.0
    for row, amount in amounts:
        text = f"{row.get('revenue_source_name_clean', '')} {row.get('source_table_title', '')}".lower()
        if any(term in text for term in terms):
            matched += amount
    return ratio_text(matched, total)


def ratio_text(numerator: float, denominator: float) -> str:
    """Format ratio."""
    if not denominator:
        return ""
    return f"{numerator / denominator:.4f}"


def build_summary(
    total_ranked_rows: list[dict[str, str]],
    queue_rows: list[dict[str, str]],
    breakdown_rows: list[dict[str, str]],
    breakdown_summary: list[dict[str, str]],
    breakdown_features: list[dict[str, str]],
) -> dict[str, Any]:
    """Build machine-readable summary."""
    source_rank_counts = Counter(row["strict_source_rank"] for row in total_ranked_rows)
    queue_counts = Counter(row["sec_companyfacts_replacement_status"] for row in queue_rows)
    fs_queue_counts = Counter(row["sec_financial_statement_dataset_status"] for row in queue_rows)
    recommended_counts = Counter(row["recommended_action"] for row in queue_rows)
    breakdown_type_counts = Counter(row["breakdown_type"] for row in breakdown_rows)
    breakdown_source_counts = Counter(row["source_rank"] for row in breakdown_rows)
    sum_status_counts = Counter(row["sum_to_total_status"] for row in breakdown_rows)
    return {
        "generated_at": "2026-05-20",
        "total_revenue_rows": len(total_ranked_rows),
        "total_revenue_source_rank_counts": dict(source_rank_counts),
        "third_party_fallback_queue_rows": len(queue_rows),
        "third_party_fallback_queue_tickers": len({row["ticker"] for row in queue_rows}),
        "companyfacts_replacement_status_counts": dict(queue_counts),
        "sec_financial_statement_dataset_status_counts": dict(fs_queue_counts),
        "replacement_recommended_action_counts": dict(recommended_counts),
        "standardized_breakdown_rows": len(breakdown_rows),
        "standardized_breakdown_tickers": len({row["ticker"] for row in breakdown_rows}),
        "standardized_breakdown_source_pairs": len({(row["universe_row_id"], row["revenue_source_name_clean"]) for row in breakdown_rows}),
        "breakdown_type_counts": dict(breakdown_type_counts),
        "breakdown_source_rank_counts": dict(breakdown_source_counts),
        "sum_to_total_status_counts": dict(sum_status_counts),
        "breakdown_summary_rows": len(breakdown_summary),
        "breakdown_model_feature_rows": len(breakdown_features),
        "breakdown_model_feature_tickers": len({row["ticker"] for row in breakdown_features}),
        "sec_notes_dataset_status": "not_downloaded_in_this_pass_large_monthly_dataset; schema is compatible and filing-table/XBRL layers are active",
    }


def write_summary_csv(summary: dict[str, Any]) -> None:
    """Write compact key/value summary."""
    with QUALITY_SUMMARY_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["metric", "value"])
        for key, value in summary.items():
            writer.writerow([key, json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value])


def classify_breakdown_type(*values: str) -> str:
    """Classify revenue breakdown type."""
    text = " ".join(values).lower()
    if any(marker in text for marker in ["geograph", "region", "americas", "emea", "asia", "china", "japan", "europe"]):
        return "geography"
    if any(marker in text for marker in ["end market", "data center", "automotive", "industrial", "consumer", "smartphone", "hpc", "high performance"]):
        return "end_market"
    if any(marker in text for marker in ["customer", "direct", "channel", "distributor", "operator", "carrier"]):
        return "customer"
    if any(marker in text for marker in ["product", "system", "platform", "device", "hardware", "software", "service", "services", "iphone", "mac", "graphics", "networking"]):
        return "product"
    if any(marker in text for marker in ["segment", "reportable", "business unit", "division"]):
        return "segment"
    return "segment"


def infer_table_title(row: dict[str, str]) -> str:
    """Infer a useful table title/evidence title."""
    label = f"{row.get('row_label', '')} {row.get('column_label', '')}"
    if "product line" in label.lower():
        return "Revenue by product line"
    if "end market" in label.lower():
        return "Revenue by end market"
    if "geograph" in label.lower():
        return "Revenue by geography"
    if "segment" in label.lower():
        return "Segment information"
    return label[:240]


def dedupe_breakdown_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe standardized rows."""
    seen = set()
    output = []
    for row in sorted(rows, key=lambda item: (item["ticker"], item["universe_row_id"], item["period_end"], item["source_rank"], item["revenue_source_name_clean"], item["revenue_amount"], item["accession"])):
        key = (
            row["universe_row_id"],
            row["period_end"],
            row["period_scope"],
            row["breakdown_type"],
            row["revenue_source_name_clean"],
            row["revenue_amount"],
            row["source_rank"],
            row["accession"],
            row["source_table_title"],
        )
        if key in seen:
            continue
        seen.add(key)
        output.append(row)
    return output


def clean_breakdown_name(value: str) -> str:
    """Clean a breakdown source name."""
    text = normalize_space(value)
    text = re.sub(r"\s+", " ", text).strip(" -:;")
    return text


def fiscal_from_period(period_end: str, period_scope: str) -> tuple[str, str]:
    """Infer fiscal year/period from period end."""
    parsed = parse_date(period_end)
    if not parsed:
        return "", ""
    if period_scope == "annual":
        return str(parsed.year), "FY"
    if period_scope == "semiannual":
        return str(parsed.year), "H1" if parsed.month <= 6 else "H2"
    return str(parsed.year), f"Q{((parsed.month - 1) // 3) + 1}"


def parse_date(value: str) -> datetime | None:
    """Parse YYYY-MM-DD date."""
    try:
        return datetime.strptime(value or "", "%Y-%m-%d")
    except ValueError:
        return None


def parse_number(value: Any) -> float | None:
    """Parse numeric strings."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
        return float(match.group(0)) if match else None


def normalize_space(value: Any) -> str:
    """Normalize whitespace."""
    return " ".join(str(value or "").replace("\ufeff", "").replace("_", " ").split())


def value_text(value: Any) -> str:
    """Format numeric value."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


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


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def main() -> None:
    """CLI entrypoint."""
    summary = build_revenue_quality_layers()
    print("Technology Hardware revenue quality layers written.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
