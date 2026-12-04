"""Build revenue-source and important-product context for Semiconductor companies."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any

try:
    import pandas as pd
except ImportError:  # pragma: no cover - handled at runtime with a clear message.
    pd = None

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_source_backed_full import (
    FULL_OUTPUT_PATH,
    LANE_EVIDENCE_TERMS,
    anchor_phrase,
    load_filing_text,
    select_primary_filing,
    short_snippet,
    stable_id,
)
from build_semiconductor_source_backed_pilot import PILOT_OUTPUT_PATH
from build_semiconductor_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    REVIEW_DIR,
    SEC_FILING_INVENTORY_PATH,
    SEMICONDUCTOR_DIR,
)
from icb_technology_taxonomy import BASE_DIR

OUTPUTS_DIR = SEMICONDUCTOR_DIR / "outputs"
REVENUE_PRODUCT_MAP_JSON_PATH = OUTPUTS_DIR / "revenue_product_map.json"
REVENUE_PRODUCT_MAP_CSV_PATH = OUTPUTS_DIR / "revenue_product_map.csv"
REVENUE_PRODUCT_REVIEW_PATH = REVIEW_DIR / "revenue_product_map_review_queue.json"
REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVIEW_DIR / "revenue_product_manual_overrides.json"

PILOT_SEGMENT_PRODUCT_OVERRIDES = {
    "NVDA": {
        "Compute & Networking": [
            "Data Center accelerated computing and networking platforms",
            "Automotive platforms and autonomous vehicle software",
        ],
        "Graphics": [
            "GeForce and RTX graphics GPUs",
        ],
    },
    "AMD": {
        "Data Center": [
            "AMD EPYC server CPUs and Instinct AI accelerators",
        ],
        "Client and Gaming": [
            "Ryzen client CPUs/APUs and Radeon GPUs",
        ],
        "Embedded": [
            "Embedded FPGAs, adaptive SoCs and SOMs",
        ],
    },
    "INTC": {
        "Client Computing Group": [
            "CPUs and related processor products",
        ],
        "Intel Products": [
            "CPUs and related processor products",
            "Data Center and AI compute products",
        ],
        "Intel Foundry": [
            "Intel Foundry manufacturing and advanced packaging",
        ],
    },
    "AVGO": {
        "Semiconductor solutions": [
            "Custom AI accelerators and custom silicon",
            "Ethernet switching, routing, NICs and PHYs",
            "RF front-end modules and wireless connectivity chips",
        ],
        "Infrastructure software": [
            "Private cloud and enterprise infrastructure software",
        ],
    },
    "TSM": {
        "High Performance Computing platform": [
            "Wafer fabrication and foundry services",
            "TSMC 3DFabric advanced silicon stacking and packaging",
        ],
        "Smartphone platform": [
            "Wafer fabrication and foundry services",
        ],
        "Foundry and wafer fabrication": [
            "Wafer fabrication and foundry services",
            "TSMC 3DFabric advanced silicon stacking and packaging",
            "Technology platforms and design enablement",
        ],
    },
}

SOURCE_TABLE_PATTERN = re.compile(
    r"end market|end-market|end-markets|end product|market represented|% of (?:ti )?revenue|"
    r"percentage of (?:total )?revenue|revenue by|revenues by|net sales by|net revenue by|"
    r"net system sales|net service and field option sales|"
    r"disaggregated revenue|product category|segment revenue|reportable segment|"
    r"revenues.*(?:handsets|automotive|iot|products|services|licensing)|"
    r"revenue.*(?:products|services|markets|segments)",
    re.IGNORECASE,
)

SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"industrial|automotive|consumer|communications|computing|data center|enterprise|handsets|iot|"
    r"licensing|analog|embedded|memory|products|services|software|systems|equipment|royalty|subscription|"
    r"semiconductor|foundry|wafer|networking|storage",
    re.IGNORECASE,
)

BAD_LABEL_PATTERN = re.compile(
    r"^(?:"
    r"revenue|revenues|net revenue|net sales|total|total revenue|total revenues|total net sales|net sales by region|"
    r"cost of revenue|gross profit|operating profit|operating income|income before income taxes|"
    r"net income|basic|diluted|ebt|selling|research|tax|assets|liabilities|cash|"
    r"item \d|number of shares|proceeds from|free cash flow|operating cash flow|"
    r"percentage of|percent of|year ended|for the year|market|sector|applications|change|gain on|purchases|"
    r"restructuring|impairment|increase|decrease|fiscal year"
    r")",
    re.IGNORECASE,
)

BAD_LABEL_ANYWHERE_PATTERN = re.compile(
    r"cost|gross|profit|income|interest|expense|tax|margin|cash|asset|liabilit|share|"
    r"proceeds|free cash flow|operating cash flow|loss|debt|inventory|inventories|capital|paid-in|deferred|"
    r"accounts|goodwill|ebitda|balance|beginning|hedge|payable|receivable|depreciation|amortization|"
    r"current portion|non-current portion|deferred contract acquisition|deferred cost|"
    r"dividend|warrant|derivative|consideration|fair value|research|r&d|"
    r"sales and marketing|selling and marketing|general and administrative|operating expenses?|"
    r"administrative|facilit(?:y|ies)|appendix|contact information|"
    r"employee engagement|employee|payroll|fte|remuneration|circular economy|emission|energy|water|waste|"
    r"restructuring|impairment|increase|decrease|direct customers|customers|foreign|international|other segment items|"
    r"inter-group|"
    r"as a percentage of total",
    re.IGNORECASE,
)

GEOGRAPHIC_LABELS = {
    "asia",
    "europe",
    "americas",
    "america",
    "united states",
    "china",
    "taiwan",
    "japan",
    "korea",
    "malaysia",
    "singapore",
    "germany",
    "netherlands",
    "united kingdom",
    "southeast asia",
    "north america",
    "international",
    "other countries",
    "asia pacific",
    "asia pacific other than taiwan",
    "other americas",
    "emea",
    "domestic/u.s.",
    "domestic",
    "foreign/international",
    "other asia",
    "greater china",
    "vietnam",
}

LOCATION_PATTERN = re.compile(
    r"new york|korea|philippines|california|taiwan|oregon|arizona|malaysia|czech|japan|china|"
    r"singapore|germany|netherlands|israel|india|france|italy|ireland|texas|colorado|utah|pennsylvania|vietnam|"
    r"new hampshire|hudson",
    re.IGNORECASE,
)

CSV_FIELDS = [
    "ticker",
    "company_name",
    "revenue_context_status",
    "source_count",
    "top_revenue_sources",
    "source_1_name",
    "source_1_revenue",
    "source_1_percent",
    "source_1_products",
    "source_2_name",
    "source_2_revenue",
    "source_2_percent",
    "source_2_products",
    "source_3_name",
    "source_3_revenue",
    "source_3_percent",
    "source_3_products",
    "review_priority",
    "review_reason",
]


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important products."""
    if pd is None:
        raise RuntimeError("pandas is required to parse filing HTML tables for revenue/product mapping.")

    full = load_json(FULL_OUTPUT_PATH)
    pilot = load_json(PILOT_OUTPUT_PATH) if PILOT_OUTPUT_PATH.exists() else {}
    sec_inventory = load_json(SEC_FILING_INVENTORY_PATH)
    sec_records = {
        record["ticker"].upper(): record
        for record in sec_inventory.get("companies", [])
        if record.get("ticker")
    }
    products_by_company = {
        product["company_id"]: product
        for product in full.get("products", [])
    }
    pilot_contexts = build_pilot_contexts(pilot)
    manual_overrides = load_manual_overrides()

    company_records = []
    review_items = []
    for profile in full.get("company_profiles", []):
        product = products_by_company[profile["company_id"]]
        ticker = profile["ticker"].upper()
        sec_record = sec_records.get(ticker)
        filing = select_primary_filing(sec_record)
        filing_text = load_filing_text(filing) if filing else ""

        if ticker in pilot_contexts:
            company_record = build_company_record_from_pilot(profile, product, filing, pilot_contexts[ticker])
        else:
            company_record = build_company_record_from_filing(profile, product, filing, filing_text)
        company_record = apply_manual_override(company_record, manual_overrides.get(ticker))

        company_records.append(company_record)
        if company_record["review_priority"] != "none":
            review_items.append(build_review_item(company_record))

    payload = {
        "map_id": "semiconductor_revenue_product_map_v1",
        "status": "generated_for_review",
        "source_policy": (
            "Prefer source-backed pilot segment revenue where curated. Otherwise parse cached official filing HTML "
            "tables for revenue, net-sales, end-market, product, or segment disclosures. If a company does not "
            "disclose usable source-level revenue, keep a low-confidence lane fallback instead of inventing revenue. "
            "If review/revenue_product_manual_overrides.json exists, analyst-filled revenue/product sources override "
            "the machine-generated record for that ticker."
        ),
        "company_count": len(company_records),
        "source_count": sum(len(record["top_revenue_sources"]) for record in company_records),
        "status_counts": count_values(company_records, "revenue_context_status"),
        "companies_with_numeric_revenue_sources": sum(
            1
            for record in company_records
            if any(source.get("revenue") is not None for source in record["top_revenue_sources"])
        ),
        "companies_with_percentage_revenue_sources": sum(
            1
            for record in company_records
            if any(source.get("revenue_percent") is not None for source in record["top_revenue_sources"])
        ),
        "companies_with_heuristic_fallback": sum(
            1 for record in company_records if record["revenue_context_status"] == "heuristic_lane_fallback"
        ),
        "companies_with_manual_overrides": sum(
            1 for record in company_records if record.get("manual_override_status") == "applied"
        ),
        "manual_override_decision_counts": count_values(
            [
                record
                for record in company_records
                if record.get("manual_override_status") == "applied"
            ],
            "manual_decision",
        ),
        "company_records": company_records,
    }

    write_json(REVENUE_PRODUCT_MAP_JSON_PATH, payload)
    write_csv(REVENUE_PRODUCT_MAP_CSV_PATH, [csv_row(record) for record in company_records], CSV_FIELDS)
    write_json(REVENUE_PRODUCT_REVIEW_PATH, {"review_count": len(review_items), "items": review_items})
    write_augmented_app_payload(payload, review_items)
    return payload


