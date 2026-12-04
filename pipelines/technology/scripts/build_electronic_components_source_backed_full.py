"""Build the full source-backed Electronic Components layer from cached filings."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_electronic_components_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    ELECTRONIC_COMPONENTS_DIR,
    LANE_DEFINITIONS,
    PIPELINE_OUTPUT_PATH,
    REVIEW_DIR,
    SEC_FILING_INVENTORY_PATH,
)
from icb_technology_taxonomy import BASE_DIR

OUTPUTS_DIR = ELECTRONIC_COMPONENTS_DIR / "outputs"
FULL_OUTPUT_PATH = OUTPUTS_DIR / "source_backed_full_pipeline.json"
FULL_COMPANY_PROFILES_PATH = OUTPUTS_DIR / "source_backed_full_company_profiles.json"
FULL_SEGMENTS_PATH = OUTPUTS_DIR / "source_backed_full_segments.json"
FULL_PRODUCTS_PATH = OUTPUTS_DIR / "source_backed_full_products.json"
FULL_COMPARISONS_PATH = OUTPUTS_DIR / "source_backed_full_comparisons.json"
FULL_REVIEW_QUEUE_PATH = REVIEW_DIR / "source_backed_full_review_queue.json"

BUSINESS_SECTION_ANCHORS = [
    "Item 1. Business",
    "ITEM 1. BUSINESS",
    "Item 4. Information on the Company",
    "ITEM 4. INFORMATION ON THE COMPANY",
    "Business Overview",
    "Our Business",
    "Overview",
]

LANE_EVIDENCE_TERMS = {
    "connectors_interconnect_and_cabling": [
        "connector",
        "connectors",
        "interconnect",
        "cable",
        "cabling",
        "wire harness",
        "backplane",
        "antenna",
        "signal integrity",
        "electronic component",
    ],
    "optical_photonic_display_components": [
        "optical",
        "photonics",
        "photonic",
        "laser",
        "fiber",
        "fiber optic",
        "transceiver",
        "display",
        "OLED",
        "glass",
        "optoelectronic",
    ],
    "electronics_manufacturing_services_and_pcbs": [
        "electronics manufacturing services",
        "contract manufacturing",
        "manufacturing services",
        "printed circuit board",
        "PCB",
        "assembly",
        "product manufacturing",
        "precision manufacturing",
        "electronic manufacturing",
    ],
    "power_conversion_energy_electronics": [
        "power conversion",
        "power electronics",
        "inverter",
        "microinverter",
        "solar",
        "energy storage",
        "circuit protection",
        "fuse",
        "power module",
        "charging",
        "battery",
        "electrical distribution equipment",
        "electrical distribution",
        "transformer",
        "transformers",
        "powertrain solutions",
    ],
    "sensors_controls_and_hmi_components": [
        "sensor",
        "sensors",
        "sensing",
        "touch",
        "haptic",
        "human-machine interface",
        "human machine interface",
        "control",
        "meter",
        "lidar",
        "IoT",
        "telematics",
    ],
    "frequency_rf_and_timing_components": [
        "frequency control",
        "timing",
        "oscillator",
        "crystal",
        "radio frequency",
        "RF",
        "antenna",
        "microwave",
        "wireless",
        "signal processing",
    ],
    "advanced_materials_and_specialty_components": [
        "substrate",
        "ceramic",
        "thermal",
        "materials",
        "engineered materials",
        "specialty materials",
        "semiconductor materials",
        "smart glass",
        "electronic materials",
    ],
    "electronic_components_general": [
        "electronic component",
        "electronic components",
        "technology hardware",
        "electronics",
        "device",
        "devices",
        "product",
        "products",
    ],
}

GENERIC_BUSINESS_TERMS = [
    "electronic",
    "component",
    "technology",
    "product",
    "products",
    "manufacturing",
    "service",
    "services",
    "business",
]


def build_source_backed_full() -> dict[str, Any]:
    """Build source-backed records from the first-pass Electronic Components pipeline."""
    pipeline = load_json(PIPELINE_OUTPUT_PATH)
    sec_inventory = load_json(SEC_FILING_INVENTORY_PATH)
    sec_records = {
        record["ticker"].upper(): record
        for record in sec_inventory.get("companies", [])
        if record.get("ticker")
    }
    first_pass_products = {
        product["product_id"]: product
        for product in pipeline.get("products", [])
    }

    full_profiles: list[dict[str, Any]] = []
    full_segments: list[dict[str, Any]] = []
    full_products: list[dict[str, Any]] = []
    review_queue: list[dict[str, Any]] = []
    product_lookup: dict[str, dict[str, Any]] = {}

    for profile in pipeline.get("company_profiles", []):
        ticker = profile["ticker"].upper()
        sec_record = sec_records.get(ticker)
        first_pass_product = first_pass_products[f"{profile['company_id']}_{profile['product_lane']}"]
        extracted = build_company_product_bundle(profile, first_pass_product, sec_record)

        full_profiles.append(extracted["profile"])
        full_segments.append(extracted["segment"])
        full_products.append(extracted["product"])
        product_lookup[extracted["product"]["product_id"]] = extracted["product"]
        review_queue.extend(extracted["review_items"])

    full_comparisons = [
        build_source_backed_comparison(comparison, product_lookup)
        for comparison in pipeline.get("comparison_records", [])
    ]
    review_queue.extend(build_comparison_review_items(full_comparisons))
    review_queue = dedupe_review_items(review_queue)

    payload = {
        "full_id": "electronic_components_source_backed_full_145_company_layer",
        "status": "generated_for_review",
        "source_policy": (
            "Use locally cached official SEC annual filings when available, falling back to the newest cached filing. "
            "Product/service records inherit the first-pass Electronic Components product lane and attach filing evidence from matching text."
        ),
        "taxonomy_record": pipeline["taxonomy_record"],
        "company_universe": pipeline["company_universe"],
        "source_inventory": pipeline["source_inventory"],
        "company_profiles": full_profiles,
        "segments": full_segments,
        "products": full_products,
        "comparison_records": full_comparisons,
        "review_queue": review_queue,
        "evidence_coverage": summarize_evidence_coverage(full_profiles, full_products, full_comparisons),
        "summary": {
            "company_count": len(full_profiles),
            "segment_count": len(full_segments),
            "product_count": len(full_products),
            "comparison_count": len(full_comparisons),
            "review_count": len(review_queue),
        },
    }

    write_json(FULL_OUTPUT_PATH, payload)
    write_json(FULL_COMPANY_PROFILES_PATH, {"company_profiles": full_profiles})
    write_json(FULL_SEGMENTS_PATH, {"segments": full_segments})
    write_json(FULL_PRODUCTS_PATH, {"products": full_products})
    write_json(FULL_COMPARISONS_PATH, {"comparison_records": full_comparisons})
    write_json(FULL_REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_augmented_app_payload(payload)
    return payload


def build_company_product_bundle(
    profile: dict[str, Any],
    first_pass_product: dict[str, Any],
    sec_record: dict[str, Any] | None,
) -> dict[str, Any]:
    """Create source-backed profile, segment, product, and local review items."""
    review_items: list[dict[str, Any]] = []
    ticker = profile["ticker"].upper()
    filing = select_primary_filing(sec_record)
    filing_text = load_filing_text(filing) if filing else ""

    company_evidence = build_company_evidence(profile, filing, filing_text)
    lane_evidence = build_product_lane_evidence(first_pass_product, filing, filing_text)
    evidence_status = lane_evidence.get("match_level", "missing_evidence") if lane_evidence else "missing_evidence"

    if not filing:
        review_items.append(
            build_review_item(
                "missing_sec_filing",
                "high",
                ticker,
                profile["company_id"],
                "No cached SEC filing is available for this company.",
            )
        )
    elif evidence_status == "generic_business_context":
        review_items.append(
            build_review_item(
                "generic_source_evidence",
                "medium",
                ticker,
                first_pass_product["product_id"],
                "Product/service lane did not match a lane-specific keyword; generic filing context was used.",
            )
        )
    elif evidence_status == "missing_evidence":
        review_items.append(
            build_review_item(
                "missing_product_source_evidence",
                "high",
                ticker,
                first_pass_product["product_id"],
                "No usable source evidence was found for the product/service lane.",
            )
        )

    if profile["comparison_scope"] == "adjacent_product_service_candidate":
        review_items.append(
            build_review_item(
                "adjacent_comparable_candidate",
                "medium",
                ticker,
                profile["company_id"],
                "Company is outside the Electronic Components subsector but retained because its product/service lane can be comparable.",
            )
        )

    sources = [filing["source_id"]] if filing else []
    profile_record = {
        "company_id": profile["company_id"],
        "ticker": ticker,
        "company_name": profile["name"],
        "rank": profile["rank"],
        "market_cap_display": profile["market_cap_display"],
        "market_cap_usd_approx": profile["market_cap_usd_approx"],
        "comparison_scope": profile["comparison_scope"],
        "icb_sector_code": profile["icb_sector_code"],
        "icb_sector_label": profile["icb_sector_label"],
        "icb_subsector_code": profile["icb_subsector_code"],
        "icb_subsector_label": profile["icb_subsector_label"],
        "product_lane": profile["product_lane"],
        "product_lane_label": profile["product_lane_label"],
        "description": build_profile_description(profile, filing, lane_evidence),
        "sec": (sec_record or {}).get("sec", {}),
        "annual_filing_source_id": filing.get("source_id", "") if filing else "",
        "annual_filing_form_type": filing.get("form_type", "") if filing else "",
        "annual_filing_date": filing.get("filing_date", "") if filing else "",
        "source_backed_status": "filing_available" if filing else "missing_filing",
        "sources": sources,
        "evidence": [company_evidence] if company_evidence else [],
    }

    segment_record = {
        "segment_id": first_pass_product["segment_id"],
        "company_id": profile["company_id"],
        "ticker": ticker,
        "company_name": profile["name"],
        "segment_name": profile["product_lane_label"],
        "product_lane": profile["product_lane"],
        "description": LANE_DEFINITIONS[profile["product_lane"]]["description"],
        "revenue": None,
        "revenue_currency": "",
        "revenue_unit": "",
        "revenue_known": False,
        "source_backed_status": evidence_status,
        "sources": sources,
        "evidence": [lane_evidence] if lane_evidence else [],
    }

    product_record = {
        "product_id": first_pass_product["product_id"],
        "company_id": profile["company_id"],
        "ticker": ticker,
        "company_name": profile["name"],
        "rank": profile["rank"],
        "market_cap_usd_approx": profile["market_cap_usd_approx"],
        "product_name": first_pass_product["product_name"],
        "product_family": first_pass_product["product_family"],
        "product_lane": first_pass_product["product_lane"],
        "product_lane_label": first_pass_product["product_family"],
        "segment_id": first_pass_product["segment_id"],
        "description": first_pass_product["description"],
        "deployment_context": first_pass_product["deployment_context"],
        "technology_tags": first_pass_product["technology_tags"],
        "customer_use_cases": first_pass_product["customer_use_cases"],
        "comparison_scope": profile["comparison_scope"],
        "icb_sector_code": profile["icb_sector_code"],
        "icb_sector_label": profile["icb_sector_label"],
        "icb_subsector_code": profile["icb_subsector_code"],
        "icb_subsector_label": profile["icb_subsector_label"],
        "source_backed_status": evidence_status,
        "sources": sources,
        "evidence": [lane_evidence] if lane_evidence else [],
        "first_pass_importance_note": first_pass_product.get("importance_note", ""),
    }

    return {
        "profile": profile_record,
        "segment": segment_record,
        "product": product_record,
        "review_items": review_items,
    }


def build_source_backed_comparison(
    comparison: dict[str, Any],
    product_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Attach filing product/service evidence to a first-pass comparison record."""
    anchor = product_lookup[comparison["anchor_product_id"]]
    peer = product_lookup[comparison["peer_product_id"]]
    anchor_evidence = anchor["evidence"][0] if anchor.get("evidence") else {}
    peer_evidence = peer["evidence"][0] if peer.get("evidence") else {}
    evidence_levels = [
        evidence.get("match_level", "missing_evidence")
        for evidence in (anchor_evidence, peer_evidence)
        if evidence
    ]
    if len(evidence_levels) < 2:
        source_backed_status = "missing_product_evidence"
    elif all(level == "lane_keyword" for level in evidence_levels):
        source_backed_status = "both_products_lane_keyword_supported"
    elif all(level in {"lane_keyword", "generic_business_context"} for level in evidence_levels):
        source_backed_status = "generic_context_used"
    else:
        source_backed_status = "review_required"

    return {
        "comparison_id": comparison["comparison_id"],
        "anchor_company_id": comparison["anchor_company_id"],
        "anchor_company_name": comparison["anchor_company_name"],
        "anchor_product_id": comparison["anchor_product_id"],
        "anchor_product_name": anchor["product_name"],
        "peer_company_id": comparison["peer_company_id"],
        "peer_company_name": comparison["peer_company_name"],
        "peer_product_id": comparison["peer_product_id"],
        "peer_product_name": peer["product_name"],
        "status": "source_backed_candidate_for_review",
        "match_type": comparison["match_type"],
        "candidate_tier": comparison.get("candidate_tier", ""),
        "product_lane": comparison["product_lane"],
        "product_lane_label": comparison["product_lane_label"],
        "taxonomy_distance": comparison["taxonomy_distance"],
        "same_icb_sector": comparison["same_icb_sector"],
        "same_icb_subsector": comparison["same_icb_subsector"],
        "anchor_icb_subsector_code": comparison["anchor_icb_subsector_code"],
        "peer_icb_subsector_code": comparison["peer_icb_subsector_code"],
        "confidence_score": comparison["confidence_score"],
        "confidence_label": comparison["confidence_label"],
        "source_backed_status": source_backed_status,
        "source_ids": sorted(set(anchor.get("sources", []) + peer.get("sources", []))),
        "evidence": [item for item in (anchor_evidence, peer_evidence) if item],
        "rationale": comparison["rationale"],
        "analyst_note": (
            "Full source-backed comparable candidate. Product/service lane similarity remains the gating criterion; "
            "ICB distance is retained as metadata for review."
        ),
    }


