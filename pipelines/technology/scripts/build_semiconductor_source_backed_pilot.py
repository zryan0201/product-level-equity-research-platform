"""Build a source-backed semiconductor extraction pilot from cached SEC filings."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_semiconductor_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    SEC_FILING_INVENTORY_PATH,
    SEMICONDUCTOR_DIR,
)
from icb_technology_taxonomy import BASE_DIR

PILOT_TICKERS = ("NVDA", "AMD", "INTC", "AVGO", "TSM")
OUTPUTS_DIR = SEMICONDUCTOR_DIR / "outputs"
REVIEW_DIR = SEMICONDUCTOR_DIR / "review"
PILOT_OUTPUT_PATH = OUTPUTS_DIR / "source_backed_extraction_pilot.json"
PILOT_COMPANY_PROFILES_PATH = OUTPUTS_DIR / "source_backed_company_profiles.json"
PILOT_SEGMENTS_PATH = OUTPUTS_DIR / "source_backed_segments.json"
PILOT_PRODUCTS_PATH = OUTPUTS_DIR / "source_backed_products.json"
PILOT_COMPARISONS_PATH = OUTPUTS_DIR / "source_backed_comparisons.json"
PILOT_REVIEW_QUEUE_PATH = REVIEW_DIR / "source_backed_pilot_review_queue.json"

LANE_LABELS = {
    "ai_accelerators_and_data_center_compute": "AI Accelerators and Data Center Compute",
    "gaming_and_client_graphics": "Gaming and Client Graphics",
    "client_and_server_processors": "Client and Server Processors",
    "embedded_and_adaptive_soc": "Embedded and Adaptive SoC",
    "networking_connectivity_silicon": "Networking and Connectivity Silicon",
    "custom_silicon_and_xpu": "Custom Silicon and XPU",
    "wireless_rf_components": "Wireless and RF Components",
    "foundry_and_wafer_fabrication": "Foundry and Wafer Fabrication",
    "advanced_packaging_and_test": "Advanced Packaging and Test",
    "infrastructure_software": "Infrastructure Software",
}

PILOT_EXTRACTION_SPEC: dict[str, dict[str, Any]] = {
    "NVDA": {
        "description_claim": "NVIDIA is a data-center-scale AI infrastructure company built around accelerated computing, GPUs, networking, systems, software, and AI platforms.",
        "description_anchor": "NVIDIA pioneered accelerated computing",
        "segments": [
            {
                "name": "Compute & Networking",
                "revenue": 193479,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Compute & Networking Graphics Total (In millions) Year Ended Jan 25, 2026 Revenue $ 193,479",
                "description_anchor": "The Compute & Networking segment includes our Data Center accelerated computing and networking platforms",
            },
            {
                "name": "Graphics",
                "revenue": 22459,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Graphics Total (In millions) Year Ended Jan 25, 2026 Revenue $ 193,479 $ 22,459",
                "description_anchor": "The Graphics segment includes GeForce GPUs for gaming and PCs",
            },
        ],
        "products": [
            {
                "name": "Data Center accelerated computing and networking platforms",
                "lane": "ai_accelerators_and_data_center_compute",
                "evidence_anchor": "The NVIDIA Data Center platform is focused on accelerating compute-intensive workloads",
                "tags": ["gpu", "accelerated_computing", "ai_training", "ai_inference", "networking"],
                "use_cases": ["AI model training", "AI inference", "HPC", "data analytics"],
            },
            {
                "name": "GeForce and RTX graphics GPUs",
                "lane": "gaming_and_client_graphics",
                "evidence_anchor": "GeForce GPUs for gaming and PCs, and Quadro/NVIDIA RTX GPUs",
                "tags": ["gpu", "gaming", "workstation_graphics"],
                "use_cases": ["PC gaming", "professional visualization", "local AI"],
            },
            {
                "name": "Automotive platforms and autonomous vehicle software",
                "lane": "embedded_and_adaptive_soc",
                "evidence_anchor": "Automotive platforms and autonomous and electric vehicle solutions including software",
                "tags": ["automotive", "soc", "software"],
                "use_cases": ["autonomous driving", "electric vehicle platforms"],
            },
        ],
    },
    "AMD": {
        "description_claim": "AMD provides high-performance and AI computing products across CPUs, GPUs, AI accelerators, adaptive SoCs, embedded systems, networking, and software.",
        "description_anchor": "AMD drives innovation in high performance and AI computing",
        "segments": [
            {
                "name": "Data Center",
                "revenue": 16635,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Data Center $ 16,635 $ 12,579",
                "description_anchor": "The Data Center segment primarily includes server-class CPUs, GPUs, AI accelerators",
            },
            {
                "name": "Client and Gaming",
                "revenue": 14550,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Total Client and Gaming 14,550 9,649",
                "description_anchor": "the Client and Gaming segment, which primarily includes CPUs, APUs, chipsets for desktops and notebooks",
            },
            {
                "name": "Embedded",
                "revenue": 3454,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Embedded 3,454 3,557",
                "description_anchor": "the Embedded segment, which primarily includes embedded CPUs, APUs, FPGAs, SOMs",
            },
        ],
        "products": [
            {
                "name": "AMD EPYC server CPUs and Instinct AI accelerators",
                "lane": "ai_accelerators_and_data_center_compute",
                "evidence_anchor": "Data Center Products Server CPUs. Our CPUs for server platforms currently include the AMD EPYC",
                "tags": ["cpu", "gpu", "ai_accelerator", "data_center"],
                "use_cases": ["cloud workloads", "AI training", "AI inference", "supercomputing"],
            },
            {
                "name": "Ryzen client CPUs/APUs and Radeon GPUs",
                "lane": "client_and_server_processors",
                "evidence_anchor": "our CPUs, APUs and chipsets for desktops and notebooks",
                "tags": ["cpu", "apu", "gpu", "client"],
                "use_cases": ["AI PCs", "desktop computing", "notebooks", "gaming"],
            },
            {
                "name": "Embedded FPGAs, adaptive SoCs and SOMs",
                "lane": "embedded_and_adaptive_soc",
                "evidence_anchor": "the Embedded segment, which primarily includes embedded CPUs, APUs, FPGAs, SOMs",
                "tags": ["fpga", "adaptive_soc", "embedded"],
                "use_cases": ["industrial", "automotive", "healthcare", "networking"],
            },
        ],
    },
    "INTC": {
        "description_claim": "Intel designs and manufactures semiconductor products, including CPUs, related products, process technologies, advanced packaging, and foundry services.",
        "description_anchor": "We are a global designer and manufacturer of semiconductor products",
        "segments": [
            {
                "name": "Client Computing Group",
                "revenue": 27600,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Client revenue (collectively notebook and desktop) was $27.6 billion in 2025",
                "description_anchor": "CCG delivers platforms and processors that power PCs and edge devices",
            },
            {
                "name": "Intel Products",
                "revenue": 49100,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Total Intel Products revenue was $49.1 billion in 2025",
                "description_anchor": "Intel Products consists substantially of the design, development, marketing, sale, support and servicing of CPUs",
            },
            {
                "name": "Intel Foundry",
                "revenue": None,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "we offer third-party foundry services to external customers",
                "description_anchor": "we offer third-party foundry services to external customers",
            },
        ],
        "products": [
            {
                "name": "CPUs and related processor products",
                "lane": "client_and_server_processors",
                "evidence_anchor": "The CPUs and other semiconductor solutions that we design, manufacture, market, sell and service",
                "tags": ["cpu", "processor", "semiconductor"],
                "use_cases": ["PCs", "edge devices", "data centers"],
            },
            {
                "name": "Intel Foundry manufacturing and advanced packaging",
                "lane": "foundry_and_wafer_fabrication",
                "evidence_anchor": "we develop leading-edge semiconductor manufacturing process technologies, or nodes, and advanced packaging technologies",
                "tags": ["foundry", "wafer_fabrication", "advanced_packaging"],
                "use_cases": ["semiconductor manufacturing", "process nodes", "advanced packaging"],
            },
            {
                "name": "Data Center and AI compute products",
                "lane": "ai_accelerators_and_data_center_compute",
                "evidence_anchor": "Data Center and AI (DCAI) business, our full-stack AI strategy integrates x86 CPUs with accelerators",
                "tags": ["cpu", "accelerator", "custom_silicon", "ai"],
                "use_cases": ["AI infrastructure", "data center compute"],
            },
        ],
    },
    "AVGO": {
        "description_claim": "Broadcom designs, develops and supplies semiconductor, semiconductor-based, and infrastructure software solutions for networking, AI data centers, wireless, broadband, storage, industrial, and enterprise software markets.",
        "description_anchor": "We are a global technology leader that designs, develops and supplies a broad range of semiconductor",
        "segments": [
            {
                "name": "Semiconductor solutions",
                "revenue": 36858,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Semiconductor solutions $ 36,858 $ 30,096",
                "description_anchor": "Our semiconductor solutions segment includes all of our semiconductor-based product lines",
            },
            {
                "name": "Infrastructure software",
                "revenue": 27029,
                "revenue_currency": "USD",
                "revenue_unit": "millions",
                "evidence_anchor": "Infrastructure software 27,029 21,478",
                "description_anchor": "Our infrastructure software segment includes our private cloud, mainframe software",
            },
        ],
        "products": [
            {
                "name": "Custom AI accelerators and custom silicon",
                "lane": "custom_silicon_and_xpu",
                "evidence_anchor": "Custom Silicon Solutions : We provide advanced technology and intellectual property",
                "tags": ["asic", "custom_silicon", "xpu", "ai_accelerator"],
                "use_cases": ["AI data centers", "hyperscale compute", "networking and storage"],
            },
            {
                "name": "Ethernet switching, routing, NICs and PHYs",
                "lane": "networking_connectivity_silicon",
                "evidence_anchor": "Ethernet Switching & Routing : Ethernet is a ubiquitous interconnection technology",
                "tags": ["ethernet", "switching", "routing", "nic", "phy"],
                "use_cases": ["AI networking", "data center connectivity", "service provider networks"],
            },
            {
                "name": "RF front-end modules and wireless connectivity chips",
                "lane": "wireless_rf_components",
                "evidence_anchor": "RF Semiconductor Devices : Our devices selectively filter",
                "tags": ["rf", "wireless", "wifi", "bluetooth"],
                "use_cases": ["smartphones", "wireless devices", "wearables"],
            },
            {
                "name": "Private cloud and enterprise infrastructure software",
                "lane": "infrastructure_software",
                "evidence_anchor": "private cloud, mainframe software, cybersecurity and enterprise software portfolios",
                "tags": ["private_cloud", "enterprise_software", "cybersecurity"],
                "use_cases": ["enterprise IT", "private cloud", "mainframe software"],
            },
        ],
    },
    "TSM": {
        "description_claim": "TSMC is a semiconductor foundry that manufactures semiconductors for customers using its manufacturing processes and customers' proprietary IC designs.",
        "description_anchor": "As a foundry, we manufacture semiconductors using our manufacturing processes",
        "segments": [
            {
                "name": "High Performance Computing platform",
                "revenue": 2192931,
                "revenue_currency": "TWD",
                "revenue_unit": "millions",
                "evidence_anchor": "High Performance Computing 934,769 43% 1,476,891 51% 2,192,931 58%",
                "description_anchor": "net revenue by platform during the periods indicated",
            },
            {
                "name": "Smartphone platform",
                "revenue": 1110816,
                "revenue_currency": "TWD",
                "revenue_unit": "millions",
                "evidence_anchor": "Smartphone 814,914 38% 1,005,130 35% 1,110,816 29%",
                "description_anchor": "net revenue by platform during the periods indicated",
            },
            {
                "name": "Foundry and wafer fabrication",
                "revenue": 3809054,
                "revenue_currency": "TWD",
                "revenue_unit": "millions",
                "evidence_anchor": "Total 2,161,736 100% 2,894,308 100% 3,809,054 100%",
                "description_anchor": "we manufacture semiconductors using our manufacturing processes for our customers",
            },
        ],
        "products": [
            {
                "name": "Wafer fabrication and foundry services",
                "lane": "foundry_and_wafer_fabrication",
                "evidence_anchor": "we manufacture semiconductors using our manufacturing processes for our customers",
                "tags": ["foundry", "wafer_fabrication", "cmos", "mixed_signal", "rf"],
                "use_cases": ["fabless semiconductor manufacturing", "advanced process nodes"],
            },
            {
                "name": "TSMC 3DFabric advanced silicon stacking and packaging",
                "lane": "advanced_packaging_and_test",
                "evidence_anchor": "TSMC 3DFabric ® advanced silicon stacking and packaging services",
                "tags": ["advanced_packaging", "silicon_stacking", "testing"],
                "use_cases": ["advanced packaging", "chiplet integration", "testing services"],
            },
            {
                "name": "Technology platforms and design enablement",
                "lane": "advanced_packaging_and_test",
                "evidence_anchor": "Modern integrated circuit designers need sophisticated design infrastructure",
                "tags": ["design_enablement", "eda", "pdk", "technology_platform"],
                "use_cases": ["IC design enablement", "process design kits", "platform ecosystem"],
            },
        ],
    },
}

COMPARISON_SPEC = [
    {
        "anchor_ticker": "NVDA",
        "anchor_lane": "ai_accelerators_and_data_center_compute",
        "peer_ticker": "AMD",
        "peer_lane": "ai_accelerators_and_data_center_compute",
        "confidence_score": 0.86,
        "taxonomy_distance": "same_subsector",
        "match_type": "direct_product_service_lane",
        "rationale": "Both companies disclose data center AI acceleration and high-performance compute products.",
    },
    {
        "anchor_ticker": "NVDA",
        "anchor_lane": "gaming_and_client_graphics",
        "peer_ticker": "AMD",
        "peer_lane": "client_and_server_processors",
        "confidence_score": 0.72,
        "taxonomy_distance": "same_subsector",
        "match_type": "partial_product_service_lane",
        "rationale": "Both participate in PC/gaming graphics and client compute, but AMD's lane also includes CPUs/APUs.",
    },
    {
        "anchor_ticker": "AMD",
        "anchor_lane": "client_and_server_processors",
        "peer_ticker": "INTC",
        "peer_lane": "client_and_server_processors",
        "confidence_score": 0.84,
        "taxonomy_distance": "same_subsector",
        "match_type": "direct_product_service_lane",
        "rationale": "Both companies disclose CPUs/processors for client and server/data-center markets.",
    },
    {
        "anchor_ticker": "TSM",
        "anchor_lane": "foundry_and_wafer_fabrication",
        "peer_ticker": "INTC",
        "peer_lane": "foundry_and_wafer_fabrication",
        "confidence_score": 0.73,
        "taxonomy_distance": "same_subsector",
        "match_type": "service_lane",
        "rationale": "Both disclose semiconductor manufacturing/foundry capabilities, though Intel also sells its own products.",
    },
    {
        "anchor_ticker": "AVGO",
        "anchor_lane": "networking_connectivity_silicon",
        "peer_ticker": "NVDA",
        "peer_lane": "ai_accelerators_and_data_center_compute",
        "confidence_score": 0.68,
        "taxonomy_distance": "same_subsector",
        "match_type": "adjacent_product_service_lane",
        "rationale": "Broadcom discloses AI networking silicon while NVIDIA discloses data-center-scale chips, networking, systems and software.",
    },
    {
        "anchor_ticker": "AVGO",
        "anchor_lane": "custom_silicon_and_xpu",
        "peer_ticker": "AMD",
        "peer_lane": "ai_accelerators_and_data_center_compute",
        "confidence_score": 0.67,
        "taxonomy_distance": "same_subsector",
        "match_type": "adjacent_product_service_lane",
        "rationale": "Broadcom custom silicon/XPUs and AMD AI accelerators both address AI data-center compute demand.",
    },
    {
        "anchor_ticker": "TSM",
        "anchor_lane": "advanced_packaging_and_test",
        "peer_ticker": "INTC",
        "peer_lane": "foundry_and_wafer_fabrication",
        "confidence_score": 0.66,
        "taxonomy_distance": "same_subsector",
        "match_type": "adjacent_service_lane",
        "rationale": "TSMC discloses advanced packaging services while Intel discloses advanced packaging technologies as part of foundry/manufacturing.",
    },
]


def build_source_backed_pilot() -> dict[str, Any]:
    """Build source-backed extraction outputs for the five-company pilot."""
    sec_inventory = load_json(SEC_FILING_INVENTORY_PATH)
    sec_records = {
        record["ticker"].upper(): record
        for record in sec_inventory["companies"]
        if record.get("ticker")
    }

    company_profiles = []
    segments = []
    products = []
    review_queue = []

    for ticker in PILOT_TICKERS:
        record = sec_records[ticker]
        spec = PILOT_EXTRACTION_SPEC[ticker]
        annual_filing = select_primary_annual_filing(record)
        annual_text = load_filing_text(annual_filing)

        profile, profile_review_items = build_company_profile(
            ticker=ticker,
            record=record,
            spec=spec,
            annual_filing=annual_filing,
            annual_text=annual_text,
        )
        company_profiles.append(profile)
        review_queue.extend(profile_review_items)

        for segment_spec in spec["segments"]:
            segment, segment_review_items = build_segment(
                ticker=ticker,
                record=record,
                segment_spec=segment_spec,
                annual_filing=annual_filing,
                annual_text=annual_text,
            )
            segments.append(segment)
            review_queue.extend(segment_review_items)

        for product_spec in spec["products"]:
            product, product_review_items = build_product(
                ticker=ticker,
                record=record,
                product_spec=product_spec,
                annual_filing=annual_filing,
                annual_text=annual_text,
            )
            products.append(product)
            review_queue.extend(product_review_items)

    comparison_records = build_comparison_records(products)
    review_queue.extend(build_comparison_review_items(comparison_records))

    payload = {
        "pilot_id": "semiconductor_source_backed_5_company_pilot",
        "status": "generated_for_review",
        "pilot_tickers": list(PILOT_TICKERS),
        "source_policy": "Use cached official SEC annual/interim filings. This pilot relies on annual 10-K or 20-F text for structured extraction anchors.",
        "company_profiles": company_profiles,
        "segments": segments,
        "products": products,
        "comparison_records": comparison_records,
        "review_queue": review_queue,
        "summary": {
            "company_count": len(company_profiles),
            "segment_count": len(segments),
            "product_count": len(products),
            "comparison_count": len(comparison_records),
            "review_count": len(review_queue),
        },
    }

    write_json(PILOT_OUTPUT_PATH, payload)
    write_json(PILOT_COMPANY_PROFILES_PATH, {"company_profiles": company_profiles})
    write_json(PILOT_SEGMENTS_PATH, {"segments": segments})
    write_json(PILOT_PRODUCTS_PATH, {"products": products})
    write_json(PILOT_COMPARISONS_PATH, {"comparison_records": comparison_records})
    write_json(PILOT_REVIEW_QUEUE_PATH, {"review_count": len(review_queue), "items": review_queue})
    write_augmented_app_payload(payload)
    return payload


def build_company_profile(
    *,
    ticker: str,
    record: dict[str, Any],
    spec: dict[str, Any],
    annual_filing: dict[str, Any],
    annual_text: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build one source-backed company profile."""
    evidence, review_items = evidence_for_anchor(
        ticker=ticker,
        source_id=annual_filing["source_id"],
        local_text_path=annual_filing["local_text_path"],
        text=annual_text,
        anchor=spec["description_anchor"],
        evidence_role="company_description",
    )
    return (
        {
            "company_id": record["seed_company"]["company_id"],
            "ticker": ticker,
            "company_name": record["company_name"],
            "description": spec["description_claim"],
            "icb_subsector_code": record["seed_company"]["icb_subsector_code"],
            "icb_subsector_label": record["seed_company"]["icb_subsector_label"],
            "sec": record["sec"],
            "annual_filing_source_id": annual_filing["source_id"],
            "annual_filing_form_type": annual_filing["form_type"],
            "annual_filing_date": annual_filing["filing_date"],
            "sources": [annual_filing["source_id"]],
            "evidence": [evidence] if evidence else [],
        },
        review_items,
    )


