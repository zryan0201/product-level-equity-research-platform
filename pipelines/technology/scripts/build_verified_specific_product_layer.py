"""Build a high-precision, product-level truth layer from official page evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    BASE_DIR,
    CONTINUOUS_OUTPUT_DIR,
    SERVING_DB_PATH,
    bounded,
    connect_read_only,
    normalize_text,
    read_csv,
    read_json,
    safe_float,
    stable_id,
    utc_now,
    write_csv,
    write_json,
)
from official_product_structure import exact_product_phrase, extract_structured_products


HARDWARE_DIR = BASE_DIR / "technology" / "sectors" / "101020_technology_hardware_and_equipment" / "outputs"
SOFTWARE_DIR = BASE_DIR / "technology" / "sectors" / "101010_software_and_computer_services" / "outputs"
SUPPLEMENT_PATHS = [
    HARDWARE_DIR / "official_site_product_supplement_catalog.json",
    SOFTWARE_DIR / "official_site_product_supplement_catalog.json",
]
SOURCE_MANIFEST_PATHS = [
    HARDWARE_DIR / "official_product_source_cache_manifest.json",
    SOFTWARE_DIR / "official_product_source_cache_manifest.json",
]
PAGE_CATALOG_PATH = HARDWARE_DIR / "official_company_product_page_catalog.json"

TRUTH_FIELDS = [
    "verified_product_id",
    "ticker",
    "company_name",
    "company_in_universe",
    "product_name",
    "normalized_product_name",
    "aliases",
    "entity_type",
    "product_family",
    "reported_segment_guess",
    "revenue_source_rank",
    "revenue_source_name",
    "revenue_usd_millions",
    "revenue_percent",
    "description",
    "description_status",
    "source_url",
    "source_domain",
    "evidence_source_tier",
    "candidate_origins",
    "official_source_verified",
    "official_text_exact_match",
    "ownership_evidence",
    "product_detail_url",
    "structural_evidence_path",
    "local_evidence_path",
    "evidence_quote",
    "evidence_count",
    "verification_method",
    "truth_score",
    "verification_status",
    "existing_canonical_product_id",
    "existing_entity_class",
    "first_seen_at",
    "last_verified_at",
    "extractor_version",
]

REVIEW_FIELDS = TRUTH_FIELDS + [
    "review_id",
    "review_reason",
    "review_question",
    "human_decision",
    "reviewed_product_name",
    "reviewed_entity_type",
    "human_note",
    "reviewed_at",
]

AUDIT_FIELDS = ["metric", "value", "target", "status", "note"]
COVERAGE_FIELDS = [
    "ticker",
    "company_name",
    "verified_specific_product_count",
    "verified_model_or_sku_count",
    "verified_named_product_count",
    "official_product_page_count",
    "coverage_status",
    "priority",
    "next_machine_action",
    "verified_product_examples",
]
EXTRACTOR_VERSION = "verified_specific_product_truth_v2"

PRODUCT_CONTEXT = re.compile(
    r"\b(product|model|series|platform|processor|controller|module|system|device|chip|sensor|server|"
    r"switch|transceiver|laser|antenna|software|application|tool|equipment|card|drive|camera)s?\b",
    re.I,
)
NEGATIVE_CONTEXT = re.compile(
    r"\b(certification|certified|compliance|compliant|protocol|standard|frequency|band|rated|rating|"
    r"specification|supports?|compatible|requirement|environmental)\b",
    re.I,
)
MARKETING_TEXT = re.compile(
    r"\b(accelerate|announc|built for|comprehensive|contact|discover|experience|future of|learn more|"
    r"next generation|revolutioniz|solutions for|transform|unleash|why choose|how .+ transforms?|"
    r"applications? for|improving .+ productivity|design trends?|road map|ask the experts?|"
    r"files privacy|global footprint|new era of|meets high performance)\b",
    re.I,
)
GENERIC_NAME = re.compile(
    r"^(products?|solutions?|services?|platforms?|software|hardware|technology|portfolio|applications?|"
    r"compute som|system in package|sip solutions?|compute modules?|embedded iot solutions?|"
    r"these .+|other .+|out of scope|segment|learn more|read more)$",
    re.I,
)
NON_PRODUCT_EXACT = re.compile(
    r"^(covid[- ]?19|i2c|i3c|m2m|pam4|rf4ce|u2f|v2x|co2|bf3|eal\d+|tcl\d+|"
    r"ip\d{2,3}[a-z]?|ipx\d+|iso\d+|mpeg[- ]?\d+|ddr\d+(?:[- ]?\d+)?|"
    r"cat[- ]?\d+|nb\d+|gsm\d+|egsm\d+|dcs\d+|pcs\d+|lte|5g|4g|wifi|wi fi|bluetooth)$",
    re.I,
)
MODEL_TOKEN = re.compile(r"\b(?=[A-Z0-9-]{3,30}\b)(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*\d)[A-Z0-9]+(?:-[A-Z0-9]+)*\b")

PRODUCT_TYPE_WORDS = {
    "accelerator", "adapter", "amplifier", "antenna", "board", "cable", "camera", "chip", "chipset",
    "connector", "controller", "cpu", "device", "drive", "equipment", "fpga", "gpu", "ic", "inverter",
    "ip", "laser", "memory", "module", "platform", "processor", "sensor", "server", "software", "soc",
    "ssd", "suite", "switch", "system", "tool", "transceiver",
}
GENERIC_LEADING_WORDS = {
    "advanced", "application", "applications", "autonomous", "automotive", "cable", "capacitive", "chipsets", "client", "cloud", "coaxial", "cognitive", "compute", "computer",
    "consumer", "current", "custom", "data", "datacenter", "digital", "direct", "dram", "e beam", "electronic",
    "embedded", "enterprise", "ethernet", "euv", "fiber", "filtered", "gallium", "handheld", "high", "hybrid", "industrial", "intelligent", "interface",
    "defense", "growth", "low", "mechanical", "memory", "microcontrollers", "military", "multiple", "optical", "power", "printed", "production", "products", "quantum", "rack", "real time", "rotary",
    "safety", "scalable", "secure", "semiconductor", "single", "smart", "software", "stepper", "technology", "ultra", "wafer",
    "wireless",
}
PAGE_OR_CATEGORY_PHRASES = re.compile(
    r"\b(applications?|categories?|communications equipment|consumer applications?|customer support|"
    r"datacenter and communications|design resources?|download center|files|metrology and inspection systems|"
    r"office equipment|optical solutions?|partner solutions?|product selection|products for|software solutions?|"
    r"technical fields|technology equipment|wafer metrology)\b",
    re.I,
)
GENERIC_OR_BROKEN_NAME = re.compile(
    r"\b(architecture advanced|disabled enabled|files privacy|our .+ solutions?|patented software|"
    r"browse all|cots\s+.+\s+style|enables?\s+.+\s+(?:modules?|platforms?|servers?)|faq\s*[-–]|five key|"
    r"role within|search home|these? systems?|this software|this system|"
    r"about the|epyc-\d{3}[a-z]|if applicable|manufacturer$|receives?\s+20\d{2}|revenue if|the versatility|unveiling the|"
    r"what (?:are|is|s)|where .+ helps|enabled platforms?|"
    r"based systems?|conducting system|integrated systems?|mobile systems?|processors?$|antennas?$)\b",
    re.I,
)
WEAK_PAGE_PATH = re.compile(r"/(about|applications?|blog|events?|news|press|resources?|solutions?)/", re.I)
MEASUREMENT_OR_SPEC_TOKEN = re.compile(
    r"^(?:\d+(?:\.\d+)?(?:khz|mhz|ghz|hz|gb|tb|mb|nm|mm|cm|v|mv|w|kw|t)|"
    r"(?:ddr|lpddr|hbm|pcie|usb|wifi|wi-fi|bluetooth|ethernet|sata|nvme|cat|ip|iso|mpeg|gsm|lte|nb)"
    r"[- ]?[a-z0-9.]*|(?:dr|fr|lr|sr)\d+|(?:q?sfp)\d+|pam\d+|sp\d+t|mpo-?\d+|"
    r"d2w|b2b|ap-ar|aes-?\d+|fips\d+(?:\.\d+)?|eal\d+|(?:rs|i2c)-?[a-z0-9.]+|"
    r"(?:an|pcn|pdf|tn)-?\d+|(?:aec-q|so\d+|sod|tson\d+|dfn\d*|bga|csp|qfn|tdfn|to)-?[a-z0-9-]*|socamm\d+|"
    r"[a-z-]*20\d{6}[a-z-]*|"
    r"[345]g|m2m|rf4ce|v2x|covid19|1-?gamma|gd-?\d+[a-z]?|\d{4})$",
    re.I,
)
CODE_NAME_TOKEN = re.compile(r"\b[A-Z]{2,12}(?:-[A-Z0-9]{1,12})+\b")
KNOWN_PRODUCT_MARKS = {
    "adreno", "agentforce", "allegro", "alveo", "ammolyser", "ammo lyser", "apollo", "aries", "arm agi", "astrojet", "axion", "blackwell", "blend platform", "bluefield", "codacache",
    "connectx", "core ultra", "cricut", "cuda", "dataman", "dgx", "dragonwing", "epyc", "flexnoc",
    "geforce", "grace", "gsd", "hgx", "hopper", "hydra rfpc", "instinct", "keyconnect", "leo", "lumos", "m node", "magillem", "megaffi",
    "megafi", "meteorfall", "mimio", "ncore", "nim", "nvlink", "omniconnect", "omniverse", "ovation", "palladyne iq", "pathwave", "purion", "radeon",
    "data 360", "fox", "gemini", "millennium platform", "nero global tracking", "neuroedge", "nova", "optimality intelligent system explorer", "ryzen", "scorpio", "snapdragon",
    "spectrum x", "taurus", "tensilica", "tomahawk", "twinscan", "ultrascale", "versal", "verisium", "virtuoso",
    "tigo ei", "wse", "xeon", "yieldstar", "zeroflap", "zynq",
}
COMMON_TECH_IDENTITIES = {
    "ai", "aiot", "asic", "cxl", "ddr", "dram", "efpga", "ethernet", "euv", "fpga", "gan", "gpu",
    "hbm", "iot", "khz", "lidar", "lora", "ltcc", "mcu", "mimo", "mmwave", "multisensor", "noc", "pcie",
    "rf", "sic", "soc", "socs", "ssd", "sunpower",
}
PRODUCT_MARK_OWNERS = {
    "agentforce": {"CRM"},
    "alveo": {"AMD"},
    "blackwell": {"NVDA"},
    "bluefield": {"NVDA"},
    "blend platform": {"BLND"},
    "ammolyser": {"BMI"},
    "ammo lyser": {"BMI"},
    "arm agi": {"ARM"},
    "connectx": {"NVDA"},
    "cuda": {"NVDA"},
    "dgx": {"NVDA"},
    "data 360": {"CRM"},
    "epyc": {"AMD"},
    "elitebook": {"HPQ"},
    "geforce": {"NVDA"},
    "grace": {"NVDA"},
    "gsd": {"ACLS"},
    "hgx": {"NVDA"},
    "hopper": {"NVDA"},
    "hydra rfpc": {"COHU"},
    "instinct": {"AMD"},
    "gemini": {"OUST"},
    "m node": {"BMI"},
    "meteorfall": {"LHSW"},
    "nvlink": {"NVDA"},
    "nero global tracking": {"LTRX"},
    "nova": {"NVMI"},
    "omniconnect": {"CRDO"},
    "omniverse": {"NVDA"},
    "palladyne iq": {"PDYN"},
    "radeon": {"AMD"},
    "ryzen": {"AMD"},
    "scorpio": {"ALAB"},
    "snapdragon": {"QCOM"},
    "spectrum x": {"NVDA"},
    "taurus": {"ALAB"},
    "tigo ei": {"TYGO"},
    "tensilica": {"CDNS"},
    "millennium platform": {"CDNS"},
    "neuroedge": {"CDNS"},
    "optimality intelligent system explorer": {"CDNS"},
    "verisium": {"CDNS"},
    "virtuoso": {"CDNS"},
    "twinscan": {"ASML"},
    "yieldstar": {"ASML"},
    "zeroflap": {"CRDO"},
    "versal": {"AMD"},
    "xeon": {"INTC"},
    "zynq": {"AMD"},
}
BRAND_NUMBER_IDENTITY = re.compile(
    r"\b(?:[A-Z][A-Za-z]{2,18}|[A-Z]{2,10})(?:\s+[A-Z]{2,10})?\s*[: -]\s*\d{2,6}[A-Za-z]?\b"
)
KNOWN_SERIES_IDENTITY = re.compile(r"\bTWINSCAN\s+(?:EXE|NXE|NXT|XT)\b")
NON_PRODUCT_BRAND_NUMBER_PREFIXES = {
    "aes", "april", "august", "bga", "blog", "ca", "chapter", "copyright", "csp", "december", "february",
    "customernet", "figure", "fips", "fiscal", "january", "july", "june", "march", "may", "mn", "november", "october",
    "ocp", "page", "pcb", "pcn", "pdf", "phone", "qfn", "qtr", "september", "sla", "table", "tbm",
    "tdfn", "to", "ut", "version",
}


def build_verified_specific_product_layer(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
) -> dict[str, Any]:
    """Create verified and review-only products without modifying the serving database."""
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_at = utc_now()
    prior_truth = {
        row["verified_product_id"]: row
        for row in read_csv(output_dir / "verified_specific_product_registry.csv")
        if row.get("verified_product_id")
    }
    prior_review = {
        row["review_id"]: row
        for row in read_csv(output_dir / "specific_product_manual_review_queue.csv")
        if row.get("review_id")
    }
    page_catalog, catalog_by_url, official_domains = load_page_catalog(output_dir)
    candidates = load_source_candidates(output_dir, page_catalog)
    canonical_lookup = load_canonical_lookup(output_dir)
    company_names, revenue_rows = load_db_context(db_path)
    official_source_paths = load_official_source_paths(output_dir)

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        ticker = str(candidate.get("ticker") or "").upper()
        raw_name = str(candidate.get("product_name") or "").strip()
        name = canonicalize_candidate_name(raw_name)
        normalized = normalize_text(name)
        if ticker and normalized:
            grouped[(ticker, normalized)].append(
                {
                    **candidate,
                    "raw_product_name": raw_name,
                    "product_name": name,
                }
            )

    verified_rows: list[dict[str, Any]] = []
    review_rows: list[dict[str, Any]] = []
    rejection_counts: Counter[str] = Counter()
    source_text_cache: dict[str, str] = {}
    for (ticker, normalized), evidence_rows in sorted(grouped.items()):
        best = choose_best_evidence(evidence_rows)
        name = str(best.get("product_name") or "").strip()
        source_url = str(best.get("source_url") or "")
        catalog = catalog_by_url.get(source_url, {})
        local_path = official_source_paths.get(source_url)
        if local_path is None and str(best.get("source_type") or "") in {
            "curated_official_product_page",
            "official_company_product_page",
        }:
            local_path = resolve_local_path(best)
        source_text = read_source_text(local_path, source_text_cache)
        page_title = str(catalog.get("page_title") or "")
        source_domain = normalized_domain(source_url)
        expected_domains = official_domains.get(ticker, set())
        official_domain = is_official_source(
            source_url=source_url,
            source_domain=source_domain,
            expected_domains=expected_domains,
            candidate=best,
        )
        fallback_evidence = " ".join(
            str(best.get(field) or "")
            for field in ("evidence_snippet", "product_description", "entity_description")
        )
        evidence_text = f"{source_text} {fallback_evidence}".strip()
        exact_in_official_text = normalized in normalize_text(source_text) if source_text else False
        exact_in_fallback_evidence = normalized in normalize_text(fallback_evidence) if fallback_evidence else False
        exact_in_text = exact_in_official_text
        if best.get("structural_ownership_evidence") and exact_in_fallback_evidence:
            evidence_quote = extract_evidence_quote(str(best.get("evidence_snippet") or ""), name)
        elif best.get("source_type") == "llm_official_filing_product_candidate" and exact_in_fallback_evidence:
            filing_packet_text = str(best.get("evidence_snippet") or best.get("product_description") or "")
            evidence_quote = extract_evidence_quote(filing_packet_text, name) or extract_evidence_quote(source_text, name)
        else:
            evidence_quote = extract_evidence_quote(evidence_text, name)
        context = evidence_quote or fallback_evidence
        if " with " in f" {normalized} " and "feature spotlight" in normalize_text(context):
            rejection_counts["feature_or_capability_not_atomic_product"] += 1
            continue
        owner_mismatch = known_product_owner_mismatch(ticker, name)
        if owner_mismatch:
            rejection_counts["known_third_party_product_mention"] += 1
            continue
        entity_type, entity_reason = classify_specific_entity(
            name=name,
            source_url=source_url,
            page_title=page_title,
            context=context,
            evidence_rows=evidence_rows,
        )
        slug_match = candidate_slug_match(name, source_url)
        title_match = normalized and normalized in normalize_text(page_title)
        product_path = bool(re.search(r"/(product|platform|system|software|solutions?)(s)?(/|$)", urlparse(source_url).path.lower()))
        context_positive = bool(PRODUCT_CONTEXT.search(context))
        context_negative = bool(NEGATIVE_CONTEXT.search(context))
        weak_page = bool(WEAK_PAGE_PATH.search(urlparse(source_url).path))
        reviewed_signal = any(
            str(row.get("entity_cleaning_method") or "").startswith("llm")
            or str(row.get("source_type") or "").startswith("manual_review")
            for row in evidence_rows
        )
        ownership_evidence = detect_ownership_evidence(
            ticker=ticker,
            name=name,
            entity_type=entity_type,
            source_url=source_url,
            title_match=bool(title_match),
            slug_match=slug_match,
            context=context,
            evidence_rows=evidence_rows,
        )
        score = truth_score(
            official_domain=official_domain,
            exact_in_text=exact_in_text,
            product_path=product_path,
            slug_match=slug_match,
            title_match=title_match,
            context_positive=context_positive,
            context_negative=context_negative,
            entity_type=entity_type,
            evidence_count=len(evidence_rows),
            weak_page=weak_page,
            reviewed_signal=reviewed_signal,
            ownership_proven=bool(ownership_evidence),
        )
        human_reviewed_candidate = any(row.get("source_type") == "manual_review_product_entity" for row in evidence_rows)
        blocking_reason = blocking_product_reason(
            name,
            entity_type,
            official_domain,
            exact_in_text,
            source_url,
            human_reviewed_candidate=human_reviewed_candidate and exact_in_fallback_evidence,
        )
        if blocking_reason:
            rejection_counts[blocking_reason] += 1
            continue
        if (
            score >= 0.82
            and ownership_evidence
            and exact_in_official_text
            and entity_type in {"model_or_sku", "named_product_or_platform"}
        ):
            verification_status = "verified_high"
        elif score >= 0.68:
            verification_status = "review_required"
        else:
            rejection_counts["insufficient_product_level_evidence"] += 1
            continue

        canonical = canonical_lookup.get((ticker, normalized), {})
        revenue = match_revenue_source(ticker, name, revenue_rows)
        product_id = stable_id("verified_product", ticker, normalized)
        prior = prior_truth.get(product_id, {})
        description, description_status = build_clean_description(name, evidence_quote, best)
        row = {
            "verified_product_id": product_id,
            "ticker": ticker,
            "company_name": company_names.get(ticker, str(best.get("company_name") or "")),
            "company_in_universe": str(ticker in company_names).lower(),
            "product_name": name,
            "normalized_product_name": normalized,
            "aliases": " | ".join(sorted({str(item.get("raw_product_name") or item.get("product_name") or "").strip() for item in evidence_rows if item.get("raw_product_name") or item.get("product_name")})),
            "entity_type": entity_type,
            "product_family": best.get("product_lane_label") or catalog.get("matched_categories") or canonical.get("product_lanes", ""),
            "reported_segment_guess": revenue.get("name") or best.get("product_lane_label") or canonical.get("product_lanes", ""),
            "revenue_source_rank": revenue.get("source_rank", ""),
            "revenue_source_name": revenue.get("name", ""),
            "revenue_usd_millions": revenue.get("revenue_usd_millions", ""),
            "revenue_percent": revenue.get("percent", ""),
            "description": description,
            "description_status": description_status,
            "source_url": source_url,
            "source_domain": source_domain,
            "evidence_source_tier": evidence_source_tier(best, source_url),
            "candidate_origins": " | ".join(sorted({str(item.get("candidate_origin") or item.get("source_type") or "") for item in evidence_rows if item.get("candidate_origin") or item.get("source_type")})),
            "official_source_verified": str(official_domain).lower(),
            "official_text_exact_match": str(exact_in_official_text).lower(),
            "ownership_evidence": ownership_evidence,
            "product_detail_url": best.get("product_detail_url", ""),
            "structural_evidence_path": best.get("structural_evidence_path", ""),
            "local_evidence_path": str(local_path) if local_path else "",
            "evidence_quote": evidence_quote[:900],
            "evidence_count": len(evidence_rows),
            "verification_method": "official_page_exact_mention_plus_entity_rules",
            "truth_score": f"{score:.4f}",
            "verification_status": verification_status,
            "existing_canonical_product_id": canonical.get("product_id", ""),
            "existing_entity_class": canonical.get("entity_class", ""),
            "first_seen_at": prior.get("first_seen_at") or generated_at,
            "last_verified_at": generated_at,
            "extractor_version": EXTRACTOR_VERSION,
        }
        if verification_status == "verified_high":
            verified_rows.append(row)
        else:
            review_id = stable_id("specific_review", ticker, normalized, source_url)
            prior_decision = prior_review.get(review_id, {})
            review_rows.append(
                {
                    **row,
                    "review_id": review_id,
                    "review_reason": entity_reason,
                    "review_question": f"Does the official source prove that {name} is a distinct product, model, SKU, or named platform?",
                    "human_decision": prior_decision.get("human_decision", ""),
                    "reviewed_product_name": prior_decision.get("reviewed_product_name", ""),
                    "reviewed_entity_type": prior_decision.get("reviewed_entity_type", ""),
                    "human_note": prior_decision.get("human_note", ""),
                    "reviewed_at": prior_decision.get("reviewed_at", ""),
                }
            )

    verified_rows.sort(key=lambda row: (row["ticker"], row["entity_type"], row["product_name"]))
    review_rows.sort(key=lambda row: (-safe_float(row["truth_score"]), row["ticker"], row["product_name"]))
    write_csv(output_dir / "verified_specific_product_registry.csv", verified_rows, TRUTH_FIELDS)
    write_csv(output_dir / "specific_product_manual_review_queue.csv", review_rows, REVIEW_FIELDS)
    overlay_summary = write_verified_canonical_overlay(
        output_dir=output_dir,
        verified_rows=verified_rows,
        generated_at=generated_at,
    )
    coverage_summary = write_specific_product_coverage(
        output_dir=output_dir,
        verified_rows=verified_rows,
    )

    existing_specific = [
        row
        for row in canonical_lookup.values()
        if row.get("active_status") == "active" and row.get("entity_class") == "specific_product"
    ]
    verified_keys = {(row["ticker"], row["normalized_product_name"]) for row in verified_rows}
    verified_existing = sum((row["ticker"], row["normalized_name"]) in verified_keys for row in existing_specific)
    audit_rows = build_audit_rows(
        verified_rows=verified_rows,
        review_rows=review_rows,
        existing_specific_count=len(existing_specific),
        verified_existing_count=verified_existing,
        company_count=len(company_names),
        rejection_counts=rejection_counts,
    )
    write_csv(output_dir / "verified_specific_product_audit.csv", audit_rows, AUDIT_FIELDS)
    summary = {
        "status": "generated_shadow_truth_layer",
        "generated_at": generated_at,
        "extractor_version": EXTRACTOR_VERSION,
        "source_candidate_count": len(candidates),
        "deduplicated_candidate_count": len(grouped),
        "verified_specific_product_count": len(verified_rows),
        "verified_company_count": len({row["ticker"] for row in verified_rows}),
        "model_or_sku_count": sum(row["entity_type"] == "model_or_sku" for row in verified_rows),
        "named_product_or_platform_count": sum(row["entity_type"] == "named_product_or_platform" for row in verified_rows),
        "manual_review_count": len(review_rows),
        "existing_specific_product_count": len(existing_specific),
        "verified_existing_specific_count": verified_existing,
        "unverified_existing_specific_count": len(existing_specific) - verified_existing,
        "rejection_reason_counts": dict(rejection_counts),
        "canonical_verified_overlay": overlay_summary,
        "specific_product_coverage": coverage_summary,
        "production_database_mutated": False,
    }
    write_json(output_dir / "verified_specific_product_summary.json", summary)
    return summary


def write_specific_product_coverage(
    *,
    output_dir: Path,
    verified_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Separate truth quality from company-level product saturation and machine work."""
    company_names: dict[str, str] = {}
    for row in read_csv(output_dir / "canonical_product_registry.csv"):
        ticker = row.get("ticker", "")
        if ticker:
            company_names.setdefault(ticker, row.get("company_name", ""))
    page_counts = Counter(
        row.get("ticker", "")
        for row in read_csv(output_dir / "source_document_registry.csv")
        if row.get("source_kind") == "official_product_page" and row.get("ticker")
    )
    by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in verified_rows:
        by_ticker[row.get("ticker", "")].append(row)

    coverage_rows: list[dict[str, Any]] = []
    for ticker, company_name in sorted(company_names.items()):
        products = by_ticker.get(ticker, [])
        product_count = len(products)
        official_page_count = page_counts.get(ticker, 0)
        if product_count >= 5:
            status, priority, action = "saturated_baseline", "low", "monitor_official_sources_for_changes"
        elif product_count > 0:
            status, priority, action = "partial_specific_product_coverage", "medium", "crawl_more_official_product_pages_and_extract_models"
        elif official_page_count > 0:
            status, priority, action = "official_pages_without_verified_products", "high", "improve_page_parsing_or_review_high_scoring_candidates"
        else:
            status, priority, action = "missing_official_product_pages", "highest", "discover_company_product_catalog_and_ir_product_urls"
        coverage_rows.append(
            {
                "ticker": ticker,
                "company_name": company_name,
                "verified_specific_product_count": product_count,
                "verified_model_or_sku_count": sum(row.get("entity_type") == "model_or_sku" for row in products),
                "verified_named_product_count": sum(row.get("entity_type") != "model_or_sku" for row in products),
                "official_product_page_count": official_page_count,
                "coverage_status": status,
                "priority": priority,
                "next_machine_action": action,
                "verified_product_examples": " | ".join(row.get("product_name", "") for row in products[:5]),
            }
        )
    write_csv(output_dir / "specific_product_coverage_by_company.csv", coverage_rows, COVERAGE_FIELDS)
    priority_rank = {"highest": 0, "high": 1, "medium": 2, "low": 3}
    expansion_queue = sorted(
        [row for row in coverage_rows if row["coverage_status"] != "saturated_baseline"],
        key=lambda row: (priority_rank[row["priority"]], int(row["verified_specific_product_count"]), row["ticker"]),
    )
    write_csv(output_dir / "specific_product_source_expansion_queue.csv", expansion_queue, COVERAGE_FIELDS)
    return {
        "company_count": len(coverage_rows),
        "company_with_verified_specific_product_count": sum(int(row["verified_specific_product_count"]) > 0 for row in coverage_rows),
        "saturated_baseline_company_count": sum(row["coverage_status"] == "saturated_baseline" for row in coverage_rows),
        "official_pages_without_verified_products_count": sum(row["coverage_status"] == "official_pages_without_verified_products" for row in coverage_rows),
        "missing_official_product_pages_count": sum(row["coverage_status"] == "missing_official_product_pages" for row in coverage_rows),
        "expansion_queue_count": len(expansion_queue),
    }


