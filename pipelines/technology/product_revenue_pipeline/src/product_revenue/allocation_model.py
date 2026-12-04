from __future__ import annotations

from collections import defaultdict
from typing import Any

from .utils import group_by, normalize_name, safe_float


OUTPUT_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "subsector_code",
    "subsector",
    "fiscal_year",
    "fiscal_quarter",
    "currency",
    "total_revenue",
    "reported_segment",
    "reported_segment_revenue",
    "product_category",
    "product_family",
    "product_name",
    "estimated_product_revenue_low",
    "estimated_product_revenue_mid",
    "estimated_product_revenue_high",
    "revenue_percent_low",
    "revenue_percent_mid",
    "revenue_percent_high",
    "method",
    "direct_or_estimated",
    "source_1_name",
    "source_1_type",
    "source_1_note",
    "source_2_name",
    "source_2_type",
    "source_2_note",
    "source_3_name",
    "source_3_type",
    "source_3_note",
    "evidence_count",
    "evidence_strength_score",
    "confidence_score",
    "confidence_label",
    "manual_review_status",
    "validation_status",
    "validation_notes",
    "anchor_classification_status",
]


def generate_product_revenue_estimates(
    company_rows: list[dict[str, str]],
    product_catalog_rows: list[dict[str, Any]],
    revenue_anchor_rows: list[dict[str, Any]],
    fiscal_year: str,
) -> list[dict[str, Any]]:
    company_by_entity = {entity_key(row): row for row in company_rows}
    anchors_by_entity_segment: dict[tuple[str, str], dict[str, Any]] = {}
    total_by_entity: dict[str, float] = {}

    for anchor in revenue_anchor_rows:
        entity = entity_key(anchor)
        amount = safe_float(anchor.get("reported_revenue_value"))
        if amount is None:
            continue
        if anchor.get("revenue_anchor_class") == "total_revenue":
            total_by_entity[entity] = amount
        else:
            key = (entity, normalize_name(anchor.get("reported_revenue_name", "")))
            current = anchors_by_entity_segment.get(key)
            current_amount = safe_float(current.get("reported_revenue_value")) if current else None
            if current is None or amount > (current_amount or 0.0):
                anchors_by_entity_segment[key] = anchor

    if not total_by_entity:
        totals: dict[str, float] = defaultdict(float)
        for anchor in revenue_anchor_rows:
            entity = entity_key(anchor)
            amount = safe_float(anchor.get("reported_revenue_value"))
            if amount is not None and anchor.get("revenue_anchor_class") != "total_revenue":
                totals[entity] += amount
        total_by_entity = dict(totals)

    products_by_segment = group_by(product_catalog_rows, "universe_row_id", "reported_segment_guess")
    results: list[dict[str, Any]] = []
    for product in product_catalog_rows:
        entity = entity_key(product)
        company = company_by_entity.get(entity, {})
        segment_name = product.get("reported_segment_guess", "")
        anchor = anchors_by_entity_segment.get((entity, normalize_name(segment_name)))
        total_revenue = total_by_entity.get(entity)
        segment_products = products_by_segment.get((product.get("universe_row_id", ""), segment_name), [product])

        if anchor and safe_float(anchor.get("reported_revenue_value")) is not None:
            result = allocate_from_anchor(product, anchor, segment_products, total_revenue)
        else:
            result = textual_prior_row(product, company, fiscal_year, total_revenue)
        results.append(result)
    return sorted(results, key=lambda row: (row["universe_row_id"], row["ticker"], row["reported_segment"], row["product_name"]))


def allocate_from_anchor(
    product: dict[str, Any],
    anchor: dict[str, Any],
    segment_products: list[dict[str, Any]],
    total_revenue: float | None,
) -> dict[str, Any]:
    amount = safe_float(anchor.get("reported_revenue_value")) or 0.0
    score_sum = sum(float(row.get("evidence_strength_score") or 0.3) for row in segment_products) or 1.0
    product_weight = float(product.get("evidence_strength_score") or 0.3) / score_sum
    single_product = len(segment_products) == 1
    direct_match = normalize_name(anchor.get("reported_revenue_name", "")) == normalize_name(product.get("product_name", ""))
    product_or_service_anchor = anchor.get("revenue_anchor_class") == "product_or_service_revenue"

    if direct_match or (product_or_service_anchor and single_product and float(product.get("evidence_strength_score") or 0) >= 0.8):
        mid = amount
        low = amount
        high = amount
        method = "direct_reported"
        direct_or_estimated = "direct"
        manual_review_status = "no_review_needed"
    else:
        mid = amount * product_weight
        low = mid * 0.75
        high = mid * 1.25
        method = "official_segment_allocated"
        direct_or_estimated = "estimated"
        manual_review_status = "review_recommended" if single_product else "no_review_needed"

    return base_output_row(
        product=product,
        fiscal_year=str(anchor.get("fiscal_year", "")),
        currency=anchor.get("currency", "USD"),
        total_revenue=total_revenue,
        reported_segment=anchor.get("reported_revenue_name", ""),
        reported_segment_revenue=amount,
        low=low,
        mid=mid,
        high=high,
        method=method,
        direct_or_estimated=direct_or_estimated,
        manual_review_status=manual_review_status,
        validation_status="pending",
        validation_notes="",
        anchor=anchor,
    )


