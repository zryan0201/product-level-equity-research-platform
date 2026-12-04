"""Merge manual revenue-source fixes into the Semiconductor revenue/product map."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

try:
    import pandas as pd
except ImportError:  # pragma: no cover - handled at runtime.
    pd = None

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_source_backed_full import stable_id
from build_semiconductor_subsector_pipeline import REVIEW_DIR
from icb_technology_taxonomy import BASE_DIR

REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVIEW_DIR / "revenue_product_manual_overrides.json"
REVENUE_MANUAL_OVERRIDES_CSV_PATH = REVIEW_DIR / "revenue_product_manual_overrides.csv"

DEFAULT_SOURCE_FILES = [
    Path.home() / "Downloads" / "revenue_sources_manual_filled_first_batch.xlsx",
    Path.home() / "Downloads" / "revenue_sources_manual_filled_second_batch.xlsx",
    Path.home() / "Downloads" / "revenue_sources_manual_filled_third_batch.xlsx",
    Path.home() / "Downloads" / "revenue_sources_manual_filled_fourth_batch.xlsx",
    Path.home() / "Downloads" / "revenue_sources_manual_filled_fifth_batch.xlsx",
    Path.home() / "Downloads" / "revenue_sources_manual_filled_final_batch.xlsx",
    Path.home() / "Downloads" / "manual_revenue_source_completed_merged.csv",
]

VALID_DECISIONS = {"replace", "keep_current", "needs_more_research"}

CSV_FIELDS = [
    "ticker",
    "company_id",
    "company_name",
    "manual_decision",
    "source_count",
    "source_names",
    "reviewer",
    "reviewed_at",
    "source_file",
    "source_sheet",
    "notes",
]


def build_revenue_manual_overrides(
    source_files: list[Path] | None = None,
    *,
    strict_sources: bool = False,
) -> dict[str, Any]:
    """Merge manual workbook rows into a ticker-level override registry."""
    if pd is None:
        raise RuntimeError("pandas is required to read manual revenue-source workbook files.")

    paths = source_files or DEFAULT_SOURCE_FILES
    ensure_excel_dependencies(paths)
    source_status = source_file_status(paths)
    if strict_sources:
        missing = [str(item["path"]) for item in source_status if not item["exists"]]
        if missing:
            raise FileNotFoundError(f"Missing manual revenue override workbook(s): {missing}")

    rows: list[dict[str, Any]] = []
    for order, path in enumerate(paths):
        if not path.exists():
            continue
        rows.extend(read_source_rows(path, source_order=order))

    by_ticker: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_ticker.setdefault(row["ticker"], []).append(row)

    records = []
    conflicts = []
    for ticker, ticker_rows in sorted(by_ticker.items()):
        selected = sorted(ticker_rows, key=lambda row: (row["source_order"], row["source_row"]))[-1]
        active_rows = [
            row
            for row in ticker_rows
            if row["source_order"] == selected["source_order"]
        ]
        decisions = sorted({row["manual_decision"] for row in active_rows})
        if len(decisions) > 1:
            conflicts.append({"ticker": ticker, "decisions": decisions})
        records.append(build_override_record(selected, duplicate_count=len(ticker_rows), conflict_status="conflict" if len(decisions) > 1 else "none"))

    payload = {
        "registry_id": "semiconductor_revenue_product_manual_overrides",
        "status": "generated_from_manual_filled_workbooks",
        "source_policy": (
            "Manual rows override machine-extracted revenue/product sources. "
            "Later source files supersede earlier rows for the same ticker. "
            "The literal ticker 'NA' is preserved; workbook parsing disables default NA-value conversion."
        ),
        "source_files": [
            {
                "path": str(item["path"]),
                "exists": item["exists"],
                "manual_row_count": item.get("manual_row_count", 0),
            }
            for item in source_status
        ],
        "raw_row_count": len(rows),
        "override_count": len(records),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "decision_counts": count_values(records, "manual_decision"),
        "records": records,
    }
    write_json(REVENUE_MANUAL_OVERRIDES_JSON_PATH, payload)
    write_csv(REVENUE_MANUAL_OVERRIDES_CSV_PATH, [csv_row(record) for record in records], CSV_FIELDS)
    return payload


def source_file_status(paths: list[Path]) -> list[dict[str, Any]]:
    """Return source file status and manual row counts."""
    ensure_excel_dependencies(paths)
    status = []
    for path in paths:
        manual_row_count = 0
        if path.exists() and pd is not None:
            if path.suffix.lower() == ".csv":
                frame = pd.read_csv(path, dtype=str, keep_default_na=False).fillna("")
                if "completed_status" in frame.columns and "ticker" in frame.columns:
                    manual_row_count += int(frame["ticker"].astype(str).str.strip().ne("").sum())
            else:
                for sheet in pd.ExcelFile(path).sheet_names:
                    frame = pd.read_excel(path, sheet_name=sheet, dtype=str, keep_default_na=False).fillna("")
                    if "manual_decision" in frame.columns and "ticker" in frame.columns:
                        manual_row_count += int(frame["ticker"].astype(str).str.strip().ne("").sum())
        status.append({"path": path, "exists": path.exists(), "manual_row_count": manual_row_count})
    return status


def read_source_rows(path: Path, *, source_order: int) -> list[dict[str, Any]]:
    """Read manual override rows from a supported source file."""
    if path.suffix.lower() == ".csv":
        return read_completed_csv_rows(path, source_order=source_order)
    return read_workbook_rows(path, source_order=source_order)


def read_workbook_rows(path: Path, *, source_order: int) -> list[dict[str, Any]]:
    """Read all manual-decision sheets from one workbook."""
    ensure_excel_dependencies([path])
    rows = []
    for sheet in pd.ExcelFile(path).sheet_names:
        frame = pd.read_excel(path, sheet_name=sheet, dtype=str, keep_default_na=False).fillna("")
        if "manual_decision" not in frame.columns or "ticker" not in frame.columns:
            continue
        for index, row in frame.iterrows():
            ticker = clean_ticker(row.get("ticker", ""))
            if not ticker:
                continue
            decision = clean_cell(row.get("manual_decision", "")).lower()
            if decision not in VALID_DECISIONS:
                decision = "needs_more_research"
            rows.append(
                {
                    "source_order": source_order,
                    "source_file": path.name,
                    "source_path": str(path),
                    "source_sheet": sheet,
                    "source_row": int(index) + 2,
                    "ticker": ticker,
                    "company_id": clean_cell(row.get("company_id", "")),
                    "company_name": clean_cell(row.get("company_name", "")),
                    "current_status": clean_cell(row.get("current_status", "")),
                    "current_review_priority": clean_cell(row.get("current_review_priority", "")),
                    "current_review_reason": clean_cell(row.get("current_review_reason", "")),
                    "product_lane": clean_cell(row.get("product_lane", "")),
                    "product_lane_label": clean_cell(row.get("product_lane_label", "")),
                    "annual_filing_form_type": clean_cell(row.get("annual_filing_form_type", "")),
                    "annual_filing_date": clean_cell(row.get("annual_filing_date", "")),
                    "manual_decision": decision,
                    "reviewer": clean_cell(row.get("reviewer", "")),
                    "reviewed_at": clean_cell(row.get("reviewed_at", "")),
                    "notes": clean_cell(row.get("notes", "")),
                    "source_urls": clean_cell(row.get("source_urls", "")),
                    "sources": manual_source_records(row, ticker=ticker),
                }
            )
    return rows


def ensure_excel_dependencies(paths: list[Path]) -> None:
    """Make openpyxl importable when workbook sources are present."""
    if not any(path.exists() and path.suffix.lower() in {".xlsx", ".xlsm"} for path in paths):
        return
    try:
        import openpyxl  # noqa: F401

        return
    except ImportError:
        pass

    bundled_site_packages = (
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "python"
        / "lib"
        / "python3.12"
        / "site-packages"
    )
    if bundled_site_packages.exists() and str(bundled_site_packages) not in sys.path:
        sys.path.append(str(bundled_site_packages))

    try:
        import openpyxl  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "openpyxl is required to read manual revenue-source workbook files. "
            "Install openpyxl for the active Python runtime or run with the bundled spreadsheet runtime."
        ) from exc


def read_completed_csv_rows(path: Path, *, source_order: int) -> list[dict[str, Any]]:
    """Read the completed needs-more-research CSV as replacement overrides."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False).fillna("")
    if "completed_status" not in frame.columns or "ticker" not in frame.columns:
        return []

    rows = []
    for index, row in frame.iterrows():
        ticker = clean_ticker(row.get("ticker", ""))
        if not ticker:
            continue
        completed_status = clean_cell(row.get("completed_status", ""))
        notes = clean_cell(row.get("completed_manual_notes", ""))
        rows.append(
            {
                "source_order": source_order,
                "source_file": path.name,
                "source_path": str(path),
                "source_sheet": "completed_csv",
                "source_row": int(index) + 2,
                "ticker": ticker,
                "company_id": "",
                "company_name": clean_cell(row.get("company_name", "")),
                "current_status": completed_status,
                "current_review_priority": "",
                "current_review_reason": "",
                "product_lane": "",
                "product_lane_label": "",
                "annual_filing_form_type": "",
                "annual_filing_date": "",
                "manual_decision": "replace",
                "reviewer": "manual_completed_csv",
                "reviewed_at": "",
                "notes": f"{completed_status}: {notes}".strip(": "),
                "source_urls": clean_cell(row.get("source_urls", "")),
                "sources": completed_source_records(row, ticker=ticker),
            }
        )
    return rows


