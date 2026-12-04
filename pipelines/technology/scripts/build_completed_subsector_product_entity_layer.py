"""Build product-entity layers for completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH = SECTOR_DIR / "outputs" / "manual_product_review_overrides.json"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
    },
]

CSV_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "company_id",
    "product_lane",
    "product_lane_label",
    "revenue_source_rank",
    "revenue_source_name",
    "mapped_revenue_display",
    "mapped_revenue_percent",
    "parent_product_name",
    "parent_product_description",
    "product_entity_key",
    "entity_name",
    "normalized_entity_name",
    "cleaned_entity_name",
    "entity_cleaning_class",
    "entity_cleaning_decision",
    "entity_cleaning_confidence",
    "entity_cleaning_method",
    "entity_cleaning_reason",
    "entity_description",
    "entity_granularity",
    "entity_source_type",
    "extraction_method",
    "confidence",
    "evidence_path",
    "evidence_snippet",
    "source_url",
    "matched_terms",
    "review_flag",
]

GENERIC_ENTITY_NAMES = {
    "about",
    "all products and platforms",
    "applications",
    "company",
    "contact",
    "downloads",
    "drivers and downloads",
    "home",
    "investors",
    "portfolio",
    "product",
    "products",
    "resources",
    "services",
    "software downloads",
    "solutions",
    "support",
    "technology",
    "technologies",
    "the platform",
}

GENERIC_PHRASE_MARKERS = {
    "annual report",
    "case study",
    "cash flow",
    "common stock",
    "comprehensive",
    "embrace the future",
    "experience our",
    "form 10",
    "high performance",
    "high output performance",
    "income tax",
    "including the following",
    "modern communication needs",
    "net revenue",
    "operating income",
    "password generation and software downloads",
    "revolutionizing",
    "secure boot",
    "software downloads",
    "table of contents",
    "technical papers",
    "united states",
}

NON_PRODUCT_ENTITY_NOISE_PATTERN = re.compile(
    r"borrowings?|debt|liabilit|assets?|cash flows?|shareholder|stockholder|"
    r"common stock|preferred stock|warrant|dividend|interest expense|interest income|"
    r"other income|other expense|income tax|restructuring|depreciation|amortization|"
    r"operating income|net income|loss from|cost of revenue|cost of sales|"
    r"sales and marketing|general and administrative|research and development|"
    r"transferred over time|transferred at a point in time|goods and services transferred|"
    r"contract liabilities|remaining performance obligations|deferred revenue|"
    r"customer deposits?|current portion|non-current portion|sales and maturities|"
    r"spend volume|bitcoin earned|redemption of cryptocurrency|future contracts?|"
    r"fast-moving consumer goods|fmcg|customer concentration|related[- ]party|"
    r"distributions from equity method investments|technology and infrastructure|"
    r"geographic revenue only|not product-line split|no product-line split|"
    r"non-service revenue|interest on funds|not independent product source|strategic-customer revenue|"
    r"revenue type disaggregation|not a peer lane|separate from service revenue|"
    r"\b(?:rmb|usd|eur|gbp)\s?\d+(?:\.\d+)?\b|"
    r"keep as|do not treat|do not use|machine source|machine output|machine product|"
    r"source_[123]|source [123]|not revenue|not a reportable|kpi,? not|"
    r"replace_extracted_sources|replace_old_values|usable_after_normalization|usable_with_caution",
    re.IGNORECASE,
)

PRODUCT_TYPE_WORDS = {
    "accelerator",
    "accelerators",
    "adapter",
    "adapters",
    "analyzer",
    "analyzers",
    "architecture",
    "board",
    "boards",
    "atm",
    "atms",
    "barcode",
    "cable",
    "cables",
    "chip",
    "chips",
    "component",
    "components",
    "connector",
    "connectors",
    "controller",
    "controllers",
    "cpu",
    "cpus",
    "device",
    "devices",
    "display",
    "displays",
    "equipment",
    "dram",
    "driver",
    "instrument",
    "instruments",
    "fpga",
    "fpgas",
    "gpu",
    "gpus",
    "hbm",
    "ic",
    "ics",
    "inverter",
    "inverters",
    "kiosk",
    "kiosks",
    "laser",
    "lasers",
    "memory",
    "metrology",
    "microcontroller",
    "microcontrollers",
    "module",
    "modules",
    "nand",
    "nic",
    "nics",
    "oscillator",
    "oscillators",
    "phy",
    "platform",
    "platforms",
    "pos",
    "printer",
    "printers",
    "processor",
    "processors",
    "robot",
    "robots",
    "sensor",
    "sensors",
    "scanner",
    "scanners",
    "scoreboard",
    "scoreboards",
    "signage",
    "soc",
    "socs",
    "software",
    "ssd",
    "ssds",
    "switch",
    "switches",
    "system",
    "systems",
    "terminal",
    "terminals",
    "tracker",
    "trackers",
    "transceiver",
    "transceivers",
    "tool",
    "tools",
}

KNOWN_PRODUCT_TERMS = {
    "Adreno",
    "Alveo",
    "Arc",
    "AstroJet",
    "Blackwell",
    "BlueField",
    "BOSA",
    "ConnectX",
    "Core Ultra",
    "CUDA",
    "BOHA",
    "Cricut",
    "Cust2Mate",
    "DataMan",
    "DGX",
    "Dragonwing",
    "DragonFly",
    "DuraScan",
    "DUV",
    "EUV",
    "EPYC",
    "FastLinQ",
    "FlexNoC",
    "GeForce",
    "Grace",
    "GetLabels",
    "In-Sight",
    "Mimio",
    "HBM",
    "Hexagon",
    "HGX",
    "Hopper",
    "Instinct",
    "Jericho",
    "Kryo",
    "MI300",
    "MI300X",
    "MI325X",
    "Magics",
    "Ncore",
    "NVLink",
    "Omniverse",
    "PathWave",
    "PolyJet",
    "Prestera",
    "Radeon",
    "ROSA",
    "Ryzen",
    "Snapdragon",
    "Spectrum-X",
    "Spartan",
    "SAF",
    "QuickLabel",
    "Tektronix",
    "Teralynx",
    "Tomahawk",
    "TO Lasers",
    "TOSA",
    "TrojanLabel",
    "UltraScale",
    "Versal",
    "Virtex",
    "WSE-3",
    "Workcloud",
    "Xeon",
    "Zebra",
    "Zynq",
}

MODEL_TOKEN_PATTERN = re.compile(
    r"\b(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*\d)[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)?[A-Za-z0-9]*\b"
)
PRODUCT_PHRASE_PATTERN = re.compile(
    r"\b(?:[A-Z][A-Za-z0-9+.-]+(?:\s+[A-Z][A-Za-z0-9+.-]+){0,4}\s+"
    r"(?:accelerators?|adapters?|architecture|boards?|cables?|chips?|components?|connectors?|controllers?|"
    r"ATMs?|carts?|CPUs?|devices?|displays?|drivers?|equipment|FPGAs?|GPUs?|ICs?|instruments?|inverters?|kiosks?|"
    r"lasers?|memory|metrology|microcontrollers?|modules?|NICs?|oscillators?|PHYs?|platforms?|printers?|"
    r"processors?|robots?|scanners?|scoreboards?|sensors?|signage|software|SSDs?|switches?|systems?|terminals?|"
    r"tools?|trackers?|transceivers?))\b"
)

ENTITY_CLEANING_OVERRIDES: dict[str, dict[str, str]] | None = None
SEC_SOURCE_URL_BY_ID: dict[str, str] | None = None
KEEP_CLEANING_DECISIONS = {"keep", "keep_rename", "keep_as_family"}

SPECIFIC_ELECTRONIC_COMPONENT_CATEGORY_PHRASES = {
    "cable management",
    "cable assemblies",
    "display module",
    "electro optics",
    "flex pcb",
    "flex rigid",
    "flex-rigid",
    "fiber optic connectors",
    "high end pcb",
    "homeruns",
    "interconnection",
    "interconnect cables",
    "laser modules",
    "lidar sensors",
    "oled materials",
    "optical circuit switch",
    "optical modules",
    "optical transceiver",
    "pcb assemblies",
    "photonic devices",
    "printed circuit board",
    "rf boards",
    "rigid pcb",
    "touch interfaces",
    "usb connectors",
    "wire harnesses",
    "ai servers",
    "application delivery controllers",
    "backup appliances",
    "broadband access systems",
    "data center systems",
    "ethernet switches",
    "flash storage products",
    "hard disk drives",
    "mass storage",
    "network appliances",
    "optical networking systems",
    "packet optical platforms",
    "quantum computers",
    "quantum control systems",
    "quantum processing systems",
    "satellite communications terminals",
    "solid state drives",
    "storage arrays",
    "wireless access points",
}


def build_product_entity_layers(max_entity_records_per_company: int = 60) -> dict[str, Any]:
    """Build product entity output for completed subsectors."""
    named_by_subsector = load_named_layers()
    official_catalog = load_optional_json(SECTOR_DIR / "outputs" / "official_company_product_page_catalog.json")
    official_records_by_ticker = group_official_records(official_catalog.get("records", []))
    official_site_products = load_optional_json(SECTOR_DIR / "outputs" / "official_site_product_supplement_catalog.json").get("products", [])
    manual_product_reviews = load_optional_json(MANUAL_PRODUCT_REVIEW_OVERRIDE_PATH).get("records", [])
    manual_product_reviews_by_subsector = group_manual_product_reviews(manual_product_reviews)

    combined_records: list[dict[str, str]] = []
    summaries = []
    for config in SUBSECTORS:
        records = build_subsector_entities(
            config,
            named_by_subsector[config["code"]],
            official_records_by_ticker,
            official_site_products,
            manual_product_reviews_by_subsector.get(config["code"], {}),
            max_entity_records_per_company=max_entity_records_per_company,
        )
        payload = build_payload(config, records)
        write_json(config["dir"] / "outputs" / "product_entity_layer.json", payload)
        write_csv(config["dir"] / "outputs" / "product_entity_layer.csv", records, CSV_FIELDS)
        summaries.append({key: value for key, value in payload.items() if key != "records"})
        combined_records.extend(records)

    combined_payload = {
        "layer_id": "technology_hardware_completed_subsectors_product_entity_layer_v1",
        "status": "generated",
        "subsector_count": len(SUBSECTORS),
        "company_count": len({row["ticker"] for row in combined_records}),
        "product_entity_record_count": len(combined_records),
        "subsector_summaries": summaries,
        "records": combined_records,
    }
    write_json(SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_layer.json", combined_payload)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_layer.csv", combined_records, CSV_FIELDS)
    return combined_payload


def load_named_layers() -> dict[str, list[dict[str, Any]]]:
    """Load named product rows by subsector."""
    output = {}
    for config in SUBSECTORS:
        payload = load_json(config["dir"] / "outputs" / "named_product_layer.json")
        output[config["code"]] = payload.get("records", [])
    return output


def build_subsector_entities(
    config: dict[str, Any],
    named_rows: list[dict[str, Any]],
    official_records_by_ticker: dict[str, list[dict[str, Any]]],
    official_site_products: list[dict[str, Any]],
    manual_product_reviews_by_ticker: dict[str, list[dict[str, Any]]],
    *,
    max_entity_records_per_company: int,
) -> list[dict[str, str]]:
    """Build entity rows for one subsector."""
    rows_by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in named_rows:
        rows_by_ticker[row.get("ticker", "").upper()].append(row)

    site_products_by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for product in official_site_products:
        ticker = product.get("ticker", "").upper()
        codes = split_field(product.get("subsector_code", ""))
        if ticker and (not codes or config["code"] in codes or product.get("subsector_label") == config["label"]):
            site_products_by_ticker[ticker].append(product)

    records = []
    for ticker, company_rows in sorted(rows_by_ticker.items()):
        company_records: list[dict[str, str]] = []
        for row in company_rows:
            company_records.extend(records_from_named_product(config, row))
            company_records.extend(records_from_text_candidates(config, row, row_text(row), "filing_or_named_product_text"))

        for product in site_products_by_ticker.get(ticker, []):
            company_records.extend(records_from_official_site_product(config, product, company_rows))

        for record in official_records_by_ticker.get(ticker, []):
            company_records.extend(records_from_official_catalog_record(config, record, company_rows))

        for review in manual_product_reviews_by_ticker.get(ticker, []):
            company_records.extend(records_from_manual_product_review(config, review, company_rows))

        company_records = filter_manual_removed_entities(
            company_records,
            manual_product_reviews_by_ticker.get(ticker, []),
        )
        records.extend(limit_company_records(dedupe_records(company_records), max_entity_records_per_company))
    return sorted(records, key=record_sort_key)


def group_manual_product_reviews(records: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Group manual product review overrides by subsector and ticker."""
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for record in records:
        code = str(record.get("source_subsector_code", ""))
        ticker = str(record.get("ticker", "")).upper()
        if code and ticker and record.get("manual_product_entity_additions"):
            grouped[code][ticker].append(record)
    return {code: dict(ticker_map) for code, ticker_map in grouped.items()}