def load_manual_overrides() -> dict[str, dict[str, Any]]:
    """Load analyst-filled revenue/product overrides when available."""
    if not REVENUE_MANUAL_OVERRIDES_JSON_PATH.exists():
        return {}
    payload = load_json(REVENUE_MANUAL_OVERRIDES_JSON_PATH)
    return {
        record["ticker"].upper(): record
        for record in payload.get("records", [])
        if record.get("ticker")
    }


def apply_manual_override(
    company_record: dict[str, Any],
    override: dict[str, Any] | None,
) -> dict[str, Any]:
    """Apply one manual override to an auto-generated company record."""
    if not override:
        company_record["manual_override_status"] = "not_applicable"
        return company_record

    decision = override.get("manual_decision", "")
    manual_sources = override.get("top_revenue_sources", [])
    record = dict(company_record)
    record["auto_revenue_context_status"] = company_record.get("revenue_context_status", "")
    record["auto_top_revenue_sources"] = company_record.get("top_revenue_sources", [])
    record["manual_override_status"] = "applied"
    record["manual_decision"] = decision
    record["manual_override_source_file"] = override.get("source_file", "")
    record["manual_override_source_sheet"] = override.get("source_sheet", "")
    record["manual_reviewer"] = override.get("reviewer", "")
    record["manual_reviewed_at"] = override.get("reviewed_at", "")
    record["manual_notes"] = override.get("notes", "")
    record["manual_source_urls"] = override.get("source_urls", "")

    if manual_sources:
        record["top_revenue_sources"] = [
            normalize_manual_source_for_map(
                source,
                rank=index + 1,
                product_lane=record.get("product_lane", ""),
                product_lane_label=record.get("product_lane_label", ""),
            )
            for index, source in enumerate(manual_sources[:3])
        ]

    if decision == "replace":
        record["revenue_context_status"] = "manual_override_replace"
        record["review_priority"] = "none"
        record["review_reason"] = ""
    elif decision == "keep_current":
        record["revenue_context_status"] = "manual_review_keep_current"
        record["review_priority"] = "none"
        record["review_reason"] = ""
    elif decision == "needs_more_research":
        record["revenue_context_status"] = "manual_needs_more_research"
        record["review_priority"] = "medium"
        record["review_reason"] = "Manual review marked this revenue/product mapping as needing more research."
    else:
        record["revenue_context_status"] = "manual_override_unrecognized_decision"
        record["review_priority"] = "medium"
        record["review_reason"] = f"Manual override has unrecognized decision: {decision}."
    return record