def build_company_evidence(
    profile: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any] | None:
    """Find a filing-level business context evidence item for a company."""
    if not filing or not filing_text:
        return None

    start = find_business_start(filing_text)
    for anchor in BUSINESS_SECTION_ANCHORS:
        index = case_insensitive_find(filing_text, anchor, start_at=max(0, start - 500))
        if index != -1:
            return evidence_item(
                filing=filing,
                text=filing_text,
                index=index,
                evidence_role="company_description",
                matched_term=anchor,
                match_level="business_section_anchor",
            )

    for term in [profile["name"], profile["ticker"], profile.get("official_filing_summary", {}).get("sec_entity_name", "")]:
        if not term:
            continue
        index = case_insensitive_find(filing_text, term)
        if index != -1:
            return evidence_item(
                filing=filing,
                text=filing_text,
                index=index,
                evidence_role="company_description",
                matched_term=term,
                match_level="company_name_anchor",
            )
    return None


def build_product_lane_evidence(
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any] | None:
    """Find source evidence for the product/service lane."""
    if not filing or not filing_text:
        return None

    business_start = find_business_start(filing_text)
    business_text = filing_text[business_start : business_start + 250_000]
    lane_terms = lane_terms_for_product(product)

    for term in lane_terms:
        index_in_section = case_insensitive_find(business_text, term)
        if index_in_section != -1:
            return evidence_item(
                filing=filing,
                text=filing_text,
                index=business_start + index_in_section,
                evidence_role="product_or_service_lane",
                matched_term=term,
                match_level="lane_keyword",
            )

    for term in lane_terms:
        index = case_insensitive_find(filing_text, term)
        if index != -1:
            return evidence_item(
                filing=filing,
                text=filing_text,
                index=index,
                evidence_role="product_or_service_lane",
                matched_term=term,
                match_level="lane_keyword",
            )

    for term in GENERIC_BUSINESS_TERMS:
        index_in_section = case_insensitive_find(business_text, term)
        if index_in_section != -1:
            return evidence_item(
                filing=filing,
                text=filing_text,
                index=business_start + index_in_section,
                evidence_role="product_or_service_lane",
                matched_term=term,
                match_level="generic_business_context",
            )
    return None