def records_from_named_product(config: dict[str, Any], row: dict[str, Any]) -> list[dict[str, str]]:
    """Use current named-product rows as baseline entities."""
    entity_name = clean_entity_name(row.get("product_name", ""))
    if not entity_name:
        return []
    confidence = safe_float(row.get("confidence"), 0.70)
    if row.get("source_type") in {"source_backed_lane_catalog", "lane_definition_fallback"}:
        confidence = min(confidence, 0.72)
    return [
        build_entity_record(
            config=config,
            base=row,
            entity_name=entity_name,
            entity_description=row.get("product_description", ""),
            entity_granularity=granularity_for_entity(entity_name, row.get("granularity_level", "product_family")),
            entity_source_type=row.get("source_type", "named_product_layer"),
            extraction_method=row.get("extraction_method", "named_product_layer"),
            confidence=confidence,
            evidence_path=row.get("evidence_path", ""),
            evidence_snippet=row.get("evidence_snippet", ""),
            matched_terms=row.get("matched_terms", ""),
            source_url=source_url_for_base(row),
            review_flag=row.get("review_flag", ""),
        )
    ]


def records_from_official_site_product(
    config: dict[str, Any],
    product: dict[str, Any],
    company_rows: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Convert official site supplement products into entity records."""
    entity_name = clean_entity_name(product.get("product_name", ""))
    if not entity_name:
        return []
    base = best_base_row_for_official_product(product, company_rows)
    return [
        build_entity_record(
            config=config,
            base=base,
            entity_name=entity_name,
            entity_description=description_for_entity(entity_name, product.get("product_description", "") or product.get("evidence_snippet", "")),
            entity_granularity=granularity_for_entity(entity_name, product.get("granularity_level", "")),
            entity_source_type="official_company_product_page",
            extraction_method="official_site_product_supplement",
            confidence=max(0.78, safe_float(product.get("confidence"), 0.78)),
            evidence_path=product.get("evidence_path", ""),
            evidence_snippet=product.get("evidence_snippet", ""),
            matched_terms=product.get("matched_terms", ""),
            source_url=product.get("source_url", ""),
            review_flag="official_site_entity",
        )
    ]


def records_from_official_catalog_record(
    config: dict[str, Any],
    record: dict[str, Any],
    company_rows: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Extract multiple product entities from one official product page record."""
    base = best_base_row_for_official_record(record, company_rows)
    output = []
    candidates = split_field(record.get("product_name_candidates", ""))[:12]
    candidates.extend(extract_text_entities(record.get("evidence_snippet", ""), record.get("matched_terms", "")))

    text = read_relative_text(record.get("cache_text_path", ""))
    if text:
        candidates.extend(extract_text_entities(text[:12000], record.get("matched_terms", "")))

    for candidate in candidates:
        entity_name = clean_entity_name(candidate)
        if not entity_name:
            continue
        output.append(
            build_entity_record(
                config=config,
                base=base,
                entity_name=entity_name,
                entity_description=description_for_entity(entity_name, text or record.get("evidence_snippet", "")),
                entity_granularity=granularity_for_entity(entity_name, ""),
                entity_source_type="official_company_product_page",
                extraction_method="official_product_page_candidate_extraction",
                confidence=official_candidate_confidence(record, entity_name),
                evidence_path=record.get("cache_text_path", ""),
                evidence_snippet=snippet_around(text or record.get("evidence_snippet", ""), entity_name),
                matched_terms=record.get("matched_terms", ""),
                source_url=record.get("source_url", ""),
                review_flag="official_candidate_entity",
            )
        )
    return output


def records_from_manual_product_review(
    config: dict[str, Any],
    review: dict[str, Any],
    company_rows: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Convert human-reviewed product additions into product-entity rows."""
    base = best_base_row_for_manual_review(review, company_rows)
    source_urls = str(review.get("manual_source_urls", ""))
    source_url = split_field(source_urls)[0] if split_field(source_urls) else source_urls
    evidence_text = " | ".join(
        value
        for value in [
            str(review.get("manual_product_entity_additions", "")),
            str(review.get("manual_revenue_source_override", "")),
            str(review.get("manual_comparable_notes", "")),
            str(review.get("manual_reviewer_notes", "")),
        ]
        if value
    )
    description_text = " | ".join(
        value
        for value in [
            str(review.get("manual_product_entity_additions", "")),
            str(review.get("manual_revenue_source_override", "")),
        ]
        if value
    )
    output = []
    for candidate in split_manual_review_entities(review.get("manual_product_entity_additions", "")):
        entity_name = clean_entity_name(candidate)
        if not entity_name:
            continue
        output.append(
            build_entity_record(
                config=config,
                base=base,
                entity_name=entity_name,
                entity_description=description_for_entity(entity_name, description_text),
                entity_granularity=granularity_for_entity(entity_name, "named_product_or_platform"),
                entity_source_type="manual_review_product_entity",
                extraction_method="manual_accuracy_review_product_entity_override",
                confidence=0.92,
                evidence_path=str(review.get("source_file", "")),
                evidence_snippet=snippet_around(evidence_text, entity_name) or evidence_text,
                source_url=source_url,
                matched_terms=entity_name,
                review_flag="manual_review_entity_verified",
            )
        )
    return output


def filter_manual_removed_entities(
    records: list[dict[str, str]],
    reviews: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Remove entity rows explicitly rejected by manual product review."""
    removal_names = {
        normalized_name
        for review in reviews
        for name in split_manual_review_entities(review.get("manual_product_entity_removals", ""))
        for normalized_name in expanded_manual_removal_names(name)
    }
    if not removal_names:
        return records
    return [
        record
        for record in records
        if normalize_text(record.get("entity_name", "")) not in removal_names
        and normalize_text(record.get("cleaned_entity_name", "")) not in removal_names
    ]


def split_manual_review_entities(value: Any) -> list[str]:
    """Split human-entered product/entity lists without disturbing pipe-only fields elsewhere."""
    return [part.strip() for part in re.split(r"[|;]", str(value or "")) if part.strip()]


def expanded_manual_removal_names(value: Any) -> set[str]:
    """Return normalized removal terms, including parenthetical-stripped variants."""
    raw = str(value or "").strip()
    if not raw:
        return set()
    stripped = re.sub(r"\s*\([^)]*\)", "", raw).strip()
    return {normalize_text(item) for item in {raw, stripped} if item}


def best_base_row_for_manual_review(
    review: dict[str, Any],
    company_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return the best named-product row to anchor a manual entity addition."""
    if company_rows:
        return best_base_row(
            company_rows,
            str(review.get("manual_product_entity_additions", "")),
            str(review.get("manual_revenue_source_override", "")),
            str(review.get("manual_comparable_notes", "")),
        )
    return {
        "ticker": str(review.get("ticker", "")).upper(),
        "company_name": str(review.get("company_name", "")),
        "company_id": "",
        "product_lane": "",
        "product_lane_label": "",
        "revenue_source_rank": "",
        "revenue_source_name": "",
        "mapped_revenue_display": "",
        "mapped_revenue_percent": "",
        "product_name": "Manual reviewed product entities",
        "product_description": str(review.get("manual_product_entity_additions", "")),
    }


def records_from_text_candidates(
    config: dict[str, Any],
    row: dict[str, Any],
    text: str,
    extraction_method: str,
) -> list[dict[str, str]]:
    """Extract model/SKU/platform-like entities from snippets."""
    output = []
    for candidate in extract_text_entities(text, row.get("matched_terms", "")):
        entity_name = clean_entity_name(candidate)
        if not entity_name or normalize_text(entity_name) == normalize_text(row.get("product_name", "")):
            continue
        output.append(
            build_entity_record(
                config=config,
                base=row,
                entity_name=entity_name,
                entity_description=description_for_entity(entity_name, text),
                entity_granularity=granularity_for_entity(entity_name, ""),
                entity_source_type="text_extracted_product_entity",
                extraction_method=extraction_method,
                confidence=0.72,
                evidence_path=row.get("evidence_path", ""),
                evidence_snippet=snippet_around(text, entity_name),
                matched_terms=row.get("matched_terms", ""),
                source_url=source_url_for_base(row),
                review_flag="text_extracted_entity_review_recommended",
            )
        )
    return output


def extract_text_entities(text: str, matched_terms: str = "") -> list[str]:
    """Extract product-like entities from text using conservative patterns."""
    text = compact_text(text)
    candidates = []
    for term in KNOWN_PRODUCT_TERMS:
        if re.search(rf"\b{re.escape(term)}\b", text):
            candidates.append(term)
    candidates.extend(match.group(0) for match in PRODUCT_PHRASE_PATTERN.finditer(text))
    for match in MODEL_TOKEN_PATTERN.finditer(text):
        token = match.group(0)
        if context_has_product_signal(text, match.start(), match.end(), matched_terms):
            candidates.append(token)
    return dedupe_values(candidates)


def context_has_product_signal(text: str, start: int, end: int, matched_terms: str) -> bool:
    """Return whether a model-like token is near product context."""
    window = text[max(0, start - 120) : min(len(text), end + 140)].lower()
    if any(term.lower() in window for term in split_field(matched_terms) if len(term) >= 3):
        return True
    return any(word in window for word in PRODUCT_TYPE_WORDS)


def build_entity_record(
    *,
    config: dict[str, Any],
    base: dict[str, Any],
    entity_name: str,
    entity_description: str,
    entity_granularity: str,
    entity_source_type: str,
    extraction_method: str,
    confidence: float,
    evidence_path: str,
    evidence_snippet: str,
    source_url: str,
    matched_terms: str,
    review_flag: str,
) -> dict[str, str]:
    """Build one flat product entity row."""
    row = {
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "ticker": base.get("ticker", "").upper(),
        "company_name": base.get("company_name", ""),
        "company_id": base.get("company_id", ""),
        "product_lane": base.get("product_lane", ""),
        "product_lane_label": base.get("product_lane_label", ""),
        "revenue_source_rank": str(base.get("revenue_source_rank", "")),
        "revenue_source_name": base.get("revenue_source_name", ""),
        "mapped_revenue_display": base.get("mapped_revenue_display", ""),
        "mapped_revenue_percent": str(base.get("mapped_revenue_percent", "") or ""),
        "parent_product_name": base.get("product_name", ""),
        "parent_product_description": base.get("product_description", ""),
        "product_entity_key": product_entity_key(base.get("ticker", "").upper(), entity_name, base.get("product_name", ""), source_url),
        "entity_name": entity_name,
        "normalized_entity_name": normalize_text(entity_name),
        "entity_description": compact_text(entity_description)[:700],
        "entity_granularity": entity_granularity,
        "entity_source_type": entity_source_type,
        "extraction_method": extraction_method,
        "confidence": f"{confidence:.2f}",
        "evidence_path": evidence_path,
        "evidence_snippet": compact_text(evidence_snippet)[:800],
        "source_url": source_url,
        "matched_terms": matched_terms,
        "review_flag": review_flag,
    }
    row.update(clean_entity_record(row))
    return row


def build_payload(config: dict[str, Any], records: list[dict[str, str]]) -> dict[str, Any]:
    """Build JSON payload for a subsector."""
    return {
        "layer_id": f"{config['code']}_{slugify(config['label'])}_product_entity_layer_v1",
        "status": "generated",
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "company_count": len({row["ticker"] for row in records}),
        "product_entity_record_count": len(records),
        "entity_granularity_counts": dict(Counter(row["entity_granularity"] for row in records).most_common()),
        "entity_source_type_counts": dict(Counter(row["entity_source_type"] for row in records).most_common()),
        "entity_cleaning_class_counts": dict(Counter(row["entity_cleaning_class"] for row in records).most_common()),
        "entity_cleaning_decision_counts": dict(Counter(row["entity_cleaning_decision"] for row in records).most_common()),
        "records": records,
    }


def clean_entity_record(row: dict[str, str]) -> dict[str, str]:
    """Return local or LLM override cleaning fields for an entity row."""
    local_cleaning = local_entity_cleaning(row)
    overrides = load_entity_cleaning_overrides()
    override = overrides.get(row.get("product_entity_key", "")) or overrides.get(semantic_entity_key(row))
    if override:
        cleaned_name = clean_entity_name(override.get("cleaned_entity_name", "")) or row.get("entity_name", "")
        override_cleaning = {
            "cleaned_entity_name": cleaned_name,
            "entity_cleaning_class": override.get("entity_cleaning_class", "reject_noise_or_manual_review"),
            "entity_cleaning_decision": override.get("entity_cleaning_decision", "reject_or_review"),
            "entity_cleaning_confidence": override.get("entity_cleaning_confidence", "0.50"),
            "entity_cleaning_method": override.get("entity_cleaning_method", "openai_entity_cleaning_override"),
            "entity_cleaning_reason": compact_text(override.get("entity_cleaning_reason", "")),
        }
        if unsafe_llm_cleaning_upgrade(row, local_cleaning, override_cleaning):
            local_cleaning["entity_cleaning_reason"] += " LLM upgrade was ignored by safety guard."
        else:
            return override_cleaning

    cleaning = local_cleaning
    return {
        "cleaned_entity_name": cleaning["cleaned_entity_name"],
        "entity_cleaning_class": cleaning["entity_cleaning_class"],
        "entity_cleaning_decision": cleaning["entity_cleaning_decision"],
        "entity_cleaning_confidence": f"{cleaning['entity_cleaning_confidence']:.2f}",
        "entity_cleaning_method": "local_structured_entity_cleaner",
        "entity_cleaning_reason": cleaning["entity_cleaning_reason"],
    }


def local_entity_cleaning(row: dict[str, str]) -> dict[str, Any]:
    """Conservative local cleaning fallback before LLM overrides."""
    name = row.get("entity_name", "")
    normalized = normalize_text(name)
    granularity = row.get("entity_granularity", "")
    source_type = row.get("entity_source_type", "")
    cleaned_name = name

    if NON_PRODUCT_ENTITY_NOISE_PATTERN.search(name):
        return cleaning_payload(cleaned_name, "non_product_revenue_or_accounting_noise", "reject_or_review", 0.88, "Accounting, revenue-recognition, KPI, geography/customer, or reviewer-note text is not a product entity.")
    if normalized in GENERIC_ENTITY_NAMES or any(marker in normalized for marker in GENERIC_PHRASE_MARKERS):
        return cleaning_payload(cleaned_name, "marketing_or_page_title", "reject_or_review", 0.80, "Generic or marketing-like page text.")
    if granularity == "business_line_or_generic_product":
        return cleaning_payload(cleaned_name, "business_line_or_segment", "hide_from_final_summary", 0.72, "Business-line label, not a concrete product entity.")
    if is_technology_spec_name(name):
        return cleaning_payload(cleaned_name, "technology_spec_or_feature", "hide_from_final_summary", 0.72, "Looks like a technical standard, format, or feature rather than a company product.")
    if any(term.lower() == name.lower() for term in KNOWN_PRODUCT_TERMS) or granularity == "model_or_sku":
        return cleaning_payload(cleaned_name, "real_product_or_sku", "keep", 0.74, "Model/SKU-like product entity.")
    if granularity == "named_product_or_platform":
        return cleaning_payload(cleaned_name, "platform_or_software", "keep", 0.76, "Named platform, software, architecture, or product system.")
    if granularity == "product_family":
        decision = "keep_as_family"
        confidence = 0.72 if source_type == "official_company_product_page" else 0.68
        return cleaning_payload(cleaned_name, "product_family", decision, confidence, "Product-family entity.")
    return cleaning_payload(cleaned_name, "reject_noise_or_manual_review", "reject_or_review", 0.55, "Unclear product entity; manual review recommended.")


def cleaning_payload(
    cleaned_name: str,
    entity_class: str,
    decision: str,
    confidence: float,
    reason: str,
) -> dict[str, Any]:
    """Build local cleaner payload."""
    return {
        "cleaned_entity_name": cleaned_name,
        "entity_cleaning_class": entity_class,
        "entity_cleaning_decision": decision,
        "entity_cleaning_confidence": confidence,
        "entity_cleaning_reason": reason,
    }


def is_technology_spec_name(name: str) -> bool:
    """Return whether a candidate is likely a spec/feature rather than product name."""
    normalized = normalize_text(name)
    if normalized in {
        "av1",
        "aec q100",
        "csi 2",
        "ipc1752",
        "int8",
        "fp8",
        "mipi",
        "nvfp4",
        "ddr3",
        "ddr4",
        "ddr5",
        "lpddr4",
        "lpddr5",
        "rldram3",
        "sata3",
    }:
        return True
    if re.fullmatch(r"\d+(?:\.\d+)?t\+?(?:\s+switching\s+architectures?)?", normalized):
        return True
    if re.fullmatch(r"(?:pcie|usb|wifi|wi fi|bluetooth|ethernet)\s*\d*(?:\.\d+)?", normalized):
        return True
    return False


def unsafe_llm_cleaning_upgrade(row: dict[str, str], local_cleaning: dict[str, Any], override: dict[str, str]) -> bool:
    """Prevent weak LLM upgrades from specs/noise into product rows."""
    local_class = local_cleaning.get("entity_cleaning_class", "")
    override_class = override.get("entity_cleaning_class", "")
    override_decision = override.get("entity_cleaning_decision", "")
    confidence = safe_float(override.get("entity_cleaning_confidence"), 0)
    if local_class == "technology_spec_or_feature" and override_decision in KEEP_CLEANING_DECISIONS:
        if override_class != "real_product_or_sku" or confidence < 0.88:
            return True
    if local_class == "business_line_or_segment" and override_decision in {"keep", "keep_rename"} and confidence < 0.88:
        return True
    return False


def product_entity_key(ticker: str, entity_name: str, parent_product_name: str, source_url: str) -> str:
    """Build a stable key for LLM cleaning overrides."""
    return stable_id(
        normalize_text(ticker),
        normalize_text(entity_name),
        normalize_text(parent_product_name),
        normalize_text(source_url),
    )


def semantic_entity_key(row: dict[str, str]) -> str:
    """Build a reusable key for same-company, same-name LLM cleaning decisions."""
    ticker = normalize_text(row.get("ticker", ""))
    entity_name = normalize_text(row.get("entity_name", ""))
    if not ticker or not entity_name:
        return ""
    return f"semantic:{ticker}:{entity_name}"


def load_entity_cleaning_overrides() -> dict[str, dict[str, str]]:
    """Load LLM entity cleaning overrides once."""
    global ENTITY_CLEANING_OVERRIDES
    if ENTITY_CLEANING_OVERRIDES is not None:
        return ENTITY_CLEANING_OVERRIDES
    path = SECTOR_DIR / "outputs" / "product_entity_llm_cleaning_overrides.json"
    if not path.exists():
        ENTITY_CLEANING_OVERRIDES = {}
        return ENTITY_CLEANING_OVERRIDES
    payload = load_json(path)
    overrides: dict[str, dict[str, str]] = {}
    for record in payload.get("records", []):
        exact_key = record.get("product_entity_key", "")
        if exact_key:
            overrides[exact_key] = record
        semantic_key = semantic_entity_key(record)
        if semantic_key:
            overrides.setdefault(semantic_key, record)
    ENTITY_CLEANING_OVERRIDES = overrides
    return ENTITY_CLEANING_OVERRIDES


def best_base_row_for_official_product(product: dict[str, Any], company_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Find the closest named layer row to anchor an official product entity."""
    return best_base_row(
        company_rows,
        product.get("product_name", ""),
        product.get("matched_terms", ""),
        product.get("product_lane_label", ""),
    )


def best_base_row_for_official_record(record: dict[str, Any], company_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Find the closest named layer row to anchor an official catalog record."""
    return best_base_row(
        company_rows,
        f"{record.get('product_name_candidates', '')} {record.get('matched_existing_products', '')}",
        record.get("matched_terms", ""),
        record.get("matched_categories", ""),
    )


def best_base_row(company_rows: list[dict[str, Any]], name_text: str, terms: str, lane_text: str) -> dict[str, Any]:
    """Find a reasonable parent row for an extracted entity."""
    if not company_rows:
        return {}
    query = normalize_text(f"{name_text} {terms} {lane_text}")
    best = company_rows[0]
    best_score = -1
    for row in company_rows:
        parts = normalize_text(
            " ".join(
                [
                    row.get("product_name", ""),
                    row.get("matched_terms", ""),
                    row.get("product_lane_label", ""),
                    row.get("product_description", ""),
                ]
            )
        )
        score = token_overlap_score(query, parts)
        if score > best_score:
            best = row
            best_score = score
    return best


def dedupe_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe entity rows while keeping the strongest source."""
    by_key: dict[tuple[str, str], dict[str, str]] = {}
    for record in records:
        key = (record.get("ticker", ""), record.get("normalized_entity_name", ""))
        if not key[0] or not key[1]:
            continue
        current = by_key.get(key)
        if current is None or entity_sort_key(record) < entity_sort_key(current):
            by_key[key] = record
    return list(by_key.values())


def limit_company_records(records: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    """Limit records per company after ranking by source quality."""
    return sorted(records, key=entity_sort_key)[:limit]


def entity_sort_key(record: dict[str, str]) -> tuple[int, int, int, float, str]:
    """Sort entities by specificity and source quality."""
    decision_rank = {
        "keep": 1,
        "keep_rename": 1,
        "keep_as_family": 2,
        "hide_from_final_summary": 5,
        "reject_or_review": 6,
    }.get(record.get("entity_cleaning_decision", ""), 3)
    source_rank = {
        "official_company_product_page": 1,
        "revenue_product_record": 2,
        "important_product_name": 3,
        "text_extracted_product_entity": 4,
        "matched_term_expansion": 5,
        "source_backed_lane_catalog": 6,
        "lane_definition_fallback": 7,
    }.get(record.get("entity_source_type", ""), 8)
    granularity_rank = {
        "model_or_sku": 1,
        "named_product_or_platform": 2,
        "product_family": 3,
        "service_line": 4,
        "business_line_or_generic_product": 5,
        "lane_definition_fallback": 6,
    }.get(record.get("entity_granularity", ""), 9)
    return (
        decision_rank,
        granularity_rank,
        source_rank,
        -safe_float(record.get("confidence"), 0),
        record.get("cleaned_entity_name") or record.get("entity_name", ""),
    )


def record_sort_key(record: dict[str, str]) -> tuple[str, int, int, str]:
    """Stable sort for output rows."""
    return (
        record.get("ticker", ""),
        int(record.get("revenue_source_rank") or 99) if str(record.get("revenue_source_rank", "")).isdigit() else 99,
        {
            "model_or_sku": 1,
            "named_product_or_platform": 2,
            "product_family": 3,
            "service_line": 4,
            "business_line_or_generic_product": 5,
            "lane_definition_fallback": 6,
        }.get(record.get("entity_granularity", ""), 9),
        record.get("entity_name", ""),
    )


def official_candidate_confidence(record: dict[str, Any], entity_name: str) -> float:
    """Return confidence for official candidate extraction."""
    score = safe_float(record.get("page_score"), 0)
    base = 0.78 if score >= 0.5 else 0.70
    if granularity_for_entity(entity_name, "") in {"model_or_sku", "named_product_or_platform"}:
        base += 0.06
    return min(0.92, base)


def granularity_for_entity(entity_name: str, fallback: str) -> str:
    """Classify product entity granularity."""
    if fallback and fallback not in {"product_family", "lane_definition_fallback"}:
        return fallback
    normalized = normalize_text(entity_name)
    if MODEL_TOKEN_PATTERN.fullmatch(entity_name.replace(" ", "-")) or any(term.lower() == entity_name.lower() for term in KNOWN_PRODUCT_TERMS):
        return "model_or_sku"
    if is_specific_electronic_component_category(entity_name):
        return "named_product_or_platform"
    if any(word in normalized for word in ["platform", "system", "architecture", "software", "suite"]):
        return "named_product_or_platform"
    if any(word in normalized.split() for word in PRODUCT_TYPE_WORDS):
        return "product_family"
    return fallback or "product_family"


def is_specific_electronic_component_category(entity_name: str) -> bool:
    """Return whether a category is specific enough to support product drill-down."""
    normalized = normalize_text(entity_name)
    if len(normalized.split()) < 2:
        return False
    return any(phrase in normalized for phrase in SPECIFIC_ELECTRONIC_COMPONENT_CATEGORY_PHRASES)


def clean_entity_name(value: str) -> str:
    """Clean and filter extracted entity names."""
    clean = compact_text(value).strip(" .,:;")
    clean = re.sub(r"\s+[-|]\s+.*$", "", clean).strip(" .,:;")
    clean = re.sub(r",\s*(?:these|including|which|that)\b.*$", "", clean, flags=re.IGNORECASE).strip(" .,:;")
    clean = re.sub(r"\.\s+(?:Our|The|These)\b.*$", "", clean).strip(" .,:;")
    clean = re.sub(r"^(?:Center|Segment|Products?|Solutions?|The|Our)\s+(?=[A-Z])", "", clean).strip(" .,:;")
    clean = collapse_repeated_tokens(clean)
    if len(clean) < 2 or len(clean) > 120:
        return ""
    normalized = normalize_text(clean)
    if normalized in GENERIC_ENTITY_NAMES:
        return ""
    if normalized.startswith(("browse ", "download ", "explore ", "get started", "learn ", "view ", "watch ")):
        return ""
    if re.fullmatch(r"fy\d{4}|fiscal year \d{4}|q[1-4]\d{2,4}", normalized):
        return ""
    if re.match(r"^0\d*\b|^0%", clean):
        return ""
    if clean[:1].isdigit() and ("," in clean or "®" in clean) and not any(word in normalized.split() for word in PRODUCT_TYPE_WORDS):
        return ""
    if normalized.startswith(("our ", "the following", "including ")):
        return ""
    if any(marker in normalized for marker in GENERIC_PHRASE_MARKERS):
        return ""
    if sum(ch.isalpha() for ch in clean) < 2:
        return ""
    if len(normalized.split()) > 10 and not any(term.lower() in normalized for term in KNOWN_PRODUCT_TERMS):
        return ""
    return clean


def collapse_repeated_tokens(value: str) -> str:
    """Collapse candidates like 'CPUs CPUs' into 'CPUs'."""
    tokens = value.split()
    if len(tokens) >= 2 and len({token.lower() for token in tokens}) == 1:
        return tokens[0]
    output = []
    for token in tokens:
        if output and output[-1].lower() == token.lower():
            continue
        output.append(token)
    return " ".join(output)


def description_for_entity(entity_name: str, text: str) -> str:
    """Build a concise entity description from nearby text."""
    snippet = snippet_around(text, entity_name, radius=420)
    if not snippet:
        return f"{entity_name} is a product entity in the company's technology portfolio."
    return concise_description(entity_name, snippet)


def concise_description(entity_name: str, text: str) -> str:
    """Compress nearby product text into one readable sentence."""
    text = compact_text(text)
    text = re.sub(r"\b(?:LEARN MORE|READ MORE|VIEW PRODUCT|DOWNLOAD|CONTACT US)\b", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" -|,;:")
    if not text:
        return f"{entity_name} is a product entity in the company's technology portfolio."

    parts = split_sentences(text)
    normalized_name = normalize_text(entity_name)
    clean_parts = [part for part in parts if not starts_with_broken_fragment(part)]
    selected = ""
    for part in clean_parts:
        if normalized_name and normalized_name in normalize_text(part):
            selected = part
            break
    if not selected:
        for part in clean_parts:
            if any(word in normalize_text(part).split() for word in PRODUCT_TYPE_WORDS):
                selected = part
                break
    if not selected:
        selected = clean_parts[0] if clean_parts else ""

    selected = selected.strip(" -|,;:")
    if selected and normalize_text(entity_name) not in normalize_text(selected) and len(selected) < 170:
        selected = f"{entity_name}: {selected}"

    selected = selected[:260].rsplit(" ", 1)[0] if len(selected) > 260 else selected
    selected = selected.strip(" -|,;:")
    if selected and selected[-1] not in ".!?":
        selected += "."
    return selected or f"{entity_name} is a product entity in the company's technology portfolio."


def starts_with_broken_fragment(value: str) -> bool:
    """Return whether a sentence looks like it starts mid-word from a web snippet."""
    clean = str(value or "").strip()
    if not clean:
        return True
    first = clean.split()[0].strip(" ,;:.")
    if not first:
        return True
    return first[0].islower() and first.lower() not in PRODUCT_TYPE_WORDS


def split_sentences(text: str) -> list[str]:
    """Split compact text into plausible product-description sentences."""
    normalized = re.sub(r"\s+", " ", str(text or "")).strip()
    if not normalized:
        return []
    parts = re.split(r"(?<=[.!?])\s+|\s{2,}|\s+[|•]\s+", normalized)
    output = []
    for part in parts:
        clean = part.strip(" -|,;:")
        if len(clean) >= 28:
            output.append(clean)
    if output:
        return output
    return [normalized[:260]]


def snippet_around(text: str, needle: str, radius: int = 260) -> str:
    """Return a compact snippet around a candidate name."""
    text = compact_text(text)
    lower = text.lower()
    index = lower.find(str(needle or "").lower())
    if index < 0:
        return text[: min(len(text), radius * 2)]
    return text[max(0, index - radius) : min(len(text), index + len(needle) + radius)]


def row_text(row: dict[str, Any]) -> str:
    """Combine text fields useful for entity extraction."""
    return " ".join(
        [
            str(row.get("product_name", "")),
            str(row.get("product_description", "")),
            str(row.get("evidence_snippet", "")),
            str(row.get("matched_terms", "")),
        ]
    )


def group_official_records(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group official catalog records by ticker."""
    output: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        ticker = record.get("ticker", "").upper()
        if ticker:
            output[ticker].append(record)
    return output


def source_url_for_base(base: dict[str, Any], fallback: str = "") -> str:
    """Return a source URL for a named product/revenue row when available."""
    direct = str(base.get("source_url", "") or "").strip()
    if direct:
        return direct
    evidence_source_id = str(base.get("evidence_source_id", "") or "").strip()
    if evidence_source_id:
        url = load_sec_source_url_by_id().get(evidence_source_id, "")
        if url:
            return url
    return fallback


def load_sec_source_url_by_id() -> dict[str, str]:
    """Load SEC filing source id to official URL mapping."""
    global SEC_SOURCE_URL_BY_ID
    if SEC_SOURCE_URL_BY_ID is not None:
        return SEC_SOURCE_URL_BY_ID
    index: dict[str, str] = {}
    for config in SUBSECTORS:
        inventory_path = config["dir"] / "inputs" / "sec_filing_inventory.json"
        if not inventory_path.exists():
            continue
        payload = load_json(inventory_path)
        for company in payload.get("companies", []):
            for filing in company.get("filings", []):
                source_id = str(filing.get("source_id", "") or "")
                filing_url = str(filing.get("filing_url", "") or "")
                if source_id and filing_url:
                    index[source_id] = filing_url
    SEC_SOURCE_URL_BY_ID = index
    return index


def token_overlap_score(left: str, right: str) -> int:
    """Count token overlap between two normalized strings."""
    left_tokens = {token for token in left.split() if len(token) >= 3}
    right_tokens = {token for token in right.split() if len(token) >= 3}
    return len(left_tokens & right_tokens)


def read_relative_text(path_value: str) -> str:
    """Read a BASE_DIR-relative text file when available."""
    if not path_value:
        return ""
    path = BASE_DIR / path_value
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def split_field(value: Any) -> list[str]:
    """Split a pipe-delimited field."""
    return [part.strip() for part in str(value or "").split("|") if part.strip()]


def dedupe_values(values: list[str]) -> list[str]:
    """Dedupe strings by normalized text."""
    output = []
    seen = set()
    for value in values:
        clean = clean_entity_name(value)
        key = normalize_text(clean)
        if clean and key not in seen:
            seen.add(key)
            output.append(clean)
    return output


def normalize_text(value: str) -> str:
    """Normalize text for dedupe/search."""
    value = str(value or "").lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def compact_text(value: Any) -> str:
    """Return compact one-line text."""
    return " ".join(str(value or "").split())


def slugify(value: str) -> str:
    """Make a stable slug."""
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def stable_id(*parts: str) -> str:
    """Return a stable short hash."""
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def safe_float(value: Any, default: float = 0.0) -> float:
    """Parse a float safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_optional_json(path: Path) -> dict[str, Any]:
    """Load optional JSON."""
    if not path.exists():
        return {}
    return load_json(path)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-entity-records-per-company", type=int, default=60)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_product_entity_layers(max_entity_records_per_company=args.max_entity_records_per_company)
    print("Product entity layers written.")
    print(
        f"{payload['company_count']} companies; "
        f"{payload['product_entity_record_count']} product entity records"
    )
    for summary in payload["subsector_summaries"]:
        print(
            f"{summary['subsector_code']} {summary['subsector_label']}: "
            f"{summary['product_entity_record_count']} records"
        )


if __name__ == "__main__":
    main()
