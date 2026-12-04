from __future__ import annotations

from collections import defaultdict
from typing import Any

from .utils import group_by, safe_float


VALIDATION_FIELDS = [
    "universe_row_id",
    "ticker",
    "company_name",
    "subsector_code",
    "subsector",
    "fiscal_year",
    "validation_rule",
    "validation_status",
    "validation_notes",
    "observed_value",
    "expected_value",
]


def validate_estimates(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    validation_report: list[dict[str, Any]] = []
    rows = [dict(row) for row in rows]
    apply_row_level_rules(rows, validation_report)
    apply_segment_reconciliation(rows, validation_report)
    apply_total_reconciliation(rows, validation_report)
    return rows, validation_report


def apply_row_level_rules(rows: list[dict[str, Any]], report: list[dict[str, Any]]) -> None:
    for row in rows:
        status = row.get("validation_status") or "pass"
        notes = [note for note in [row.get("validation_notes", "")] if note]
        mid = safe_float(row.get("estimated_product_revenue_mid"))
        if mid is not None and mid < 0:
            status = "fail"
            notes.append("Product revenue estimate cannot be negative.")
        if row.get("method") == "textual_prior_only" and mid is not None:
            status = "fail"
            notes.append("Text-only evidence cannot produce numeric revenue.")
        update_row_validation(row, status, notes)
        if status in {"warning", "fail"}:
            report.append(report_row(row, "row_level_validation", status, "; ".join(notes), row.get("estimated_product_revenue_mid", ""), "non-negative numeric rules"))


def apply_segment_reconciliation(rows: list[dict[str, Any]], report: list[dict[str, Any]]) -> None:
    for (_entity, _year, _segment), group in group_by(rows, "universe_row_id", "fiscal_year", "reported_segment").items():
        segment_revenue = safe_float(group[0].get("reported_segment_revenue"))
        numeric_rows = [row for row in group if safe_float(row.get("estimated_product_revenue_mid")) is not None]
        if segment_revenue is None or not numeric_rows:
            continue
        product_sum = sum(safe_float(row.get("estimated_product_revenue_mid")) or 0.0 for row in numeric_rows)
        tolerance = 0.05 if all(row.get("method") == "direct_reported" for row in numeric_rows) else 0.15
        if segment_revenue == 0:
            continue
        delta = abs(product_sum - segment_revenue) / segment_revenue
        status = "pass" if delta <= tolerance else "warning"
        notes = f"Segment product sum / reported segment revenue = {product_sum / segment_revenue:.4f}; tolerance={tolerance:.2f}."
        report.append(report_row(group[0], "segment_reconciliation", status, notes, f"{product_sum:.2f}", f"{segment_revenue:.2f}"))
        if status == "warning":
            for row in group:
                update_row_validation(row, "warning", [row.get("validation_notes", ""), notes])


def apply_total_reconciliation(rows: list[dict[str, Any]], report: list[dict[str, Any]]) -> None:
    for (_entity, _year), group in group_by(rows, "universe_row_id", "fiscal_year").items():
        total = safe_float(group[0].get("total_revenue"))
        if total is None or total <= 0:
            continue
        product_sum = sum(safe_float(row.get("estimated_product_revenue_mid")) or 0.0 for row in group)
        status = "pass"
        notes = f"Product revenue sum / total revenue = {product_sum / total:.4f}."
        if product_sum > total * 1.05:
            status = "fail"
            notes = f"{notes} Sum exceeds total revenue by more than 5%."
            for row in group:
                row["manual_review_status"] = "manual_review_required"
                update_row_validation(row, "fail", [row.get("validation_notes", ""), notes])
        report.append(report_row(group[0], "total_revenue_reconciliation", status, notes, f"{product_sum:.2f}", f"{total:.2f}"))


def update_row_validation(row: dict[str, Any], status: str, notes: list[str]) -> None:
    current = row.get("validation_status")
    if current == "fail" or status == "fail":
        row["validation_status"] = "fail"
    elif current == "warning" or status == "warning":
        row["validation_status"] = "warning"
    else:
        row["validation_status"] = "pass"
    row["validation_notes"] = "; ".join([note for note in notes if note])


def report_row(row: dict[str, Any], rule: str, status: str, notes: str, observed: str, expected: str) -> dict[str, Any]:
    return {
        "universe_row_id": row.get("universe_row_id", ""),
        "ticker": row.get("ticker", ""),
        "company_name": row.get("company_name", ""),
        "subsector_code": row.get("subsector_code", ""),
        "subsector": row.get("subsector", ""),
        "fiscal_year": row.get("fiscal_year", ""),
        "validation_rule": rule,
        "validation_status": status,
        "validation_notes": notes,
        "observed_value": observed,
        "expected_value": expected,
    }


def build_manual_review_queue(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    queue = []
    for row in rows:
        if not needs_manual_review(row):
            continue
        item = {
            "universe_row_id": row.get("universe_row_id", ""),
            "ticker": row.get("ticker", ""),
            "company_name": row.get("company_name", ""),
            "subsector_code": row.get("subsector_code", ""),
            "subsector": row.get("subsector", ""),
            "fiscal_year": row.get("fiscal_year", ""),
            "reported_segment": row.get("reported_segment", ""),
            "product_category": row.get("product_category", ""),
            "product_family": row.get("product_family", ""),
            "product_name": row.get("product_name", ""),
            "estimated_product_revenue_mid": row.get("estimated_product_revenue_mid", ""),
            "method": row.get("method", ""),
            "confidence_score": row.get("confidence_score", ""),
            "confidence_label": row.get("confidence_label", ""),
            "validation_status": row.get("validation_status", ""),
            "validation_notes": row.get("validation_notes", ""),
            "review_question": review_question(row),
            "suggested_next_action": suggested_next_action(row),
        }
        queue.append(item)
    return queue


def needs_manual_review(row: dict[str, Any]) -> bool:
    return (
        row.get("confidence_label") in {"low", "needs_more_research"}
        or row.get("validation_status") in {"warning", "fail"}
        or row.get("manual_review_status") in {"review_recommended", "manual_review_required", "needs_more_research"}
    )


def review_question(row: dict[str, Any]) -> str:
    if row.get("method") == "textual_prior_only":
        return "Only textual product evidence exists; can we find a numeric segment, market, shipment, or ASP source?"
    if row.get("validation_status") == "fail":
        return "Product revenue estimates do not reconcile; which source or allocation should be corrected?"
    if row.get("manual_review_status") == "review_recommended":
        return "Need to verify whether this product family fully belongs to the reported segment."
    if row.get("confidence_label") == "low":
        return "Need stronger independent evidence for this product revenue estimate."
    return "Review recommended based on confidence or validation flags."


def suggested_next_action(row: dict[str, Any]) -> str:
    if row.get("method") == "textual_prior_only":
        return "Search 10-K segment table, investor deck, earnings call, or market data before assigning a number."
    if row.get("validation_status") in {"warning", "fail"}:
        return "Check source table and segment membership; confirm whether reported sources overlap."
    return "Confirm product-to-segment mapping and evidence strength."