def lane_terms_for_product(product: dict[str, Any]) -> list[str]:
    """Build ordered source-search terms for a product lane."""
    terms: list[str] = []
    terms.extend(LANE_EVIDENCE_TERMS.get(product["product_lane"], []))
    terms.append(product["product_family"])
    terms.extend(product.get("technology_tags", []))
    terms.extend(product.get("deployment_context", []))
    terms.extend(product.get("customer_use_cases", []))
    normalized_terms = []
    seen = set()
    for term in terms:
        for candidate in (term, term.replace("_", " ")):
            candidate = candidate.strip()
            if candidate and candidate.lower() not in seen:
                normalized_terms.append(candidate)
                seen.add(candidate.lower())
    return normalized_terms


def evidence_item(
    *,
    filing: dict[str, Any],
    text: str,
    index: int,
    evidence_role: str,
    matched_term: str,
    match_level: str,
) -> dict[str, Any]:
    """Build one evidence object with an anchor that can be revalidated."""
    return {
        "source_id": filing["source_id"],
        "local_text_path": filing["local_text_path"],
        "evidence_role": evidence_role,
        "matched_term": matched_term,
        "matched_anchor": anchor_phrase(text, index),
        "match_level": match_level,
        "snippet": short_snippet(text, index),
    }


def build_comparison_review_items(comparisons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build review items for comparison records that need analyst attention."""
    items: list[dict[str, Any]] = []
    for comparison in comparisons:
        reason_parts = []
        priority = "low"
        if comparison["taxonomy_distance"] != "same_subsector":
            reason_parts.append("crosses ICB boundaries")
            priority = "medium"
        if comparison["confidence_score"] < 0.75:
            reason_parts.append("has sub-0.75 confidence")
            priority = "medium"
        if comparison["source_backed_status"] != "both_products_lane_keyword_supported":
            reason_parts.append("uses generic or incomplete product evidence")
            priority = "medium"
        if reason_parts:
            items.append(
                build_review_item(
                    "source_backed_comparison_review",
                    priority,
                    comparison["anchor_company_id"],
                    comparison["comparison_id"],
                    "Comparison " + ", ".join(reason_parts) + ".",
                )
            )
    return items


def summarize_evidence_coverage(
    profiles: list[dict[str, Any]],
    products: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize source evidence quality for the full layer."""
    product_status_counts: dict[str, int] = {}
    lane_counts: dict[str, dict[str, int]] = {}
    for product in products:
        status = product.get("source_backed_status", "unknown")
        product_status_counts[status] = product_status_counts.get(status, 0) + 1
        lane_bucket = lane_counts.setdefault(product["product_lane"], {})
        lane_bucket[status] = lane_bucket.get(status, 0) + 1

    comparison_status_counts: dict[str, int] = {}
    for comparison in comparisons:
        status = comparison.get("source_backed_status", "unknown")
        comparison_status_counts[status] = comparison_status_counts.get(status, 0) + 1

    return {
        "company_profiles_with_evidence": sum(1 for profile in profiles if profile.get("evidence")),
        "products_with_evidence": sum(1 for product in products if product.get("evidence")),
        "product_source_backed_status_counts": dict(sorted(product_status_counts.items())),
        "comparison_source_backed_status_counts": dict(sorted(comparison_status_counts.items())),
        "lane_status_counts": {lane: dict(sorted(counts.items())) for lane, counts in sorted(lane_counts.items())},
    }


def build_profile_description(
    profile: dict[str, Any],
    filing: dict[str, Any] | None,
    lane_evidence: dict[str, Any] | None,
) -> str:
    """Build a concise source-backed profile description."""
    filing_label = "cached official filing"
    if filing:
        filing_label = f"{filing['form_type']} filed {filing['filing_date']}"
    evidence_note = "with product/service evidence matched in the filing"
    if not lane_evidence:
        evidence_note = "with product/service evidence still missing"
    elif lane_evidence.get("match_level") == "generic_business_context":
        evidence_note = "with generic business-context evidence pending product-level review"
    return (
        f"{profile['name']} is mapped to {profile['product_lane_label']} for the Electronic Components pipeline "
        f"using the {filing_label}, {evidence_note}."
    )


def select_primary_filing(sec_record: dict[str, Any] | None) -> dict[str, Any] | None:
    """Prefer annual filings, then newest cached filing with local text."""
    if not sec_record:
        return None
    filings = [
        filing
        for filing in sec_record.get("filings", [])
        if filing.get("local_text_path") and (BASE_DIR / filing["local_text_path"]).exists()
    ]
    if not filings:
        return None
    annuals = [filing for filing in filings if filing.get("form_type") in {"10-K", "20-F"}]
    candidates = annuals or filings
    return sorted(candidates, key=lambda filing: filing.get("filing_date", ""), reverse=True)[0]


def load_filing_text(filing: dict[str, Any]) -> str:
    """Load filing text from the local official filing cache."""
    return (BASE_DIR / filing["local_text_path"]).read_text(encoding="utf-8", errors="replace")


def find_business_start(text: str) -> int:
    """Find a likely business-section start offset."""
    starts = [
        case_insensitive_find(text, anchor)
        for anchor in BUSINESS_SECTION_ANCHORS
    ]
    starts = [start for start in starts if start != -1]
    return min(starts) if starts else 0


def case_insensitive_find(text: str, term: str, *, start_at: int = 0) -> int:
    """Find a term in text with case-insensitive matching."""
    if not term:
        return -1
    return text.lower().find(term.lower(), max(start_at, 0))


def anchor_phrase(text: str, index: int, *, max_chars: int = 140) -> str:
    """Return a compact anchor around an index."""
    start = max(0, index - 35)
    end = min(len(text), index + max_chars)
    phrase = re.sub(r"\s+", " ", text[start:end]).strip()
    return phrase[:max_chars].strip()


def short_snippet(text: str, index: int, *, max_words: int = 26) -> str:
    """Return a compact snippet around the evidence match."""
    start = max(0, index - 120)
    end = min(len(text), index + 280)
    words = re.sub(r"\s+", " ", text[start:end]).strip().split()
    return " ".join(words[:max_words])


def build_review_item(
    review_type: str,
    priority: str,
    ticker: str,
    target_id: str,
    reason: str,
) -> dict[str, Any]:
    """Build a stable review queue item."""
    return {
        "review_id": stable_id("review", review_type, ticker, target_id),
        "review_type": review_type,
        "priority": priority,
        "ticker": ticker.upper(),
        "target_id": target_id,
        "reason": reason,
    }


def dedupe_review_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep first review item per review_id."""
    seen = set()
    deduped = []
    for item in items:
        review_id = item["review_id"]
        if review_id in seen:
            continue
        seen.add(review_id)
        deduped.append(item)
    return deduped


def write_augmented_app_payload(full_payload: dict[str, Any]) -> None:
    """Add full source-backed summary to the existing app payload."""
    if not APP_PAYLOAD_PATH.exists():
        return
    app_payload = load_json(APP_PAYLOAD_PATH)
    app_payload["source_backed_full"] = {
        "full_id": full_payload["full_id"],
        "summary": full_payload["summary"],
        "evidence_coverage": full_payload["evidence_coverage"],
        "outputs": {
            "full_payload": str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)),
            "company_profiles": str(FULL_COMPANY_PROFILES_PATH.relative_to(BASE_DIR)),
            "segments": str(FULL_SEGMENTS_PATH.relative_to(BASE_DIR)),
            "products": str(FULL_PRODUCTS_PATH.relative_to(BASE_DIR)),
            "comparisons": str(FULL_COMPARISONS_PATH.relative_to(BASE_DIR)),
            "review_queue": str(FULL_REVIEW_QUEUE_PATH.relative_to(BASE_DIR)),
        },
    }
    write_json(APP_PAYLOAD_PATH, app_payload)


def stable_id(*parts: str) -> str:
    """Build a stable id from readable fragments."""
    raw = "_".join(str(part) for part in parts if str(part).strip())
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", raw.lower()).strip("_")
    return re.sub(r"_+", "_", cleaned)


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON from disk."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write stable JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_source_backed_full()
    print("Full source-backed Electronic Components layer written.")
    print("Company count:", payload["summary"]["company_count"])
    print("Segment count:", payload["summary"]["segment_count"])
    print("Product count:", payload["summary"]["product_count"])
    print("Comparison count:", payload["summary"]["comparison_count"])
    print("Review count:", payload["summary"]["review_count"])
    print("Evidence coverage:", payload["evidence_coverage"]["product_source_backed_status_counts"])
    print("Output:", str(FULL_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