def build_override_record(row: dict[str, Any], *, duplicate_count: int, conflict_status: str) -> dict[str, Any]:
    """Build one ticker-level override record."""
    sources = [
        {**source, "rank": index + 1}
        for index, source in enumerate(row["sources"])
    ]
    return {
        "ticker": row["ticker"],
        "company_id": row["company_id"],
        "company_name": row["company_name"],
        "manual_decision": row["manual_decision"],
        "current_status": row["current_status"],
        "current_review_priority": row["current_review_priority"],
        "current_review_reason": row["current_review_reason"],
        "product_lane": row["product_lane"],
        "product_lane_label": row["product_lane_label"],
        "annual_filing_form_type": row["annual_filing_form_type"],
        "annual_filing_date": row["annual_filing_date"],
        "top_revenue_sources": sources,
        "source_count": len(sources),
        "reviewer": row["reviewer"],
        "reviewed_at": row["reviewed_at"],
        "notes": row["notes"],
        "source_urls": row["source_urls"],
        "source_file": row["source_file"],
        "source_path": row["source_path"],
        "source_sheet": row["source_sheet"],
        "source_row": row["source_row"],
        "duplicate_count": duplicate_count,
        "conflict_status": conflict_status,
    }


def manual_source_records(row: Any, *, ticker: str) -> list[dict[str, Any]]:
    """Build normalized manual source records from manual_source_1..3 columns."""
    records = []
    product_lane = clean_cell(row.get("product_lane", ""))
    product_lane_label = clean_cell(row.get("product_lane_label", ""))
    company_name = clean_cell(row.get("company_name", ""))
    source_urls = clean_cell(row.get("source_urls", ""))
    for index in range(1, 4):
        name = clean_cell(row.get(f"manual_source_{index}_name", ""))
        if not name:
            continue
        revenue = parse_number(row.get(f"manual_source_{index}_revenue", ""))
        percent = parse_percent(row.get(f"manual_source_{index}_percent", ""))
        currency = clean_cell(row.get(f"manual_source_{index}_currency", ""))
        unit = clean_cell(row.get(f"manual_source_{index}_unit", ""))
        important_products_text = clean_cell(row.get(f"manual_source_{index}_important_products", ""))
        product_description = clean_cell(row.get(f"manual_source_{index}_product_description", ""))
        evidence_note = clean_cell(row.get(f"manual_source_{index}_evidence_note", ""))
        product_records = manual_product_records(
            ticker=ticker,
            source_name=name,
            important_products_text=important_products_text,
            product_description=product_description,
            product_lane=product_lane,
            product_lane_label=product_lane_label,
            evidence_note=evidence_note,
        )
        evidence = manual_evidence(
            ticker=ticker,
            rank=index,
            source_name=name,
            evidence_note=evidence_note,
            source_urls=source_urls,
        )
        source = {
            "rank": index,
            "source_name": name,
            "revenue": revenue,
            "revenue_currency": currency,
            "revenue_unit": unit,
            "revenue_percent": percent,
            "revenue_known": revenue is not None or percent is not None,
            "revenue_display": revenue_display(revenue, currency, unit, percent),
            "extraction_method": "manual_revenue_product_override",
            "confidence": "manual_reviewed",
            "important_products": [record["product_name"] for record in product_records],
            "important_product_records": product_records,
            "evidence": [evidence] if evidence else [],
            "review_note": "Manual revenue/product override from analyst-filled workbook.",
            "manual_product_description": product_description,
            "manual_evidence_note": evidence_note,
            "manual_source_url": source_urls,
            "company_name": company_name,
        }
        records.append(source)
    return records