def normalize_manual_source_for_map(
    source: dict[str, Any],
    *,
    rank: int,
    product_lane: str,
    product_lane_label: str,
) -> dict[str, Any]:
    """Normalize an override source for the revenue/product map."""
    normalized = dict(source)
    normalized["rank"] = rank
    normalized["extraction_method"] = source.get("extraction_method", "manual_revenue_product_override")
    normalized["confidence"] = source.get("confidence", "manual_reviewed")
    normalized["revenue_known"] = source.get("revenue") is not None or source.get("revenue_percent") is not None
    normalized["important_products"] = source.get("important_products", [])
    normalized["important_product_records"] = [
        align_product_record_to_company_lane(
            record,
            product_lane=product_lane,
            product_lane_label=product_lane_label,
        )
        for record in source.get("important_product_records", [])
    ]
    normalized["evidence"] = source.get("evidence", [])
    normalized["review_note"] = source.get("review_note", "Manual revenue/product override from analyst-filled workbook.")
    return normalized


def align_product_record_to_company_lane(
    product_record: dict[str, Any],
    *,
    product_lane: str,
    product_lane_label: str,
) -> dict[str, Any]:
    """Keep older manual product records aligned with the current company lane."""
    aligned = dict(product_record)
    if product_lane:
        aligned["product_lane"] = product_lane
    if product_lane_label:
        aligned["product_lane_label"] = product_lane_label
    return aligned