def textual_prior_row(
    product: dict[str, Any],
    company: dict[str, str],
    fiscal_year: str,
    total_revenue: float | None,
) -> dict[str, Any]:
    return base_output_row(
        product=product,
        fiscal_year=fiscal_year,
        currency="USD",
        total_revenue=total_revenue,
        reported_segment=product.get("reported_segment_guess", ""),
        reported_segment_revenue=None,
        low=None,
        mid=None,
        high=None,
        method="textual_prior_only",
        direct_or_estimated="estimated",
        manual_review_status="needs_more_research",
        validation_status="pending",
        validation_notes="Only textual product evidence exists; no numeric estimate created.",
        anchor={},
    )


def base_output_row(
    product: dict[str, Any],
    fiscal_year: str,
    currency: str,
    total_revenue: float | None,
    reported_segment: str,
    reported_segment_revenue: float | None,
    low: float | None,
    mid: float | None,
    high: float | None,
    method: str,
    direct_or_estimated: str,
    manual_review_status: str,
    validation_status: str,
    validation_notes: str,
    anchor: dict[str, Any],
) -> dict[str, Any]:
    revenue_percent_mid = (mid / total_revenue * 100.0) if mid is not None and total_revenue else None
    revenue_percent_low = (low / total_revenue * 100.0) if low is not None and total_revenue else None
    revenue_percent_high = (high / total_revenue * 100.0) if high is not None and total_revenue else None
    return {
        "universe_row_id": product.get("universe_row_id", ""),
        "source_row_number": product.get("source_row_number", ""),
        "ticker": product.get("ticker", ""),
        "company_name": product.get("company_name", ""),
        "subsector_code": product.get("subsector_code", ""),
        "subsector": product.get("subsector", ""),
        "fiscal_year": fiscal_year,
        "fiscal_quarter": "",
        "currency": currency or "USD",
        "total_revenue": format_amount(total_revenue),
        "reported_segment": reported_segment,
        "reported_segment_revenue": format_amount(reported_segment_revenue),
        "product_category": product.get("product_category", ""),
        "product_family": product.get("product_family", ""),
        "product_name": product.get("product_name", ""),
        "estimated_product_revenue_low": format_amount(low),
        "estimated_product_revenue_mid": format_amount(mid),
        "estimated_product_revenue_high": format_amount(high),
        "revenue_percent_low": format_percent(revenue_percent_low),
        "revenue_percent_mid": format_percent(revenue_percent_mid),
        "revenue_percent_high": format_percent(revenue_percent_high),
        "method": method,
        "direct_or_estimated": direct_or_estimated,
        "source_1_name": product.get("source_1_name") or anchor.get("source_name", ""),
        "source_1_type": product.get("source_1_type") or anchor.get("source_type", ""),
        "source_1_note": product.get("source_1_note") or anchor.get("evidence_note", ""),
        "source_2_name": product.get("source_2_name", ""),
        "source_2_type": product.get("source_2_type", ""),
        "source_2_note": product.get("source_2_note", ""),
        "source_3_name": product.get("source_3_name", ""),
        "source_3_type": product.get("source_3_type", ""),
        "source_3_note": product.get("source_3_note", ""),
        "evidence_count": product.get("evidence_count", 0),
        "evidence_strength_score": product.get("evidence_strength_score", 0),
        "confidence_score": "",
        "confidence_label": "",
        "manual_review_status": manual_review_status,
        "validation_status": validation_status,
        "validation_notes": validation_notes,
        "anchor_classification_status": anchor.get("anchor_classification_status", ""),
    }


def format_amount(value: float | None) -> str:
    return "" if value is None else f"{value:.2f}"


def format_percent(value: float | None) -> str:
    return "" if value is None else f"{value:.4f}"


def entity_key(row: dict[str, Any]) -> str:
    return str(row.get("universe_row_id") or row.get("ticker") or "")
