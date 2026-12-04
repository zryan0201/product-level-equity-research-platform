from __future__ import annotations

from typing import Any

from .utils import clean_source_name, normalize_name, parse_percent, parse_revenue_amount


ANCHOR_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "cik",
    "fiscal_year",
    "fiscal_quarter",
    "reported_revenue_name",
    "reported_revenue_value",
    "reported_revenue_percent",
    "currency",
    "period_type",
    "source_type",
    "source_name",
    "source_url",
    "xbrl_concept",
    "xbrl_axis",
    "xbrl_member",
    "revenue_anchor_class",
    "anchor_classification_status",
    "confidence_base",
    "manual_review_status",
    "evidence_note",
]


def classify_revenue_anchor(row: dict[str, str]) -> tuple[str, str]:
    declared = normalize_name(row.get("source_type", ""))
    combined = normalize_name(
        " ".join(
            [
                row.get("reported_revenue_name", ""),
                row.get("source_type", ""),
                row.get("xbrl_concept", ""),
                row.get("xbrl_axis", ""),
                row.get("xbrl_member", ""),
            ]
        )
    )
    if declared in {
        "total revenue",
        "total_revenue",
    }:
        return "total_revenue", "classified"
    if "geograph" in combined or "country" in combined or "region" in combined:
        return "geographic_revenue", "classified"
    if "customer" in combined:
        return "customer_revenue", "classified"
    if "product" in combined or "service" in combined or "license" in combined or "licensing" in combined:
        return "product_or_service_revenue", "classified"
    if "segment" in combined or "business" in combined or "division" in combined or "end market" in combined:
        return "segment_revenue", "classified"
    if declared:
        return declared.replace(" ", "_"), "uncertain"
    return "other_revenue", "uncertain"


def build_revenue_anchors(
    company_rows: list[dict[str, str]],
    manual_source_rows: list[dict[str, str]],
    fiscal_year: str,
) -> list[dict[str, Any]]:
    company_by_entity = {
        entity_key(row): row for row in company_rows
    }
    anchors: list[dict[str, Any]] = []
    for row in manual_source_rows:
        if fiscal_year and row.get("fiscal_year") not in {"", fiscal_year}:
            continue
        ticker = row.get("ticker", "")
        company = company_by_entity.get(entity_key(row), {})
        revenue_value = parse_revenue_amount(row.get("reported_revenue_value", ""))
        revenue_percent = parse_percent(row.get("reported_revenue_percent", ""))
        anchor_class, classification_status = classify_revenue_anchor(row)
        base = row.get("confidence_override", "")
        confidence_base = base if base else ("0.80" if revenue_value is not None else "0.35")
        anchors.append(
            {
                "universe_row_id": row.get("universe_row_id") or company.get("universe_row_id", ""),
                "source_row_number": row.get("source_row_number") or company.get("source_row_number", ""),
                "ticker": ticker,
                "company_name": row.get("company_name") or company.get("company_name", ""),
                "cik": row.get("cik") or company.get("cik", ""),
                "fiscal_year": row.get("fiscal_year") or fiscal_year,
                "fiscal_quarter": row.get("fiscal_quarter", ""),
                "reported_revenue_name": clean_source_name(row.get("reported_revenue_name", "")),
                "reported_revenue_value": "" if revenue_value is None else f"{revenue_value:.2f}",
                "reported_revenue_percent": "" if revenue_percent is None else f"{revenue_percent:.4f}",
                "currency": row.get("currency", "USD") or "USD",
                "period_type": row.get("period_type", "annual") or "annual",
                "source_type": row.get("source_type", ""),
                "source_name": row.get("source_name", ""),
                "source_url": row.get("source_url", ""),
                "xbrl_concept": row.get("xbrl_concept", ""),
                "xbrl_axis": row.get("xbrl_axis", ""),
                "xbrl_member": row.get("xbrl_member", ""),
                "revenue_anchor_class": anchor_class,
                "confidence_base": confidence_base,
                "manual_review_status": "review_recommended" if classification_status == "uncertain" else "",
                "anchor_classification_status": classification_status,
                "evidence_note": row.get("evidence_note", ""),
            }
        )
    return sorted(anchors, key=lambda item: (item["ticker"], item["reported_revenue_name"]))


def entity_key(row: dict[str, str]) -> str:
    return row.get("universe_row_id") or f"{row.get('ticker', '')}:{row.get('cik', '')}:{row.get('fiscal_year', '')}"