def build_pilot_contexts(pilot: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Build source-backed revenue contexts from the curated pilot."""
    products_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for product in pilot.get("products", []):
        products_by_ticker.setdefault(product["ticker"].upper(), []).append(product)

    contexts: dict[str, list[dict[str, Any]]] = {}
    for segment in pilot.get("segments", []):
        ticker = segment["ticker"].upper()
        product_names = PILOT_SEGMENT_PRODUCT_OVERRIDES.get(ticker, {}).get(segment["segment_name"], [])
        products = [
            product
            for product in products_by_ticker.get(ticker, [])
            if not product_names or product["product_name"] in product_names
        ]
        contexts.setdefault(ticker, []).append(
            {
                "source_name": segment["segment_name"],
                "revenue": segment.get("revenue"),
                "revenue_currency": segment.get("revenue_currency", ""),
                "revenue_unit": segment.get("revenue_unit", ""),
                "revenue_percent": None,
                "revenue_known": segment.get("revenue") is not None,
                "extraction_method": "curated_source_backed_pilot",
                "confidence": "high" if segment.get("revenue") is not None else "medium",
                "evidence": segment.get("evidence", []),
                "important_product_records": [
                    pilot_product_record(product, segment["segment_name"])
                    for product in products[:5]
                ],
            }
        )

    for ticker, sources in contexts.items():
        contexts[ticker] = sorted(
            sources,
            key=lambda source: source.get("revenue") or -1,
            reverse=True,
        )[:3]
    return contexts


def build_company_record_from_pilot(
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    pilot_sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build one company record from curated pilot extraction."""
    sources = [
        normalize_source_record(source, profile, product, filing, rank=index + 1)
        for index, source in enumerate(pilot_sources[:3])
    ]
    return {
        "company_id": profile["company_id"],
        "ticker": profile["ticker"].upper(),
        "company_name": profile["company_name"],
        "comparison_scope": profile["comparison_scope"],
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "revenue_context_status": "pilot_exact",
        "annual_filing_source_id": filing.get("source_id", "") if filing else "",
        "annual_filing_form_type": filing.get("form_type", "") if filing else "",
        "annual_filing_date": filing.get("filing_date", "") if filing else "",
        "top_revenue_sources": sources,
        "review_priority": "none",
        "review_reason": "",
    }


def build_company_record_from_filing(
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Build one company record by parsing filing tables and falling back to lane context."""
    candidates = extract_revenue_candidates(profile, filing)
    if candidates:
        sources = [
            candidate_to_source_record(candidate, profile, product, filing, filing_text, rank=index + 1)
            for index, candidate in enumerate(candidates[:3])
        ]
        status = "source_backed_table_extraction"
        review_priority = "medium" if len(sources) < 2 else "low"
        review_reason = "" if len(sources) >= 2 else "Only one usable revenue-source row was extracted from filing tables."
    else:
        sources = [fallback_source_record(profile, product, filing, filing_text)]
        status = "heuristic_lane_fallback"
        review_priority = "medium"
        review_reason = "No usable revenue-source table was extracted; source uses product-lane fallback and needs later revenue parsing."

    return {
        "company_id": profile["company_id"],
        "ticker": profile["ticker"].upper(),
        "company_name": profile["company_name"],
        "comparison_scope": profile["comparison_scope"],
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "revenue_context_status": status,
        "annual_filing_source_id": filing.get("source_id", "") if filing else "",
        "annual_filing_form_type": filing.get("form_type", "") if filing else "",
        "annual_filing_date": filing.get("filing_date", "") if filing else "",
        "top_revenue_sources": sources,
        "review_priority": review_priority,
        "review_reason": review_reason,
    }


def extract_revenue_candidates(profile: dict[str, Any], filing: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Extract ranked revenue-source rows from filing HTML tables."""
    if not filing or not filing.get("local_raw_path"):
        return []
    raw_path = BASE_DIR / filing["local_raw_path"]
    if not raw_path.exists():
        return []

    candidates: list[dict[str, Any]] = []
    try:
        tables = pd.read_html(raw_path)
    except (ValueError, ImportError):
        return []

    for table_index, table in enumerate(tables):
        table_text = normalize_text(" ".join(clean_cell(value) for value in table.astype(object).values.flatten()))
        if not is_revenue_source_table(table_text):
            continue
        candidates.extend(extract_market_percent_pairs(table, table_index, table_text))
        candidates.extend(extract_table_rows(table, table_index, table_text))

    return rank_and_dedupe_candidates(candidates, profile)


def is_revenue_source_table(table_text: str) -> bool:
    """Return whether a table is likely about revenue sources instead of generic financial statements."""
    if SOURCE_TABLE_PATTERN.search(table_text):
        return True
    if re.search(r"revenue|revenues|net sales", table_text, re.I) and SOURCE_LABEL_HINT_PATTERN.search(table_text):
        noisy_terms = len(
            re.findall(
                r"cash|asset|liabilit|income|profit|expense|tax|cost|goodwill|accounts|depreciation|"
                r"amortization|share|stock|balance|equity",
                table_text,
                re.I,
            )
        )
        return noisy_terms < 4
    return False


def extract_market_percent_pairs(table: Any, table_index: int, table_text: str) -> list[dict[str, Any]]:
    """Handle market tables where market name and revenue percent are split across adjacent rows."""
    candidates = []
    pending_market = ""
    pending_description_parts: list[str] = []
    for _, row in table.iterrows():
        values = [clean_cell(value) for value in row.values]
        texts = text_cells(values)
        if not texts:
            continue
        percent = percent_of_revenue(values)
        first_text = texts[0]
        if percent is None and valid_source_label(first_text):
            if pending_market and pending_description_parts:
                pending_description_parts.append(first_text)
            else:
                pending_market = first_text
                pending_description_parts = texts[1:]
            continue
        if percent is not None and pending_market:
            description = " | ".join(unique_values(pending_description_parts + texts[1:]))
            candidates.append(
                {
                    "source_name": clean_source_name(pending_market),
                    "revenue": None,
                    "revenue_percent": percent,
                    "revenue_currency": "",
                    "revenue_unit": "percent_of_revenue",
                    "row_text": " ".join(values),
                    "description": description,
                    "table_index": table_index,
                    "table_context": table_text[:500],
                    "extraction_method": "html_market_percent_table",
                    "score": 9,
                }
            )
            pending_market = ""
            pending_description_parts = []
    return candidates


def extract_table_rows(table: Any, table_index: int, table_text: str) -> list[dict[str, Any]]:
    """Extract normal rows with a label and amount or percent."""
    candidates = []
    for _, row in table.iterrows():
        values = [clean_cell(value) for value in row.values]
        texts = text_cells(values)
        if not texts:
            continue
        label = clean_source_name(texts[0])
        if not valid_source_label(label):
            continue
        revenue = first_amount(values, table_text)
        percent = first_percent(values)
        row_text = " ".join(values)
        if percent is not None and not is_revenue_share_percent_context(row_text, table_text):
            percent = None
        if revenue is None and percent is None:
            continue
        if percent is not None and percent > 100:
            percent = None
        if revenue is None and percent is None:
            continue

        currency = detect_currency(values, table_text)
        unit = detect_revenue_unit(table_text, percent_only=revenue is None and percent is not None)
        candidates.append(
            {
                "source_name": label,
                "revenue": revenue,
                "revenue_percent": percent,
                "revenue_currency": currency,
                "revenue_unit": unit,
                "row_text": row_text,
                "description": texts[1] if len(texts) > 1 and valid_description(texts[1]) else "",
                "table_index": table_index,
                "table_context": table_text[:500],
                "extraction_method": "html_revenue_table_row",
                "score": candidate_score(label, revenue, percent, table_text),
            }
        )
    return candidates


def rank_and_dedupe_candidates(candidates: list[dict[str, Any]], profile: dict[str, Any]) -> list[dict[str, Any]]:
    """Rank source rows and keep the best row per source name."""
    by_name: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        label = candidate["source_name"]
        normalized = normalize_label(label)
        if not normalized or normalized in GEOGRAPHIC_LABELS:
            continue
        if normalized == normalize_label(profile["company_name"]):
            continue
        if candidate["score"] < 4:
            continue
        existing = by_name.get(normalized)
        if not existing or candidate_sort_key(candidate) > candidate_sort_key(existing):
            by_name[normalized] = candidate

    ranked = sorted(by_name.values(), key=candidate_sort_key, reverse=True)
    return ranked[:6]


def candidate_sort_key(candidate: dict[str, Any]) -> tuple[float, float, float]:
    """Sort candidates by quality, then source importance."""
    revenue = candidate.get("revenue")
    percent = candidate.get("revenue_percent")
    return (
        float(candidate.get("score", 0)),
        float(revenue or 0),
        float(percent or 0),
    )


def candidate_score(label: str, revenue: float | None, percent: float | None, table_text: str) -> int:
    """Score whether a row looks like a product/segment revenue source."""
    normalized = normalize_label(label)
    if BAD_LABEL_ANYWHERE_PATTERN.search(normalized):
        return -10
    score = 0
    if revenue is not None:
        score += 3
    if percent is not None:
        score += 3
    if re.search(r"end market|market represented|product|segment|reportable|net sales|revenue", table_text, re.I):
        score += 3
    if re.search(r"geographic|region|country", table_text, re.I) or normalized in GEOGRAPHIC_LABELS:
        score -= 4
    if re.search(r"cash|asset|liabilit|share|property|facility|lease|executive|compensation", normalized, re.I):
        score -= 5
    if re.search(r"industrial|automotive|consumer|communications|computing|data|handsets|licensing|analog|embedded|memory", normalized, re.I):
        score += 1
    return score


def candidate_to_source_record(
    candidate: dict[str, Any],
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
    *,
    rank: int,
) -> dict[str, Any]:
    """Convert an extracted table candidate into a normalized revenue-source record."""
    evidence = candidate_evidence(candidate, filing, filing_text)
    product_record = derived_product_record(profile, product, candidate, evidence)
    confidence = "high" if candidate.get("revenue") is not None or candidate.get("revenue_percent") is not None else "medium"
    return {
        "rank": rank,
        "source_name": candidate["source_name"],
        "revenue": candidate.get("revenue"),
        "revenue_currency": candidate.get("revenue_currency", ""),
        "revenue_unit": candidate.get("revenue_unit", ""),
        "revenue_percent": candidate.get("revenue_percent"),
        "revenue_known": candidate.get("revenue") is not None or candidate.get("revenue_percent") is not None,
        "revenue_display": revenue_display(candidate),
        "extraction_method": candidate.get("extraction_method", ""),
        "confidence": confidence,
        "important_products": [product_record["product_name"]],
        "important_product_records": [product_record],
        "evidence": [evidence] if evidence else [],
        "review_note": (
            "Revenue source was extracted from a filing table. Product mapping is derived from source row context "
            "and the existing semiconductor product lane."
        ),
    }


def fallback_source_record(
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Build a conservative fallback when no revenue table is usable."""
    evidence = fallback_evidence(product, filing, filing_text)
    source_name = product["product_lane_label"]
    candidate = {
        "source_name": source_name,
        "description": product.get("description", ""),
        "row_text": evidence.get("snippet", ""),
    }
    product_record = derived_product_record(profile, product, candidate, evidence)
    return {
        "rank": 1,
        "source_name": source_name,
        "revenue": None,
        "revenue_currency": "",
        "revenue_unit": "",
        "revenue_percent": None,
        "revenue_known": False,
        "revenue_display": "",
        "extraction_method": "heuristic_lane_fallback",
        "confidence": "low",
        "important_products": [product_record["product_name"]],
        "important_product_records": [product_record],
        "evidence": [evidence] if evidence else [],
        "review_note": "No source-level revenue table was extracted; this is a product-lane fallback for search continuity.",
    }


def normalize_source_record(
    source: dict[str, Any],
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    *,
    rank: int,
) -> dict[str, Any]:
    """Normalize a pilot source into the shared revenue-source schema."""
    important_product_records = source.get("important_product_records", [])
    if not important_product_records:
        candidate = {"source_name": source["source_name"], "description": "", "row_text": ""}
        evidence = source.get("evidence", [{}])[0] if source.get("evidence") else {}
        important_product_records = [derived_product_record(profile, product, candidate, evidence)]
    important_products = [item["product_name"] for item in important_product_records]
    normalized = {
        "rank": rank,
        "source_name": source["source_name"],
        "revenue": source.get("revenue"),
        "revenue_currency": source.get("revenue_currency", ""),
        "revenue_unit": source.get("revenue_unit", ""),
        "revenue_percent": source.get("revenue_percent"),
        "revenue_known": source.get("revenue_known", False),
        "revenue_display": revenue_display(source),
        "extraction_method": source.get("extraction_method", ""),
        "confidence": source.get("confidence", "medium"),
        "important_products": important_products,
        "important_product_records": important_product_records,
        "evidence": source.get("evidence", []),
        "review_note": "Curated source-backed pilot revenue source.",
    }
    if filing and not normalized["evidence"]:
        normalized["evidence"] = []
    return normalized


def pilot_product_record(product: dict[str, Any], source_name: str) -> dict[str, Any]:
    """Build a product object from a curated pilot product."""
    evidence = product.get("evidence", [{}])[0] if product.get("evidence") else {}
    return {
        "product_id": product["product_id"],
        "product_name": product["product_name"],
        "product_description": (
            f"{product['product_name']} is mapped to the {source_name} revenue source. "
            f"{evidence.get('snippet', '')}"
        ).strip(),
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "matched_terms": product.get("technology_tags", [])[:6],
        "evidence": [evidence] if evidence else [],
    }


def derived_product_record(
    profile: dict[str, Any],
    product: dict[str, Any],
    candidate: dict[str, Any],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Build one important-product record under a revenue source."""
    source_name = candidate["source_name"]
    product_name = f"{source_name} {product['product_family']} offerings"
    description_parts = [
        f"{source_name} is mapped as a revenue source or business line for {profile['company_name']}.",
        f"The pipeline maps it to {product['product_lane_label']}.",
    ]
    if candidate.get("description"):
        description_parts.append(f"Source context: {candidate['description']}.")
    elif evidence.get("snippet"):
        description_parts.append(f"Evidence context: {trim_words(evidence['snippet'], 28)}")
    return {
        "product_id": stable_id(profile["ticker"], source_name, product["product_lane"]),
        "product_name": product_name,
        "product_description": " ".join(description_parts),
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "matched_terms": matched_product_terms(product, candidate.get("row_text", "") + " " + candidate.get("description", "")),
        "evidence": [evidence] if evidence else [],
    }


def candidate_evidence(
    candidate: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Build evidence for an extracted table row."""
    if not filing:
        return {}
    source_name = candidate["source_name"]
    index = case_insensitive_find(filing_text, source_name)
    if index == -1:
        description = candidate.get("description", "")
        index = case_insensitive_find(filing_text, description[:60]) if description else -1
    if index == -1:
        index = 0
    return {
        "source_id": filing["source_id"],
        "local_text_path": filing["local_text_path"],
        "evidence_role": "revenue_source_table_row",
        "matched_term": source_name,
        "matched_anchor": anchor_phrase(filing_text, index) if filing_text else source_name,
        "match_level": candidate.get("extraction_method", "html_revenue_table_row"),
        "snippet": candidate.get("row_text", "")[:600] or short_snippet(filing_text, index),
    }


def fallback_evidence(
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Use existing product evidence as fallback evidence."""
    if product.get("evidence"):
        evidence = dict(product["evidence"][0])
        evidence["evidence_role"] = "revenue_source_lane_fallback"
        return evidence
    if not filing:
        return {}
    index = 0
    return {
        "source_id": filing["source_id"],
        "local_text_path": filing["local_text_path"],
        "evidence_role": "revenue_source_lane_fallback",
        "matched_term": product["product_lane_label"],
        "matched_anchor": anchor_phrase(filing_text, index) if filing_text else "",
        "match_level": "heuristic_lane_fallback",
        "snippet": short_snippet(filing_text, index) if filing_text else "",
    }


def matched_product_terms(product: dict[str, Any], context: str) -> list[str]:
    """Return matched product terms from source row context and lane metadata."""
    terms = []
    context_lower = context.lower()
    for term in LANE_EVIDENCE_TERMS.get(product["product_lane"], []):
        if term.lower() in context_lower:
            terms.append(term)
    terms.extend(product.get("technology_tags", [])[:4])
    return unique_values(terms)[:8]


def revenue_display(source: dict[str, Any]) -> str:
    """Render revenue or revenue percent compactly."""
    revenue = source.get("revenue")
    if revenue is not None:
        currency = source.get("revenue_currency", "")
        unit = source.get("revenue_unit", "")
        value = f"{revenue:,.0f}" if isinstance(revenue, (int, float)) else str(revenue)
        return " ".join(part for part in [currency, value, unit] if part).strip()
    percent = source.get("revenue_percent")
    if percent is not None:
        return f"{percent:g}% of revenue"
    return ""


def csv_row(record: dict[str, Any]) -> dict[str, str]:
    """Flatten one company record for CSV review."""
    sources = record["top_revenue_sources"]
    row = {
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "revenue_context_status": record["revenue_context_status"],
        "source_count": str(len(sources)),
        "top_revenue_sources": " ; ".join(source_summary(source) for source in sources),
        "review_priority": record["review_priority"],
        "review_reason": record["review_reason"],
    }
    for index in range(3):
        source = sources[index] if index < len(sources) else {}
        prefix = f"source_{index + 1}"
        row[f"{prefix}_name"] = source.get("source_name", "")
        row[f"{prefix}_revenue"] = source.get("revenue_display", "")
        row[f"{prefix}_percent"] = str(source.get("revenue_percent", "") or "")
        row[f"{prefix}_products"] = " | ".join(source.get("important_products", []))
    return row


def source_summary(source: dict[str, Any]) -> str:
    """Compact source summary for CSV."""
    display = source.get("revenue_display", "")
    suffix = f" ({display})" if display else ""
    return f"#{source['rank']} {source['source_name']}{suffix}"


def build_review_item(record: dict[str, Any]) -> dict[str, Any]:
    """Build review item for low-confidence revenue/product mappings."""
    return {
        "review_id": stable_id("review_revenue_product_map", record["ticker"]),
        "review_type": "revenue_product_map_review",
        "priority": record["review_priority"],
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "revenue_context_status": record["revenue_context_status"],
        "reason": record["review_reason"],
    }


def write_augmented_app_payload(payload: dict[str, Any], review_items: list[dict[str, Any]]) -> None:
    """Add revenue/product map summary to the app payload."""
    if not APP_PAYLOAD_PATH.exists():
        return
    app_payload = load_json(APP_PAYLOAD_PATH)
    app_payload["revenue_product_map"] = {
        "map_id": payload["map_id"],
        "summary": {
            "company_count": payload["company_count"],
            "source_count": payload["source_count"],
            "status_counts": payload["status_counts"],
            "companies_with_numeric_revenue_sources": payload["companies_with_numeric_revenue_sources"],
            "companies_with_percentage_revenue_sources": payload["companies_with_percentage_revenue_sources"],
            "companies_with_heuristic_fallback": payload["companies_with_heuristic_fallback"],
            "companies_with_manual_overrides": payload.get("companies_with_manual_overrides", 0),
            "manual_override_decision_counts": payload.get("manual_override_decision_counts", {}),
            "review_count": len(review_items),
        },
        "outputs": {
            "revenue_product_map": str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)),
            "revenue_product_map_csv": str(REVENUE_PRODUCT_MAP_CSV_PATH.relative_to(BASE_DIR)),
            "review_queue": str(REVENUE_PRODUCT_REVIEW_PATH.relative_to(BASE_DIR)),
        },
    }
    write_json(APP_PAYLOAD_PATH, app_payload)


def text_cells(values: list[str]) -> list[str]:
    """Return non-empty text cells in first-seen order."""
    texts = []
    for value in values:
        if not value or is_numeric_like(value):
            continue
        if value not in texts:
            texts.append(value)
    return texts


def first_amount(values: list[str], table_text: str) -> float | None:
    """Return first numeric amount in a table row."""
    amounts = []
    for value in values:
        clean = value.replace(",", "").replace("$", "").replace("€", "").strip()
        if re.fullmatch(r"\d{4}", clean) and 1900 <= int(clean) <= 2099:
            continue
        if re.fullmatch(r"\(?\d[\d,]{2,}(?:\.\d+)?\)?", clean):
            try:
                number = float(clean.replace("(", "-").replace(")", ""))
            except ValueError:
                continue
            if number >= 100:
                amounts.append(number)
    if not amounts:
        return None
    if re.search(r"2023.*2024.*2025|2024.*2025", table_text[:500]):
        return amounts[-1]
    return amounts[0]


def first_percent(values: list[str]) -> float | None:
    """Return first percentage value in a row."""
    for index, value in enumerate(values):
        match = re.fullmatch(r"(\d{1,3}(?:\.\d+)?)\s*%", value)
        if match:
            return float(match.group(1))
        if re.fullmatch(r"\d{1,3}(?:\.\d+)?", value):
            next_value = values[index + 1] if index + 1 < len(values) else ""
            if next_value == "%":
                return float(value)
    return percent_of_revenue(values)


def percent_of_revenue(values: list[str]) -> float | None:
    """Extract values like '(33% of revenue)'."""
    joined = " ".join(values)
    match = re.search(r"(\d{1,3}(?:\.\d+)?)\s*%\s+of\s+(?:total\s+)?(?:ti\s+)?revenue", joined, re.I)
    return float(match.group(1)) if match else None


def is_revenue_share_percent_context(row_text: str, table_text: str) -> bool:
    """Return whether a percent is explicitly a revenue/net-sales share."""
    context = f"{row_text} {table_text[:700]}"
    return bool(
        re.search(
            r"%\s+of\s+(?:total\s+)?(?:revenue|revenues|net sales|sales)|"
            r"percentage\s+of\s+(?:total\s+)?(?:revenue|revenues|net sales|sales)|"
            r"percent\s+of\s+(?:total\s+)?(?:revenue|revenues|net sales|sales)|"
            r"as\s+a\s+percentage\s+of\s+(?:total\s+)?(?:revenue|revenues|net sales|sales)|"
            r"market\s+represented",
            context,
            re.I,
        )
    )


def detect_currency(values: list[str], table_text: str) -> str:
    """Detect row/table currency."""
    joined = " ".join(values) + " " + table_text[:300]
    if "€" in joined:
        return "EUR"
    if "NT$" in joined or "TWD" in joined:
        return "TWD"
    if "$" in joined:
        return "USD"
    return ""


def detect_revenue_unit(table_text: str, *, percent_only: bool) -> str:
    """Detect table unit."""
    if percent_only:
        return "percent_of_revenue"
    if re.search(r"in millions|millions", table_text, re.I):
        return "millions"
    if re.search(r"in thousands|thousands", table_text, re.I):
        return "thousands"
    return "as_reported"


def valid_source_label(label: str) -> bool:
    """Return whether a row label can represent a revenue source."""
    normalized = normalize_label(label)
    if not normalized or len(normalized) < 3 or len(normalized) > 80:
        return False
    if re.match(r"^\(|^[€$£¥%]?\s*\d|^%", label):
        return False
    if normalized in {"topic", "table", "note"} or normalized.startswith("note "):
        return False
    if BAD_LABEL_PATTERN.search(normalized):
        return False
    if BAD_LABEL_ANYWHERE_PATTERN.search(normalized):
        return False
    if normalized in GEOGRAPHIC_LABELS:
        return False
    if "company" in normalized and normalize_label(label) not in {"licensing company"}:
        return False
    if "," in label and LOCATION_PATTERN.search(label):
        return False
    if LOCATION_PATTERN.fullmatch(label):
        return False
    if is_numeric_like(label) or re.search(r"\d{1,2}/\d{1,2}/\d{2,4}", label):
        return False
    if re.search(r"lease|facility|executive|compensation|accountant", normalized):
        return False
    return True


def valid_description(value: str) -> bool:
    """Return whether a text cell is useful as a source/product description."""
    normalized = normalize_label(value)
    return bool(normalized and not BAD_LABEL_PATTERN.search(normalized) and len(normalized) < 220)


def clean_source_name(value: str) -> str:
    """Clean a source name from repeated table text."""
    value = clean_cell(value)
    value = re.sub(r"\s*\(\d+\)\s*$", "", value)
    value = re.sub(r"\s+\*$", "", value)
    if not re.match(r"^net\s+", value, re.I):
        value = re.sub(r"\s+(?:revenues|revenue|sales)$", "", value, flags=re.I)
    parts = value.split()
    if len(parts) % 2 == 0:
        midpoint = len(parts) // 2
        if parts[:midpoint] == parts[midpoint:]:
            value = " ".join(parts[:midpoint])
    return re.sub(r"\s+", " ", value).strip(" -*:")


def normalize_label(value: str) -> str:
    """Normalize labels for filtering and dedupe."""
    return re.sub(r"\s+", " ", str(value or "").lower()).strip(" -*:")


def is_numeric_like(value: str) -> bool:
    """Return whether a cell is primarily numeric or symbol content."""
    return bool(re.fullmatch(r"[$€£¥NTWD()\-,.\d %]+", clean_cell(value)))


def clean_cell(value: Any) -> str:
    """Normalize a raw table cell."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return "" if text.lower() == "nan" else text


def normalize_text(value: str) -> str:
    """Normalize whitespace."""
    return re.sub(r"\s+", " ", value or "").strip()


def trim_words(text: str, max_words: int) -> str:
    """Trim text to a readable fragment."""
    words = normalize_text(text).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]) + "..."


def case_insensitive_find(text: str, term: str) -> int:
    """Find term case-insensitively."""
    if not term:
        return -1
    return text.lower().find(term.lower())


def unique_values(values: list[str]) -> list[str]:
    """Return unique non-empty strings in first-seen order."""
    output = []
    seen = set()
    for value in values:
        clean = clean_cell(value)
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return output


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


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
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_revenue_product_map()
    print("Semiconductor revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Heuristic fallback companies:", payload["companies_with_heuristic_fallback"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