def build_segment(
    *,
    ticker: str,
    record: dict[str, Any],
    segment_spec: dict[str, Any],
    annual_filing: dict[str, Any],
    annual_text: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build one source-backed segment record."""
    evidence_items = []
    review_items = []

    for role, anchor in (
        ("segment_description", segment_spec["description_anchor"]),
        ("segment_revenue", segment_spec["evidence_anchor"]),
    ):
        evidence, reviews = evidence_for_anchor(
            ticker=ticker,
            source_id=annual_filing["source_id"],
            local_text_path=annual_filing["local_text_path"],
            text=annual_text,
            anchor=anchor,
            evidence_role=role,
        )
        if evidence:
            evidence_items.append(evidence)
        review_items.extend(reviews)

    revenue = segment_spec.get("revenue")
    if revenue is not None and not revenue_anchor_supports_value(segment_spec["evidence_anchor"], revenue):
        review_items.append(
            build_review_item(
                ticker=ticker,
                review_type="segment_revenue_value_check",
                priority="medium",
                reason=f"Configured segment revenue for {segment_spec['name']} was not present in the configured revenue anchor.",
            )
        )

    return (
        {
            "segment_id": stable_id(ticker, segment_spec["name"]),
            "company_id": record["seed_company"]["company_id"],
            "ticker": ticker,
            "company_name": record["company_name"],
            "segment_name": segment_spec["name"],
            "revenue": revenue,
            "revenue_currency": segment_spec.get("revenue_currency", "USD"),
            "revenue_unit": segment_spec.get("revenue_unit", "millions"),
            "revenue_known": revenue is not None,
            "sources": [annual_filing["source_id"]],
            "evidence": evidence_items,
        },
        review_items,
    )


def build_product(
    *,
    ticker: str,
    record: dict[str, Any],
    product_spec: dict[str, Any],
    annual_filing: dict[str, Any],
    annual_text: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build one source-backed product/service record."""
    evidence, review_items = evidence_for_anchor(
        ticker=ticker,
        source_id=annual_filing["source_id"],
        local_text_path=annual_filing["local_text_path"],
        text=annual_text,
        anchor=product_spec["evidence_anchor"],
        evidence_role="product_or_service",
    )
    return (
        {
            "product_id": stable_id(ticker, product_spec["name"]),
            "company_id": record["seed_company"]["company_id"],
            "ticker": ticker,
            "company_name": record["company_name"],
            "product_name": product_spec["name"],
            "product_lane": product_spec["lane"],
            "product_lane_label": LANE_LABELS[product_spec["lane"]],
            "description": f"{record['company_name']} source-backed offering in {LANE_LABELS[product_spec['lane']]}.",
            "technology_tags": product_spec["tags"],
            "customer_use_cases": product_spec["use_cases"],
            "sources": [annual_filing["source_id"]],
            "evidence": [evidence] if evidence else [],
        },
        review_items,
    )


def build_comparison_records(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build source-backed comparison records from curated product-pair specs."""
    product_lookup = {
        (product["ticker"], product["product_lane"]): product
        for product in products
    }
    comparisons = []
    for item in COMPARISON_SPEC:
        anchor = product_lookup[(item["anchor_ticker"], item["anchor_lane"])]
        peer = product_lookup[(item["peer_ticker"], item["peer_lane"])]
        comparisons.append(
            {
                "comparison_id": stable_id(
                    "cmp",
                    item["anchor_ticker"],
                    item["anchor_lane"],
                    item["peer_ticker"],
                    item["peer_lane"],
                ),
                "anchor_company_id": anchor["company_id"],
                "anchor_company_name": anchor["company_name"],
                "anchor_product_id": anchor["product_id"],
                "anchor_product_name": anchor["product_name"],
                "peer_company_id": peer["company_id"],
                "peer_company_name": peer["company_name"],
                "peer_product_id": peer["product_id"],
                "peer_product_name": peer["product_name"],
                "match_type": item["match_type"],
                "taxonomy_distance": item["taxonomy_distance"],
                "confidence_score": item["confidence_score"],
                "confidence_label": confidence_label(item["confidence_score"]),
                "rationale": item["rationale"],
                "source_ids": sorted(set(anchor["sources"] + peer["sources"])),
                "evidence": [
                    anchor["evidence"][0] if anchor["evidence"] else {},
                    peer["evidence"][0] if peer["evidence"] else {},
                ],
                "analyst_note": "Source-backed pilot comparison; product/service similarity is evidence-supported but still reviewable.",
            }
        )
    return comparisons


def build_comparison_review_items(comparison_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create review items for lower-confidence or adjacent comparison records."""
    items = []
    for comparison in comparison_records:
        if comparison["confidence_score"] < 0.75 or "adjacent" in comparison["match_type"]:
            items.append(
                {
                    "review_id": f"review_{comparison['comparison_id']}",
                    "review_type": "source_backed_comparison_review",
                    "priority": "medium",
                    "comparison_id": comparison["comparison_id"],
                    "reason": "Comparison is source-backed but not a high-confidence direct match.",
                }
            )
    return items


def evidence_for_anchor(
    *,
    ticker: str,
    source_id: str,
    local_text_path: str,
    text: str,
    anchor: str,
    evidence_role: str,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Find a short evidence snippet for an anchor phrase."""
    index = normalized_find(text, anchor)
    if index == -1:
        return None, [
            build_review_item(
                ticker=ticker,
                review_type="missing_source_anchor",
                priority="high",
                reason=f"Could not find source anchor for {evidence_role}: {anchor}",
            )
        ]

    return (
        {
            "source_id": source_id,
            "local_text_path": local_text_path,
            "evidence_role": evidence_role,
            "matched_anchor": anchor,
            "snippet": short_snippet(text, index),
        },
        [],
    )


def select_primary_annual_filing(record: dict[str, Any]) -> dict[str, Any]:
    """Prefer 10-K, then 20-F, for annual source-backed extraction."""
    annual_forms = {"10-K", "20-F"}
    annuals = [
        filing
        for filing in record.get("filings", [])
        if filing.get("form_type") in annual_forms and filing.get("local_text_path")
    ]
    if not annuals:
        raise ValueError(f"No annual filing found for {record['ticker']}")
    return sorted(annuals, key=lambda filing: filing.get("filing_date", ""), reverse=True)[0]


def load_filing_text(filing: dict[str, Any]) -> str:
    """Load locally cached filing text."""
    return (BASE_DIR / filing["local_text_path"]).read_text(encoding="utf-8", errors="replace")


def normalized_find(text: str, anchor: str) -> int:
    """Find anchor text with whitespace-insensitive matching."""
    direct = text.lower().find(anchor.lower())
    if direct != -1:
        return direct

    compact_text = re.sub(r"\s+", " ", text).lower()
    compact_anchor = re.sub(r"\s+", " ", anchor).lower()
    compact_index = compact_text.find(compact_anchor)
    if compact_index == -1:
        return -1

    # Approximate source offset for snippet purposes.
    return min(compact_index, max(len(text) - 1, 0))


def short_snippet(text: str, index: int, *, max_words: int = 24) -> str:
    """Return a compact snippet around the matched anchor."""
    start = max(0, index - 120)
    end = min(len(text), index + 260)
    words = re.sub(r"\s+", " ", text[start:end]).strip().split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words])


def revenue_anchor_supports_value(anchor: str, value: int | float) -> bool:
    """Check if a revenue value appears in the configured anchor text."""
    plain = str(int(value))
    comma = f"{int(value):,}"
    decimal = f"{float(value) / 1000:.1f}"
    return plain in anchor.replace(",", "") or comma in anchor or decimal in anchor


def build_review_item(
    *,
    ticker: str,
    review_type: str,
    priority: str,
    reason: str,
) -> dict[str, Any]:
    """Build a stable review item."""
    return {
        "review_id": stable_id("review", ticker, review_type, reason[:40]),
        "ticker": ticker,
        "review_type": review_type,
        "priority": priority,
        "reason": reason,
    }


def write_augmented_app_payload(pilot_payload: dict[str, Any]) -> None:
    """Add source-backed pilot summary to the existing semiconductor app payload."""
    if not APP_PAYLOAD_PATH.exists():
        return
    app_payload = load_json(APP_PAYLOAD_PATH)
    app_payload["source_backed_pilot"] = {
        "pilot_id": pilot_payload["pilot_id"],
        "pilot_tickers": pilot_payload["pilot_tickers"],
        "summary": pilot_payload["summary"],
        "outputs": {
            "pilot_payload": str(PILOT_OUTPUT_PATH.relative_to(BASE_DIR)),
            "company_profiles": str(PILOT_COMPANY_PROFILES_PATH.relative_to(BASE_DIR)),
            "segments": str(PILOT_SEGMENTS_PATH.relative_to(BASE_DIR)),
            "products": str(PILOT_PRODUCTS_PATH.relative_to(BASE_DIR)),
            "comparisons": str(PILOT_COMPARISONS_PATH.relative_to(BASE_DIR)),
            "review_queue": str(PILOT_REVIEW_QUEUE_PATH.relative_to(BASE_DIR)),
        },
    }
    write_json(APP_PAYLOAD_PATH, app_payload)


def confidence_label(score: float) -> str:
    """Map score to label."""
    if score >= 0.8:
        return "high"
    if score >= 0.7:
        return "medium_high"
    if score >= 0.6:
        return "medium"
    return "low"


def stable_id(*parts: str) -> str:
    """Build a stable id from readable fragments."""
    raw = "_".join(str(part) for part in parts if str(part).strip())
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", raw.lower()).strip("_")
    return re.sub(r"_+", "_", cleaned)


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_source_backed_pilot()
    print("Source-backed semiconductor pilot written.")
    print("Company count:", payload["summary"]["company_count"])
    print("Segment count:", payload["summary"]["segment_count"])
    print("Product count:", payload["summary"]["product_count"])
    print("Comparison count:", payload["summary"]["comparison_count"])
    print("Review count:", payload["summary"]["review_count"])
    print("Pilot output:", str(PILOT_OUTPUT_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