def load_page_catalog(output_dir: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, set[str]]]:
    payload = read_json(PAGE_CATALOG_PATH, {})
    rows = list(payload.get("records", []))
    known_urls = {str(row.get("source_url") or "") for row in rows}
    for source in read_csv(output_dir / "source_document_registry.csv"):
        if source.get("source_kind") != "official_product_page" or not source.get("source_url"):
            continue
        if source["source_url"] in known_urls:
            continue
        rows.append(
            {
                "ticker": source.get("ticker", ""),
                "company_name": source.get("company_name", ""),
                "source_url": source.get("source_url", ""),
                "cache_text_path": source.get("local_path", ""),
                "source_url_type": source.get("source_type", "dynamic_product_page"),
            }
        )
        known_urls.add(source["source_url"])
    by_url = {str(row.get("source_url") or ""): row for row in rows if row.get("source_url")}
    for refreshed in read_csv(output_dir / "official_product_page_refresh_status.csv"):
        url = refreshed.get("source_url", "")
        text_path = refreshed.get("shadow_text_path", "")
        if refreshed.get("status") not in {"fetched", "changed"} or not text_path or not Path(text_path).is_file():
            continue
        if url not in by_url:
            record = {"ticker": refreshed.get("ticker", ""), "source_url": url}
            rows.append(record)
            by_url[url] = record
        by_url[url]["cache_text_path"] = text_path
        by_url[url]["cache_html_path"] = refreshed.get("shadow_html_path", "")
    domains: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        for value in [row.get("website_url"), row.get("source_url")]:
            domain = normalized_domain(str(value or ""))
            if ticker and domain:
                domains[ticker].add(domain)
    return rows, by_url, domains