def completed_source_records(row: Any, *, ticker: str) -> list[dict[str, Any]]:
    """Build normalized source records from the completed company-level CSV."""
    records = []
    company_name = clean_cell(row.get("company_name", ""))
    source_urls = clean_cell(row.get("source_urls", ""))
    products_text = clean_cell(row.get("completed_products", ""))
    evidence_note = clean_cell(row.get("completed_manual_notes", ""))
    completed_status = clean_cell(row.get("completed_status", ""))
    for index, item in enumerate(split_completed_source_items(row.get("completed_top_sources", "")), start=1):
        name, value_text = split_completed_source_value(item)
        parsed = parse_completed_revenue_text(value_text)
        product_records = manual_product_records(
            ticker=ticker,
            source_name=name,
            important_products_text=products_text,
            product_description=products_text,
            product_lane="",
            product_lane_label="",
            evidence_note=evidence_note,
        )
        evidence = manual_evidence(
            ticker=ticker,
            rank=index,
            source_name=name,
            evidence_note=evidence_note,
            source_urls=source_urls,
        )
        source = {
            "rank": index,
            "source_name": name,
            "revenue": parsed["revenue"],
            "revenue_currency": parsed["currency"],
            "revenue_unit": parsed["unit"],
            "revenue_percent": parsed["percent"],
            "revenue_known": parsed["revenue"] is not None or parsed["percent"] is not None or bool(value_text),
            "revenue_display": parsed["display"],
            "extraction_method": "manual_completed_revenue_product_override",
            "confidence": "manual_reviewed",
            "important_products": [record["product_name"] for record in product_records],
            "important_product_records": product_records,
            "evidence": [evidence] if evidence else [],
            "review_note": f"Completed manual revenue/product override ({completed_status}).",
            "manual_product_description": products_text,
            "manual_evidence_note": evidence_note,
            "manual_source_url": source_urls,
            "company_name": company_name,
            "completed_status": completed_status,
            "raw_completed_source_text": item,
        }
        records.append(source)
    return records