def load_official_source_paths(output_dir: Path) -> dict[str, Path]:
    """Resolve a source URL only to the cached official document registered for that URL."""
    output: dict[str, Path] = {}
    for row in read_csv(output_dir / "source_document_registry.csv"):
        source_url = str(row.get("source_url") or "")
        value = str(row.get("local_path") or "")
        if not source_url or not value:
            continue
        path = Path(value)
        if not path.is_absolute():
            path = BASE_DIR / path
        if path.exists():
            output[source_url] = path
    for row in read_csv(output_dir / "processed_source_refresh_status.csv"):
        source_url = str(row.get("source_url") or "")
        if (
            row.get("status") != "extracted_shadow"
            or not source_url.startswith("https://www.sec.gov/Archives/")
        ):
            continue
        value = str(row.get("local_text_path") or row.get("local_html_path") or "")
        path = Path(value) if value else None
        if path and path.exists():
            output[source_url] = path
    for row in read_csv(output_dir / "official_product_page_refresh_status.csv"):
        path = Path(row.get("shadow_text_path") or "")
        if row.get("status") in {"fetched", "changed"} and path.is_file():
            output[row["source_url"]] = path
    return output


def load_source_candidates(output_dir: Path, page_catalog: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for path in SUPPLEMENT_PATHS:
        for row in read_json(path, {}).get("products", []):
            candidates.append({**row, "candidate_origin": "official_site_product_supplement"})
    for path in SOURCE_MANIFEST_PATHS:
        for row in read_json(path, {}).get("sources", []):
            if row.get("fetch_status") == "cached" and row.get("product_name"):
                candidates.append(
                    {
                        **row,
                        "product_description": row.get("evidence_snippet", ""),
                        "evidence_path": row.get("cache_text_path", ""),
                        "confidence": "0.95",
                        "source_type": "curated_official_product_page",
                        "candidate_origin": "curated_official_product_page",
                    }
                )
    candidates.extend(extract_official_page_model_candidates(page_catalog))
    candidates.extend(extract_official_structured_candidates(page_catalog, output_dir / "structural_product_cache"))
    for row in read_csv(output_dir / "live_product_candidate_evidence.csv"):
        if not row.get("ticker") or not row.get("product_name") or not row.get("source_url"):
            continue
        candidates.append(
            {
                **row,
                "source_type": "official_company_product_page",
                "candidate_origin": "live_official_product_page_refresh",
                "entity_granularity": "named_product_candidate",
                "entity_cleaning_class": "live_official_page_candidate",
                "entity_cleaning_decision": "keep",
                "entity_cleaning_method": row.get("extraction_method", "live_html_heading"),
                "entity_cleaning_confidence": row.get("confidence", ""),
            }
        )
    for row in read_csv(output_dir / "filing_product_candidate_evidence.csv"):
        if not row.get("ticker") or not row.get("product_name") or not row.get("source_url"):
            continue
        candidates.append(
            {
                **row,
                "source_type": "llm_official_filing_product_candidate",
                "candidate_origin": "new_official_filing_llm_candidate_extraction",
                "entity_granularity": "named_product_candidate",
                "entity_cleaning_class": "llm_filing_candidate",
                "entity_cleaning_decision": "keep",
                "entity_cleaning_method": row.get("extraction_method", "llm_filing_candidate"),
                "entity_cleaning_confidence": row.get("confidence", ""),
            }
        )
    for path in sorted((BASE_DIR / "technology" / "sectors").rglob("product_entity_layer.json")):
        for row in read_json(path, {}).get("records", []):
            if row.get("entity_cleaning_decision") not in {"keep", "keep_rename"}:
                continue
            product_name = str(row.get("cleaned_entity_name") or row.get("entity_name") or "").strip()
            if not product_name:
                continue
            candidates.append(
                {
                    "ticker": row.get("ticker", ""),
                    "company_name": row.get("company_name", ""),
                    "product_name": product_name,
                    "product_description": row.get("entity_description", ""),
                    "entity_description": row.get("entity_description", ""),
                    "evidence_snippet": row.get("evidence_snippet", ""),
                    "evidence_path": row.get("evidence_path", ""),
                    "source_url": row.get("source_url", ""),
                    "confidence": row.get("entity_cleaning_confidence") or row.get("confidence", ""),
                    "source_type": row.get("entity_source_type", ""),
                    "candidate_origin": "completed_subsector_product_entity_layer",
                    "product_lane_label": row.get("product_lane_label", ""),
                    "reported_segment_guess": row.get("revenue_source_name", ""),
                    "entity_granularity": row.get("entity_granularity", ""),
                    "entity_cleaning_class": row.get("entity_cleaning_class", ""),
                    "entity_cleaning_decision": row.get("entity_cleaning_decision", ""),
                    "entity_cleaning_method": row.get("entity_cleaning_method", ""),
                    "entity_cleaning_confidence": row.get("entity_cleaning_confidence", ""),
                }
            )
    return candidates


def extract_official_structured_candidates(page_catalog: list[dict[str, Any]], cache_dir: Path | None = None) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    parser_hash = hashlib.sha256(Path(__file__).with_name("official_product_structure.py").read_bytes()).hexdigest()
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
    for record in page_catalog:
        source_url = str(record.get("source_url") or "")
        key = (str(record.get("ticker") or ""), source_url)
        if key in seen:
            continue
        seen.add(key)
        text_path = resolve_local_path(record)
        if text_path is None:
            continue
        html_path = text_path.with_suffix(".html")
        if not html_path.exists():
            continue
        html = html_path.read_text(encoding="utf-8", errors="replace")
        fingerprint = hashlib.sha256((parser_hash + source_url + html).encode()).hexdigest()
        cache_path = cache_dir / f"{stable_id('html', *key)}.json" if cache_dir else None
        cached = read_json(cache_path, {}) if cache_path else {}
        if cached.get("fingerprint") == fingerprint:
            items = cached["items"]
        else:
            items = extract_structured_products(html, source_url)
            if cache_path:
                write_json(cache_path, {"fingerprint": fingerprint, "items": items})
        for item in items:
            output.append({
                **item,
                "ticker": record.get("ticker", ""),
                "company_name": record.get("company_name", ""),
                "source_url": source_url,
                "evidence_path": str(text_path),
                "structural_evidence_path": str(html_path),
                "source_type": "official_company_product_page",
                "candidate_origin": "official_html_product_structure",
                "confidence": "0.94",
                "product_lane_label": record.get("matched_categories", ""),
            })
    return output


def extract_official_page_model_candidates(page_catalog: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract model identities missed by heading-only page parsers."""
    output: list[dict[str, Any]] = []
    for record in page_catalog:
        value = str(record.get("cache_text_path") or "")
        path = Path(value)
        if value and not path.is_absolute():
            path = BASE_DIR / path
        if not value or not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        matches = list(BRAND_NUMBER_IDENTITY.finditer(text)) + list(KNOWN_SERIES_IDENTITY.finditer(text))
        seen: set[str] = set()
        for match in matches:
            name = re.sub(r"\s+", " ", match.group(0)).strip()
            if normalize_text(name) in seen:
                continue
            seen.add(normalize_text(name))
            if not (plausible_brand_number_identity(name) or KNOWN_SERIES_IDENTITY.fullmatch(name)):
                continue
            trailing_text = normalize_text(text[match.end() : match.end() + 24])
            if re.match(r"^(?:mhz|ghz|khz|hz|cores?|lane|w|v|gb|tb)\b", trailing_text):
                continue
            context = re.sub(r"\s+", " ", text[max(0, match.start() - 140) : match.end() + 260]).strip()
            product_path = bool(re.search(r"/(product|platform|system|software)s?(/|$)", urlparse(str(record.get("source_url") or "")).path.lower()))
            if not product_path and not PRODUCT_CONTEXT.search(context):
                continue
            output.append(
                {
                    "ticker": record.get("ticker", ""),
                    "company_name": record.get("company_name", ""),
                    "product_name": name,
                    "product_description": context,
                    "evidence_snippet": context,
                    "evidence_path": value,
                    "source_url": record.get("source_url", ""),
                    "confidence": "0.93",
                    "source_type": "official_company_product_page",
                    "candidate_origin": "official_page_model_pattern_extraction",
                    "product_lane_label": record.get("matched_categories", ""),
                    "entity_granularity": "model_or_sku" if plausible_brand_number_identity(name) else "named_product_or_platform",
                    "entity_cleaning_class": "real_product_or_sku",
                    "entity_cleaning_decision": "keep",
                    "entity_cleaning_method": "strict_official_page_model_pattern",
                    "entity_cleaning_confidence": "0.93",
                }
            )
    return output


def load_canonical_lookup(output_dir: Path) -> dict[tuple[str, str], dict[str, str]]:
    return {
        (row["ticker"], row["normalized_name"]): row
        for row in read_csv(output_dir / "canonical_product_registry.csv")
        if row.get("ticker") and row.get("normalized_name")
    }


def load_db_context(db_path: Path) -> tuple[dict[str, str], dict[str, list[dict[str, Any]]]]:
    with connect_read_only(db_path) as connection:
        companies = {str(row["ticker"]): str(row["name"] or "") for row in connection.execute("SELECT ticker,name FROM companies")}
        rows = [dict(row) for row in connection.execute("SELECT ticker,source_rank,name,revenue_usd_millions,percent,products FROM revenue_sources").fetchall()]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["ticker"])].append(row)
    return companies, grouped


def choose_best_evidence(rows: list[dict[str, Any]]) -> dict[str, Any]:
    readable_suffixes = {".txt", ".html", ".htm", ".json", ".csv", ".md"}

    def source_specificity(row: dict[str, Any]) -> int:
        source_type = str(row.get("source_type") or "")
        if source_type == "manual_review_product_entity":
            evidence_path = Path(str(row.get("evidence_path") or row.get("cache_text_path") or ""))
            return 8 if evidence_path.suffix.lower() in readable_suffixes else 2
        if source_type == "curated_official_product_page":
            return 6
        if source_type == "official_company_product_page" and row.get("candidate_origin") == "live_official_product_page_refresh" and candidate_slug_match(str(row.get("product_name") or ""), str(row.get("source_url") or "")):
            return 7
        if row.get("structural_ownership_evidence") and row.get("structural_evidence_path"):
            return 6 if strong_model_tokens(str(row.get("product_name") or "")) else 3
        if source_type == "official_company_product_page":
            return 5
        if source_type == "llm_official_filing_product_candidate" and row.get("ownership_phrase"):
            return 4
        if source_type == "llm_official_filing_product_candidate":
            return 3
        return 1

    return max(
        rows,
        key=lambda row: (
            source_specificity(row),
            safe_float(row.get("confidence")),
            bool(row.get("evidence_path") or row.get("cache_text_path")),
            len(str(row.get("product_description") or row.get("evidence_snippet") or "")),
        ),
    )


def resolve_local_path(row: dict[str, Any]) -> Path | None:
    value = str(row.get("evidence_path") or row.get("cache_text_path") or "")
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = BASE_DIR / path
    return path if path.exists() else None


def read_source_text(path: Path | None, cache: dict[str, str]) -> str:
    if path is None:
        return ""
    if path.suffix.lower() not in {".txt", ".html", ".htm", ".json", ".csv", ".md"}:
        return ""
    key = str(path)
    if key not in cache:
        cache[key] = path.read_text(encoding="utf-8", errors="replace")
    return cache[key]


def classify_specific_entity(
    *,
    name: str,
    source_url: str,
    page_title: str,
    context: str,
    evidence_rows: list[dict[str, Any]],
) -> tuple[str, str]:
    normalized = normalize_text(name)
    model_tokens = strong_model_tokens(name)
    if model_tokens and not NON_PRODUCT_EXACT.fullmatch(normalized):
        return "model_or_sku", "alphanumeric_model_requires_product_context_confirmation"
    title_or_slug = normalized in normalize_text(page_title) or candidate_slug_match(name, source_url)
    cleaned_votes = [
        row
        for row in evidence_rows
        if row.get("entity_cleaning_decision") in {"keep", "keep_rename"}
        and safe_float(row.get("entity_cleaning_confidence")) >= 0.86
    ]
    known_mark = any(contains_phrase(normalized, mark) for mark in KNOWN_PRODUCT_MARKS)
    filing_owned_candidate = any(
        row.get("source_type") == "llm_official_filing_product_candidate"
        and row.get("ownership_phrase")
        for row in evidence_rows
    )
    distinctive = distinctive_named_product(
        name,
        allow_titlecase_identity=filing_owned_candidate,
    )
    product_context = bool(PRODUCT_CONTEXT.search(context))
    if (
        (known_mark or distinctive)
        and product_context
        and 1 <= len(normalized.split()) <= 10
        and not MARKETING_TEXT.search(name)
        and not PAGE_OR_CATEGORY_PHRASES.search(name)
        and (title_or_slug or len(evidence_rows) >= 2 or cleaned_votes)
    ):
        return "named_product_or_platform", "distinctive_name_on_product_specific_official_page"
    if (
        title_or_slug
        and product_context
        and 1 <= len(normalized.split()) <= 10
        and not MARKETING_TEXT.search(name)
        and not PAGE_OR_CATEGORY_PHRASES.search(name)
    ):
        return "named_product_candidate", "official_product_page_title_requires_identity_confirmation"
    return "product_family_or_nonproduct", "name_may_be_a_category_feature_standard_or_marketing_phrase"


def blocking_product_reason(
    name: str,
    entity_type: str,
    official_domain: bool,
    exact_in_text: bool,
    source_url: str,
    *,
    human_reviewed_candidate: bool = False,
) -> str:
    normalized = normalize_text(name)
    normalized_hyphenated = normalized.replace(" ", "-")
    if GENERIC_NAME.fullmatch(normalized):
        return "generic_navigation_or_category_label"
    if GENERIC_OR_BROKEN_NAME.search(name):
        return "generic_or_broken_extraction"
    if NON_PRODUCT_EXACT.fullmatch(normalized) or MEASUREMENT_OR_SPEC_TOKEN.fullmatch(normalized_hyphenated):
        return "protocol_standard_attribute_or_event"
    if len(name) > 110 or len(normalized.split()) > 12 or MARKETING_TEXT.search(name):
        return "marketing_or_sentence_fragment"
    if PAGE_OR_CATEGORY_PHRASES.search(name) and entity_type != "model_or_sku":
        return "product_family_or_page_category"
    if entity_type == "product_family_or_nonproduct":
        return "not_specific_enough"
    if not source_url.startswith("http") or not official_domain:
        return "missing_or_nonofficial_product_source"
    if not exact_in_text and not human_reviewed_candidate:
        return "product_name_not_found_in_cached_official_page"
    return ""


def truth_score(
    *,
    official_domain: bool,
    exact_in_text: bool,
    product_path: bool,
    slug_match: bool,
    title_match: bool,
    context_positive: bool,
    context_negative: bool,
    entity_type: str,
    evidence_count: int,
    weak_page: bool,
    reviewed_signal: bool,
    ownership_proven: bool,
) -> float:
    score = 0.08
    score += 0.20 * official_domain
    score += 0.20 * exact_in_text
    score += 0.08 * product_path
    score += 0.08 * slug_match
    score += 0.07 * title_match
    score += 0.07 * context_positive
    score += 0.17 * (entity_type == "model_or_sku")
    score += 0.14 * (entity_type == "named_product_or_platform")
    score += 0.05 * (evidence_count >= 2)
    score += 0.04 * reviewed_signal
    score += 0.12 * ownership_proven
    score -= 0.12 * context_negative
    score -= 0.08 * weak_page
    return bounded(score)


def candidate_slug_match(name: str, source_url: str) -> bool:
    name_tokens = {token for token in normalize_text(name).split() if len(token) >= 3 and token not in {"product", "platform", "system", "software"}}
    slug_tokens = set(normalize_text(urlparse(source_url).path).split())
    return bool(name_tokens and (name_tokens <= slug_tokens or len(name_tokens & slug_tokens) >= min(2, len(name_tokens))))


def canonicalize_candidate_name(value: str) -> str:
    """Remove page-title prose while preserving the exact named product identity."""
    name = re.sub(r"\s+", " ", str(value or "")).strip(" \t|,;")
    name = re.sub(r"\s*[®™℠]\s*$", "", name)
    name = re.sub(r"\s+(?:TM|SM)$", "", name)
    name = re.sub(r"^FAQ\s*[-–—:]\s*", "", name, flags=re.I)
    name = re.sub(r"^Products?[-:](.+?)[-–—](?:Silicon Motion|[^-]{2,40})$", r"\1", name, flags=re.I)
    name = re.sub(r"\s+::\s+.*$", "", name)
    name = re.sub(r"\s+[—]\s+(?:nLIGHT|[^—]{2,40})$", "", name, flags=re.I)
    name = re.sub(r"\s+software[- ]as[- ]a[- ]service\s+platform$", "", name, flags=re.I)
    named_prefix = re.match(
        r"^(.+?\b(?:AI Studio|Intelligent System Explorer|Platform|Studio|Suite))\s+"
        r"(?:AI-driven|Analog and|Multi-block|Multi-physics|On-device|digital twin|for OEMs)\b",
        name,
        re.I,
    )
    if named_prefix and len(normalize_text(named_prefix.group(1)).split()) <= 7:
        name = named_prefix.group(1)
    if " – " in name or " — " in name:
        left = re.split(r"\s+[–—]\s+", name, maxsplit=1)[0].strip()
        if 1 <= len(normalize_text(left).split()) <= 7:
            name = left
    if ": " in name:
        left = name.split(": ", 1)[0].strip()
        if strong_model_tokens(left) or any(contains_phrase(normalize_text(left), mark) for mark in KNOWN_PRODUCT_MARKS):
            name = left
    return name.strip(" .,:;|-–—")


def strong_model_tokens(name: str) -> list[str]:
    """Return model/SKU tokens while excluding standards, years, and measurements."""
    candidates = set(MODEL_TOKEN.findall(name.upper())) | set(CODE_NAME_TOKEN.findall(name))
    if plausible_brand_number_identity(name):
        candidates.add(name)
    output = []
    for token in candidates:
        normalized = normalize_text(token).replace(" ", "-")
        if not normalized or MEASUREMENT_OR_SPEC_TOKEN.fullmatch(normalized):
            continue
        if NON_PRODUCT_EXACT.fullmatch(normalized):
            continue
        output.append(token)
    return sorted(output)


def plausible_brand_number_identity(value: str) -> bool:
    """Recognize identities such as YieldStar 500 and NXE:3400."""
    match = BRAND_NUMBER_IDENTITY.fullmatch(str(value or "").strip())
    if not match:
        return False
    normalized = normalize_text(value)
    first = normalized.split()[0] if normalized else ""
    if first in NON_PRODUCT_BRAND_NUMBER_PREFIXES or first in COMMON_TECH_IDENTITIES:
        return False
    numeric_token = normalized.split()[-1]
    if re.fullmatch(r"\d{1,6}(?:g|gb|c|w|v|mhz|ghz)", numeric_token):
        return False
    raw_first = re.split(r"[\s:-]", str(value).strip(), maxsplit=1)[0]
    identity_signal = bool(
        raw_first.isupper()
        or re.search(r"[a-z][A-Z]|[A-Z][a-z]+[A-Z]", raw_first)
        or any(first == mark.split()[0] for mark in KNOWN_PRODUCT_MARKS)
    )
    return identity_signal and not MEASUREMENT_OR_SPEC_TOKEN.fullmatch(normalized.replace(" ", "-"))


def distinctive_named_product(name: str, *, allow_titlecase_identity: bool = False) -> bool:
    """Detect a branded name without treating a generic category as a product."""
    normalized = normalize_text(name)
    tokens = normalized.split()
    if not tokens or NON_PRODUCT_EXACT.fullmatch(normalized):
        return False
    trademark_prefixes = [
        normalize_text(match.group(1))
        for match in re.finditer(r"([A-Za-z][A-Za-z0-9+.-]{2,})\s*[®™]", name)
    ]
    if any(
        prefix not in COMMON_TECH_IDENTITIES
        and prefix.rstrip("s") not in PRODUCT_TYPE_WORDS
        and prefix not in GENERIC_LEADING_WORDS
        for prefix in trademark_prefixes
    ):
        return True
    camel_tokens = [
        normalize_text(token)
        for token in name.split()
        if re.search(r"[a-z][A-Z]|[A-Z][a-z]+[A-Z]", token)
    ]
    if any(
        token not in COMMON_TECH_IDENTITIES
        and not MEASUREMENT_OR_SPEC_TOKEN.fullmatch(token.replace(" ", "-"))
        for token in camel_tokens
    ):
        return True
    if any(contains_phrase(normalized, mark) for mark in KNOWN_PRODUCT_MARKS):
        return True
    raw_tokens = re.findall(r"[A-Za-z][A-Za-z0-9+.-]*", name)
    if (
        allow_titlecase_identity
        and 1 <= len(tokens) <= 6
        and tokens[0] not in GENERIC_LEADING_WORDS
        and any(token[:1].isupper() and token[1:].islower() for token in raw_tokens)
    ):
        return True
    return False


def known_product_owner_mismatch(ticker: str, name: str) -> bool:
    """Block products that a company page merely mentions but another company owns."""
    normalized = normalize_text(name)
    return any(contains_phrase(normalized, mark) and ticker not in owners for mark, owners in PRODUCT_MARK_OWNERS.items())


def official_product_page_heading_definition_match(name: str, source_url: str, context: str) -> bool:
    """Recognize a repeated product-page heading followed by a branded definition."""
    if not re.search(r"/products?(?:/|$)", urlparse(source_url).path, re.I):
        return False
    clean_name = normalize_text(re.sub(r"[®™℠]", "", str(name or "")))
    clean_context = normalize_text(re.sub(r"[®™℠]", "", str(context or "")))
    if not clean_name or clean_context.count(clean_name) < 2:
        return False
    identity_tokens = [
        token
        for token in clean_name.split()
        if len(token) >= 5
        and token not in PRODUCT_TYPE_WORDS
        and token not in GENERIC_LEADING_WORDS
    ]
    if not identity_tokens:
        return False
    identity = re.escape(identity_tokens[0])
    definition_pattern = (
        rf"\b{identity}\b(?:\s+[a-z0-9]+){{0,6}}\s+"
        r"(?:products?|platforms?|systems?|devices?|models?|modules?|processors?|controllers?|"
        r"chipsets?|accelerators?|software|suites?)\s+(?:is|are|provides?|delivers?|enables?|uses?|offers?)\b"
    )
    return bool(re.search(definition_pattern, clean_context))


def detect_ownership_evidence(
    *,
    ticker: str,
    name: str,
    entity_type: str,
    source_url: str,
    title_match: bool,
    slug_match: bool,
    context: str,
    evidence_rows: list[dict[str, Any]],
) -> str:
    """Return a machine-readable ownership proof, not just a page mention."""
    normalized = normalize_text(name)
    compact_context = normalize_text(context)
    if re.search(r"\b(?:third party|3rd party|lenovo thinkpad|customer system|partner product)\b", compact_context):
        return ""
    for row in evidence_rows:
        if (
            row.get("structural_ownership_evidence") in {"official_catalog_exact_product_link", "official_catalog_model_column"}
            and row.get("structural_evidence_path")
            and row.get("source_url") == source_url
            and exact_product_phrase(name, str(row.get("evidence_snippet") or ""))
        ):
            return str(row["structural_ownership_evidence"])
    if title_match or slug_match:
        return "direct_product_page_title_or_url"
    if official_product_page_heading_definition_match(name, source_url, context):
        return "official_product_page_repeated_heading_and_definition"
    for mark, owners in PRODUCT_MARK_OWNERS.items():
        if contains_phrase(normalized, mark) and ticker in owners:
            return "known_company_owned_product_mark"
    if any(
        row.get("source_type") == "manual_review_product_entity"
        and safe_float(row.get("entity_cleaning_confidence")) >= 0.90
        for row in evidence_rows
    ):
        return "human_reviewed_product_entity_on_official_source"
    for row in evidence_rows:
        ownership_phrase = normalize_text(row.get("ownership_phrase", ""))
        if (
            row.get("source_type") == "llm_official_filing_product_candidate"
            and ownership_phrase
            and ownership_phrase in compact_context
            and re.search(r"\b(?:our|we|us|introduced|launched|offers?|adoption|momentum)\b", ownership_phrase)
        ):
            return "exact_first_party_ownership_phrase_in_official_filing"
    escaped_name = re.escape(normalized)
    explicit_patterns = [
        rf"\b(?:our|introduces?|offers?)\b.{{0,45}}\b{escaped_name}\b",
        rf"\b(?:we|our)\b.{{0,90}}\b{escaped_name}\b",
        rf"\b(?:adoption|demand|momentum)\b.{{0,45}}\b{escaped_name}\b",
        rf"\b(?:model|part number|sku|product code|orderable part number)\b.{{0,45}}\b{escaped_name}\b",
        rf"\bview product\b.{{0,35}}\b{escaped_name}\b",
        rf"\b{escaped_name}\b.{{0,70}}\b(?:product|model|module|card|accelerator|processor|controller|device|system|platform)\b",
    ]
    if any(re.search(pattern, compact_context) for pattern in explicit_patterns):
        return "explicit_first_party_or_model_context"
    return ""


def contains_phrase(text: str, phrase: str) -> bool:
    """Match a normalized product mark on token boundaries."""
    return bool(re.search(rf"(?:^|\s){re.escape(phrase)}(?:$|\s)", text))


def is_official_source(
    *,
    source_url: str,
    source_domain: str,
    expected_domains: set[str],
    candidate: dict[str, Any],
) -> bool:
    """Require a company/SEC source, with subdomain-safe domain comparison."""
    if not source_url.startswith("http") or not source_domain:
        return False
    if source_domain == "sec.gov" or source_domain.endswith(".sec.gov"):
        return True
    if any(
        source_domain == expected
        or source_domain.endswith(f".{expected}")
        or expected.endswith(f".{source_domain}")
        for expected in expected_domains
    ):
        return True
    trusted_type = str(candidate.get("source_type") or "")
    return trusted_type in {"curated_official_product_page", "official_company_product_page"}


def evidence_source_tier(candidate: dict[str, Any], source_url: str) -> str:
    """Describe why the source is accepted as evidence."""
    domain = normalized_domain(source_url)
    source_type = str(candidate.get("source_type") or "")
    if source_type == "curated_official_product_page":
        return "A_curated_official_product_page"
    if source_type == "manual_review_product_entity":
        return "A_human_reviewed_official_source"
    if domain == "sec.gov" or domain.endswith(".sec.gov"):
        return "A_official_sec_filing"
    if source_type == "official_company_product_page":
        return "A_official_company_product_page"
    return "B_official_company_source"


def normalized_domain(value: str) -> str:
    domain = urlparse(value).netloc.lower().split(":")[0]
    return domain.removeprefix("www.")


def extract_evidence_quote(text: str, name: str) -> str:
    if not text or not name:
        return ""
    match = re.search(re.escape(name), text, re.I)
    if not match:
        tokens = sorted(
            {token for token in re.findall(r"[A-Za-z0-9-]{4,}", name) if not MEASUREMENT_OR_SPEC_TOKEN.fullmatch(normalize_text(token))},
            key=len,
            reverse=True,
        )
        match = next((candidate for token in tokens if (candidate := re.search(re.escape(token), text, re.I))), None)
    if not match:
        return ""
    start = max(0, match.start() - 120)
    end = min(len(text), match.end() + 420)
    return re.sub(r"\s+", " ", text[start:end]).strip()


def build_clean_description(name: str, evidence_quote: str, source: dict[str, Any]) -> tuple[str, str]:
    quote = evidence_quote or str(source.get("product_description") or source.get("evidence_snippet") or "")
    quote = re.sub(r"\b(skip to content|main menu|learn more|read more|contact us)\b", " ", quote, flags=re.I)
    quote = re.sub(r"\s+", " ", quote).strip(" -:|")
    if not quote:
        return "", "missing"
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", quote) if part.strip()]
    containing = next((sentence for sentence in sentences if normalize_text(name) in normalize_text(sentence)), "")
    description = containing or (sentences[0] if sentences else quote)
    return description[:420], "official_evidence_sentence"


def write_verified_canonical_overlay(
    *,
    output_dir: Path,
    verified_rows: list[dict[str, Any]],
    generated_at: str,
) -> dict[str, Any]:
    """Overlay verified product truth on the canonical registry without replacing the base file."""
    base_path = output_dir / "canonical_product_registry.csv"
    base_rows = read_csv(base_path)
    base_fields = list(base_rows[0]) if base_rows else []
    truth_fields = [
        "legacy_entity_class",
        "specific_verification_status",
        "specific_truth_score",
        "verified_entity_type",
        "verified_product_id",
        "product_specific_evidence_url",
        "product_specific_evidence_quote",
        "product_specific_evidence_source_tier",
        "product_specific_last_verified_at",
    ]
    fields = base_fields + [field for field in truth_fields if field not in base_fields]
    by_key = {(row.get("ticker", ""), row.get("normalized_name", "")): dict(row) for row in base_rows}
    demoted_unverified_count = 0
    for row in by_key.values():
        if row.get("entity_class") == "specific_product":
            row["legacy_entity_class"] = "specific_product"
            row["entity_class"] = "needs_review"
            row["active_status"] = "possibly_active"
            row["specific_verification_status"] = "unverified_legacy_specific"
            demoted_unverified_count += 1
    added_count = 0
    upgraded_count = 0
    for truth in verified_rows:
        key = (truth["ticker"], truth["normalized_product_name"])
        row = by_key.get(key)
        if row is None:
            row = {field: "" for field in base_fields}
            row.update(
                {
                    "product_id": stable_id("prd", truth["ticker"], truth["normalized_product_name"]),
                    "ticker": truth["ticker"],
                    "company_name": truth["company_name"],
                    "canonical_name": truth["product_name"],
                    "normalized_name": truth["normalized_product_name"],
                    "aliases": truth["aliases"],
                    "entity_class": "specific_product",
                    "granularity": truth["entity_type"],
                    "product_lanes": truth["product_family"],
                    "description": truth["description"],
                    "description_status": truth["description_status"],
                    "source_types": "verified_official_product_evidence",
                    "source_product_row_count": truth["evidence_count"],
                    "company_product_evidence_url": truth["source_url"],
                    "evidence_scope": "product_specific_official_evidence",
                    "registry_confidence": truth["truth_score"],
                    "active_status": "active",
                    "first_seen_at": truth["first_seen_at"],
                    "last_seen_at": generated_at,
                    "registry_version": EXTRACTOR_VERSION,
                }
            )
            by_key[key] = row
            added_count += 1
        elif row.get("entity_class") != "specific_product":
            row["entity_class"] = "specific_product"
            row["granularity"] = truth["entity_type"]
            row["registry_confidence"] = max(
                safe_float(row.get("registry_confidence")),
                safe_float(truth["truth_score"]),
            )
            upgraded_count += 1
        if row.get("legacy_entity_class") == "specific_product":
            demoted_unverified_count -= 1
        row.update(
            {
                "specific_verification_status": truth["verification_status"],
                "specific_truth_score": truth["truth_score"],
                "verified_entity_type": truth["entity_type"],
                "verified_product_id": truth["verified_product_id"],
                "product_specific_evidence_url": truth["source_url"],
                "product_specific_evidence_quote": truth["evidence_quote"],
                "product_specific_evidence_source_tier": truth["evidence_source_tier"],
                "product_specific_last_verified_at": truth["last_verified_at"],
            }
        )
    rows = sorted(by_key.values(), key=lambda row: (row.get("ticker", ""), row.get("normalized_name", "")))
    write_csv(output_dir / "canonical_product_registry_verified.csv", rows, fields)
    return {
        "row_count": len(rows),
        "verified_row_count": len(verified_rows),
        "new_verified_products_added": added_count,
        "existing_products_upgraded": upgraded_count,
        "unverified_legacy_specific_demoted": demoted_unverified_count,
        "base_registry_unchanged": True,
    }


def match_revenue_source(ticker: str, product_name: str, revenue_rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    product_normalized = normalize_text(product_name)
    for row in revenue_rows.get(ticker, []):
        for item in str(row.get("products") or "").split("|"):
            item_normalized = normalize_text(item)
            if item_normalized and (
                item_normalized == product_normalized
                or (len(item_normalized) >= 5 and len(product_normalized) >= 5 and (item_normalized in product_normalized or product_normalized in item_normalized))
            ):
                return row
    return {}


def build_audit_rows(
    *,
    verified_rows: list[dict[str, Any]],
    review_rows: list[dict[str, Any]],
    existing_specific_count: int,
    verified_existing_count: int,
    company_count: int,
    rejection_counts: Counter[str],
) -> list[dict[str, Any]]:
    verified_companies = len({row["ticker"] for row in verified_rows if row["company_in_universe"] == "true"})
    rows = [
        metric_row("verified_products_have_official_url", sum(str(row["source_url"]).startswith("http") for row in verified_rows), len(verified_rows), "required"),
        metric_row("verified_products_have_evidence_quote", sum(bool(row["evidence_quote"]) for row in verified_rows), len(verified_rows), "required"),
        metric_row("verified_products_have_description", sum(bool(row["description"]) for row in verified_rows), len(verified_rows), "required"),
        metric_row("verified_product_ids_unique", len({row["verified_product_id"] for row in verified_rows}), len(verified_rows), "required"),
        metric_row("verified_company_coverage", verified_companies, company_count, "target"),
        metric_row("existing_specific_verified", verified_existing_count, existing_specific_count, "target"),
        metric_row("manual_review_queue", len(review_rows), "informational", "info"),
    ]
    for reason, count in rejection_counts.most_common():
        rows.append({"metric": f"rejected_{reason}", "value": count, "target": "informational", "status": "info", "note": "Rejected candidates do not enter the verified truth layer."})
    return rows


def metric_row(metric: str, value: Any, target: Any, requirement: str) -> dict[str, Any]:
    if requirement == "required":
        status = "pass" if value == target and safe_float(target) > 0 else "fail"
    elif requirement == "target":
        status = "gap" if safe_float(value) < safe_float(target) else "pass"
    else:
        status = "info"
    return {"metric": metric, "value": value, "target": target, "status": status, "note": requirement}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_verified_specific_product_layer(output_dir=args.output_dir, db_path=args.db_path)
    print("Verified specific-product truth layer generated in shadow mode.")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