def split_completed_source_items(value: Any) -> list[str]:
    """Split the completed top-source summary into individual source rows."""
    text = clean_cell(value)
    if not text:
        return []
    return [part.strip() for part in text.split(";") if part.strip()]


def split_completed_source_value(item: str) -> tuple[str, str]:
    """Split a completed source item into source name and displayed revenue text."""
    parts = re.split(r"\s+(?:\u2014|\u2013|-)\s+", item, maxsplit=1)
    if len(parts) == 2:
        return clean_cell(parts[0]), clean_cell(parts[1])
    return clean_cell(item), ""


def parse_completed_revenue_text(value: str) -> dict[str, Any]:
    """Parse common completed revenue display text while preserving original display."""
    text = clean_cell(value)
    currency = completed_currency(text)
    percent = parse_completed_percent(text)
    revenue, unit = parse_completed_money(text)
    return {
        "revenue": revenue,
        "currency": currency,
        "unit": unit,
        "percent": percent,
        "display": text,
    }


def completed_currency(text: str) -> str:
    """Infer currency code from completed revenue text."""
    if "NT$" in text:
        return "TWD"
    if re.search(r"\bUSD\b|US\$", text, re.IGNORECASE):
        return "USD"
    return ""


def parse_completed_percent(text: str) -> float | None:
    """Parse a single percent from completed revenue text."""
    match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*%", text)
    if not match:
        return None
    return parse_number(match.group(1))


def parse_completed_money(text: str) -> tuple[float | None, str]:
    """Parse exact money values from completed revenue text."""
    money_matches = re.findall(
        r"(?:USD|US\$|NT\$)\s*([0-9][0-9,]*(?:\.\d+)?)(?:\s*([MB]))?",
        text,
        flags=re.IGNORECASE,
    )
    if not money_matches:
        return None, ""
    if len(money_matches) > 1 or re.search(r"\d\s*[\u2013-]\s*\d", text):
        return None, ""
    amount_text, suffix = money_matches[0]
    amount = parse_number(amount_text)
    if amount is None:
        return None, ""
    suffix = suffix.upper()
    if suffix == "B":
        return amount, "billions"
    if suffix == "M":
        return amount, "millions"
    return amount, ""


def manual_product_records(
    *,
    ticker: str,
    source_name: str,
    important_products_text: str,
    product_description: str,
    product_lane: str,
    product_lane_label: str,
    evidence_note: str,
) -> list[dict[str, Any]]:
    """Build important-product records from one manual source row."""
    product_names = split_product_names(important_products_text) or [f"{source_name} offerings"]
    records = []
    for product_name in product_names:
        records.append(
            {
                "product_id": stable_id(ticker, source_name, product_name, "manual"),
                "product_name": product_name,
                "product_description": product_description or f"{product_name} mapped under {source_name}.",
                "product_lane": product_lane,
                "product_lane_label": product_lane_label,
                "matched_terms": [],
                "evidence": [
                    {
                        "source_id": stable_id("manual_revenue_override", ticker, source_name),
                        "local_text_path": "",
                        "evidence_role": "manual_revenue_source_evidence",
                        "matched_term": source_name,
                        "matched_anchor": evidence_note[:180],
                        "match_level": "manual_review",
                        "snippet": evidence_note,
                    }
                ]
                if evidence_note
                else [],
            }
        )
    return records


def manual_evidence(
    *,
    ticker: str,
    rank: int,
    source_name: str,
    evidence_note: str,
    source_urls: str,
) -> dict[str, Any]:
    """Build a compact evidence object for manual override provenance."""
    if not evidence_note and not source_urls:
        return {}
    return {
        "source_id": stable_id("manual_revenue_override", ticker, rank, source_name),
        "local_text_path": "",
        "evidence_role": "manual_revenue_source_evidence",
        "matched_term": source_name,
        "matched_anchor": evidence_note[:180],
        "match_level": "manual_review",
        "snippet": evidence_note,
        "source_urls": source_urls,
    }


def split_product_names(value: str) -> list[str]:
    """Split product names only on strong separators to avoid breaking comma-heavy product lists."""
    if not value:
        return []
    if "|" in value or ";" in value:
        return [part.strip() for part in re.split(r"[|;]+", value) if part.strip()]
    return [value.strip()]


def parse_number(value: Any) -> float | None:
    """Parse a spreadsheet numeric cell."""
    clean = clean_cell(value)
    if not clean:
        return None
    clean = clean.replace(",", "").replace("$", "").replace("€", "")
    try:
        number = float(clean)
    except ValueError:
        return None
    if math.isnan(number):
        return None
    return number


def parse_percent(value: Any) -> float | None:
    """Parse percent cells such as 90.5% or 90.5."""
    clean = clean_cell(value)
    if not clean:
        return None
    clean = clean.replace("%", "").replace(",", "")
    try:
        number = float(clean)
    except ValueError:
        return None
    if math.isnan(number):
        return None
    return number


def revenue_display(
    revenue: float | None,
    currency: str,
    unit: str,
    percent: float | None,
) -> str:
    """Render manual revenue values."""
    if revenue is not None:
        value = f"{revenue:,.3f}".rstrip("0").rstrip(".")
        return " ".join(part for part in [currency, value, unit] if part).strip()
    if percent is not None:
        return f"{percent:g}% of revenue"
    return ""


def csv_row(record: dict[str, Any]) -> dict[str, str]:
    """Flatten one override record for CSV."""
    return {
        "ticker": record["ticker"],
        "company_id": record["company_id"],
        "company_name": record["company_name"],
        "manual_decision": record["manual_decision"],
        "source_count": str(record["source_count"]),
        "source_names": " | ".join(source["source_name"] for source in record["top_revenue_sources"]),
        "reviewer": record["reviewer"],
        "reviewed_at": record["reviewed_at"],
        "source_file": record["source_file"],
        "source_sheet": record["source_sheet"],
        "notes": record["notes"],
    }


def clean_ticker(value: Any) -> str:
    """Normalize ticker while preserving literal NA."""
    return re.sub(r"[^A-Za-z0-9.]+", "", clean_cell(value)).upper()


def clean_cell(value: Any) -> str:
    """Normalize spreadsheet cell text."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-file",
        action="append",
        type=Path,
        dest="source_files",
        help="Manual filled workbook. Can be passed multiple times. Defaults to the six known local batches.",
    )
    parser.add_argument("--strict-sources", action="store_true", help="Fail if any default source workbook is missing.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = build_revenue_manual_overrides(
        source_files=args.source_files,
        strict_sources=args.strict_sources,
    )
    print("Semiconductor revenue manual overrides written.")
    print("Raw manual rows:", payload["raw_row_count"])
    print("Override count:", payload["override_count"])
    print("Decision counts:", payload["decision_counts"])
    print("Conflicts:", payload["conflict_count"])
    print("Output:", str(REVENUE_MANUAL_OVERRIDES_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
