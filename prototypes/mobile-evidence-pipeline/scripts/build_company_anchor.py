"""Build a generic source-backed anchor company record."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import (
    company_classification_path,
    company_discovery_report_path,
    company_fetch_cache_dir,
    company_master_path,
    company_products_path,
    company_profile_path,
    company_routing_path,
    company_segments_path,
    company_source_inventory_path,
    company_sources_path,
)
from scripts.company_classification import build_company_classification, collect_official_classifications
from scripts.company_profiles import resolve_profile
from scripts.industry_router import route_company_profile
from scripts.schemas import (
    ANCHOR_COMPANY_SCHEMA,
    PRODUCT_SCHEMA,
    ROUTING_DECISION_SCHEMA,
    SEGMENT_SCHEMA,
    validate_record,
    validate_records,
)
from scripts.source_discovery import DEFAULT_PROMPT, discover_company_sources
from scripts.source_fetcher import annotate_source_inventory, fetch_all_sources
from scripts.utils_io import load_json, write_json
from scripts.keyword_matching import keyword_matches

GENERIC_TECHNOLOGY_TAG_KEYWORDS = {
    "coherent optics": ["coherent optics", "coherent optical", "wave logic", "wavelength"],
    "optical transport": ["optical transport", "packet-optical", "transport network"],
    "routing": ["routing", "router", "wan"],
    "network automation": ["automation", "orchestration", "assurance", "control"],
    "software platform": ["software", "platform", "saas", "cloud-based"],
    "brokerage": ["brokerage", "investing", "stock trading", "trading"],
    "crypto": ["crypto", "bitcoin", "ethereum", "wallet"],
    "retirement": ["retirement", "ira", "401(k)"],
    "cash management": ["cash", "spend", "card", "banking", "savings", "yield"],
    "payments": ["payments", "credit card", "card"],
    "analytics": ["analytics", "insights"],
    "services": ["services", "consulting", "support", "implementation"],
}

GENERIC_DEPLOYMENT_CONTEXT_KEYWORDS = {
    "cloud and ai infrastructure": ["cloud", "ai"],
    "service provider networks": ["service provider", "carrier", "communications service provider"],
    "enterprise networks": ["enterprise", "business"],
    "retail investors": ["retail investor", "individual investor", "self-directed"],
    "mobile app": ["mobile app", "app", "iphone", "android"],
    "consumer finance": ["consumer finance", "personal finance"],
    "datacenter interconnect": ["datacenter interconnect", "data center interconnect", "dci"],
    "wide area networking": ["wide area", "wan"],
}

GENERIC_USE_CASE_KEYWORDS = {
    "capacity expansion": ["capacity", "scale", "bandwidth"],
    "network automation": ["automation", "orchestration", "lifecycle management"],
    "self-directed investing": ["investing", "brokerage", "stocks", "etf", "options"],
    "crypto trading": ["crypto", "bitcoin", "ethereum", "wallet"],
    "retirement saving": ["retirement", "ira"],
    "cash yield": ["yield", "cash", "spend", "savings"],
    "payments": ["credit card", "card", "payments"],
}

GENERIC_SOURCE_TYPES_FOR_PRODUCTS = {"product_page", "product_index"}
SINGLE_SEGMENT_PATTERN = re.compile(
    r"(operate(?:s|d)? as a single reportable segment|one reportable segment|single operating segment)",
    re.IGNORECASE,
)
CORE_OFFERING_PATH_HINTS = {
    "wallet",
    "gold",
    "legend",
    "invest",
    "retirement",
    "crypto",
    "creditcard",
    "strategies",
    "prediction-markets",
    "spend",
    "cash-card",
}

GENERIC_PRODUCT_NAMES = {
    "products",
    "solutions",
    "overview",
    "investor relations",
    "latest annual reports",
    "events and presentations",
    "newsroom",
}

COMPANY_DESCRIPTION_POSITIVE_HINTS = {
    "company",
    "technology",
    "technologies",
    "designs and sells",
    "leader",
    "provider",
    "platform",
    "products",
    "services",
    "solutions",
    "software",
    "network",
    "networking",
    "communications",
    "infrastructure",
    "brokerage",
    "financial",
    "investing",
    "cloud",
    "security",
    "optical",
}

COMPANY_DESCRIPTION_NEGATIVE_HINTS = {
    "litigation",
    "claims",
    "investigation",
    "public accounting",
    "pcaob",
    "independent with respect",
    "auditor",
    "audit committee",
    "risk factors",
    "beliefs and assumptions",
    "forward-looking statements",
    "safe harbor",
    "page not found",
    "cookies",
    "cookie preferences",
    "principal accountant fees",
    "director independence",
    "unresolved staff comments",
    "stock quote",
    "privacy policy",
}

PRODUCT_DESCRIPTION_NEGATIVE_HINTS = {
    "page not found",
    "cookie preferences",
    "cookies on this website",
    "accept all",
    "reject all",
    "skip to main content",
}

NETWORKING_CATEGORY_DESCRIPTION_HINTS = {
    "Networking": (
        "Network and networking offerings spanning routing, switching, optical, "
        "wireless, and related infrastructure platforms."
    ),
    "Security": (
        "Security offerings for protecting users, workloads, applications, and "
        "network environments."
    ),
    "Collaboration": (
        "Collaboration offerings for meetings, calling, messaging, and connected "
        "workplace experiences."
    ),
    "Observability": (
        "Observability and assurance offerings for visibility, monitoring, and "
        "performance across hybrid environments."
    ),
    "Services": (
        "Lifecycle services, technical support, and advanced services that help "
        "customers deploy, operate, and optimize infrastructure."
    ),
}


def merge_keyword_mappings(*mappings: dict[str, list[str]]) -> dict[str, list[str]]:
    """Merge keyword maps while preserving order and removing duplicate terms."""
    merged: dict[str, list[str]] = {}
    for mapping in mappings:
        for label, keywords in mapping.items():
            bucket = merged.setdefault(label, [])
            for keyword in keywords:
                cleaned = normalize_text(keyword)
                if cleaned and cleaned not in bucket:
                    bucket.append(cleaned)
    return merged


def filter_keyword_mapping(
    mapping: dict[str, list[str]],
    disabled_labels: set[str],
) -> dict[str, list[str]]:
    """Remove disabled labels from a keyword mapping."""
    disabled = {label.lower() for label in disabled_labels}
    return {
        label: keywords
        for label, keywords in mapping.items()
        if label.lower() not in disabled
    }


def build_company_anchor(
    *,
    company_id: str,
    company_name: str,
    ticker: str,
    official_domains: list[str],
    profile_name: str | None = None,
    discovery_prompt: str = DEFAULT_PROMPT,
    refresh: bool = False,
    fail_fast: bool = False,
    bootstrap_path: str | Path | None = None,
    source_inventory_path: str | Path | None = None,
    fetch_cache_dir: str | Path | None = None,
    output_paths: dict[str, str | Path] | None = None,
    max_discovery_pages: int = 20,
    max_discovery_depth: int = 1,
    max_sitemap_urls_per_domain: int = 50,
) -> dict[str, Any]:
    """Build a generic anchor-company record from discovery plus optional bootstrap hints."""
    bootstrap = load_bootstrap(bootstrap_path)
    output_paths = resolve_output_paths(company_id, output_paths)
    fetch_cache_dir = Path(fetch_cache_dir or company_fetch_cache_dir(company_id))

    source_inventory, discovery_report = prepare_source_inventory(
        company_id=company_id,
        company_name=company_name,
        ticker=ticker,
        official_domains=bootstrap.get("official_domains", official_domains),
        discovery_prompt=bootstrap.get("discovery_prompt", discovery_prompt),
        refresh=refresh,
        source_inventory_path=source_inventory_path,
        output_paths=output_paths,
        max_discovery_pages=max_discovery_pages,
        max_discovery_depth=max_discovery_depth,
        max_sitemap_urls_per_domain=max_sitemap_urls_per_domain,
    )

    source_documents = fetch_all_sources(
        source_inventory,
        cache_dir=fetch_cache_dir,
        refresh=refresh,
        fail_fast=fail_fast,
    )

    ten_k_source = select_latest_source(source_inventory, "sec_filing_10k", source_documents)
    ten_k_document = source_documents[ten_k_source["source_id"]] if ten_k_source else {}
    ten_k_text = ""
    if ten_k_source is not None:
        ten_k_text = normalize_text(ten_k_document.get("text", ""))

    official_classifications = collect_official_classifications(
        ticker=ticker,
        bootstrap=bootstrap,
        refresh=refresh,
    )
    routing_decision = route_company_profile(
        company_name=company_name,
        ten_k_text=ten_k_text,
        bootstrap=bootstrap,
        official_classifications=official_classifications,
        requested_profile_name=profile_name,
    )
    validate_record(
        routing_decision,
        ROUTING_DECISION_SCHEMA,
        schema_name=f"{company_id}.routing_decision",
    )
    resolved_profile_name = routing_decision["profile_name"]
    profile = resolve_profile(resolved_profile_name)
    technology_keywords = merge_keyword_mappings(
        GENERIC_TECHNOLOGY_TAG_KEYWORDS,
        profile.get("technology_keywords", {}),
    )
    technology_keywords = filter_keyword_mapping(
        technology_keywords,
        set(profile.get("disabled_technology_labels", set())),
    )
    deployment_keywords = merge_keyword_mappings(
        GENERIC_DEPLOYMENT_CONTEXT_KEYWORDS,
        profile.get("deployment_keywords", {}),
    )
    deployment_keywords = filter_keyword_mapping(
        deployment_keywords,
        set(profile.get("disabled_deployment_labels", set())),
    )
    use_case_keywords = merge_keyword_mappings(
        GENERIC_USE_CASE_KEYWORDS,
        profile.get("use_case_keywords", {}),
    )
    use_case_keywords = filter_keyword_mapping(
        use_case_keywords,
        set(profile.get("disabled_use_case_labels", set())),
    )

    company_header = build_company_header(
        company_id=company_id,
        company_name=company_name,
        ticker=ticker,
        source_inventory=source_inventory,
        source_documents=source_documents,
        ten_k_text=ten_k_text,
        bootstrap=bootstrap,
    )
    classification_record = build_company_classification(
        company_id=company_id,
        company_name=company_name,
        ticker=ticker,
        profile_name=resolved_profile_name,
        bootstrap=bootstrap,
        official_classifications=official_classifications,
        internal_profile_source=str(routing_decision.get("routing_mode", "")),
        routing_decision=routing_decision,
        refresh=refresh,
    )
    segments = build_segments(
        company_id=company_id,
        company_name=company_name,
        bootstrap=bootstrap,
        profile_name=resolved_profile_name,
        ten_k_source=ten_k_source,
        ten_k_text=ten_k_text,
        operating_segment_revenue=ten_k_document.get("operating_segment_revenue"),
    )
    products = build_products(
        company_id=company_id,
        company_name=company_name,
        source_inventory=source_inventory,
        source_documents=source_documents,
        segments=segments,
        bootstrap=bootstrap,
        profile_name=resolved_profile_name,
        profile=profile,
        routing_decision=routing_decision,
        technology_keywords=technology_keywords,
        deployment_keywords=deployment_keywords,
        use_case_keywords=use_case_keywords,
    )

    validate_records(segments, SEGMENT_SCHEMA, collection_name=f"{company_id}.segments")
    validate_records(products, PRODUCT_SCHEMA, collection_name=f"{company_id}.products")

    master_record = {
        **company_header,
        "segments": segments,
        "products": products,
    }
    validate_record(master_record, ANCHOR_COMPANY_SCHEMA, schema_name=f"{company_id}.anchor_company")

    write_outputs(
        company_header=company_header,
        classification_record=classification_record,
        routing_decision=routing_decision,
        segments=segments,
        products=products,
        source_inventory=annotate_source_inventory(source_inventory, source_documents),
        master_record=master_record,
        discovery_report=discovery_report,
        output_paths=output_paths,
    )
    return master_record


def load_bootstrap(bootstrap_path: str | Path | None) -> dict[str, Any]:
    """Load optional company bootstrap hints."""
    if bootstrap_path is None:
        return {}
    target = Path(bootstrap_path)
    if not target.exists():
        raise FileNotFoundError(f"Bootstrap file not found: {target}")
    return load_json(target)


def resolve_output_paths(
    company_id: str,
    output_paths: dict[str, str | Path] | None,
) -> dict[str, Path]:
    """Resolve default output paths for a generic company build."""
    resolved = {
        "source_inventory": company_source_inventory_path(company_id),
        "discovery_report": company_discovery_report_path(company_id),
        "company_profile": company_profile_path(company_id),
        "classification": company_classification_path(company_id),
        "routing": company_routing_path(company_id),
        "segments": company_segments_path(company_id),
        "products": company_products_path(company_id),
        "sources": company_sources_path(company_id),
        "master": company_master_path(company_id),
    }
    if output_paths:
        resolved.update({key: Path(value) for key, value in output_paths.items()})
    return resolved


def prepare_source_inventory(
    *,
    company_id: str,
    company_name: str,
    ticker: str,
    official_domains: list[str],
    discovery_prompt: str,
    refresh: bool,
    source_inventory_path: str | Path | None,
    output_paths: dict[str, Path],
    max_discovery_pages: int,
    max_discovery_depth: int,
    max_sitemap_urls_per_domain: int,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Load a source inventory from disk or discover it dynamically."""
    if source_inventory_path is not None:
        inventory = load_json(source_inventory_path)
        return inventory, None

    report = discover_company_sources(
        company_id=company_id,
        company_name=company_name,
        ticker=ticker,
        official_domains=official_domains,
        prompt=discovery_prompt,
        refresh=refresh,
        max_pages=max_discovery_pages,
        max_depth=max_discovery_depth,
        max_sitemap_urls_per_domain=max_sitemap_urls_per_domain,
    )
    return report["sources"], report


def select_latest_source(
    source_inventory: list[dict[str, Any]],
    source_type: str,
    source_documents: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Select the latest successfully fetched source of a given type."""
    matches = [
        source for source in source_inventory
        if source.get("type") == source_type
        and source_documents.get(source["source_id"], {}).get("text", "").strip()
    ]
    if not matches:
        return None
    return sorted(matches, key=lambda source: source.get("date", ""), reverse=True)[0]


def build_company_header(
    *,
    company_id: str,
    company_name: str,
    ticker: str,
    source_inventory: list[dict[str, Any]],
    source_documents: dict[str, dict[str, Any]],
    ten_k_text: str,
    bootstrap: dict[str, Any],
) -> dict[str, Any]:
    """Build the generic anchor-company header."""
    company_source_ids = [
        source["source_id"]
        for source in source_inventory
        if "company_header" in source.get("roles", [])
        or source.get("type") in {"company_homepage", "investor_relations_homepage", "annual_reports_index", "sec_filing_10k"}
    ]

    description = extract_company_description(
        company_name=company_name,
        ten_k_text=ten_k_text,
        source_inventory=source_inventory,
        source_documents=source_documents,
        description_fallback=bootstrap.get("description_fallback", ""),
    )

    return {
        "company_id": company_id,
        "name": company_name,
        "ticker": ticker.upper(),
        "description": description,
        "sources": company_source_ids,
    }


def extract_company_description(
    *,
    company_name: str,
    ten_k_text: str,
    source_inventory: list[dict[str, Any]],
    source_documents: dict[str, dict[str, Any]],
    description_fallback: str,
) -> str:
    """Extract a generic company description from 10-K or homepage text."""
    candidates: list[tuple[int, str]] = []
    for heading in re.finditer(r"\bitem\s+1\s*[.:\-]?\s*business\b", ten_k_text, re.IGNORECASE):
        excerpt = ten_k_text[heading.end():heading.end() + 1500]
        excerpt = re.split(r"\bitem\s+1a\b", excerpt, maxsplit=1, flags=re.IGNORECASE)[0]
        excerpt = re.sub(r"^\s*(?:general|business overview|overview)\b[\s:]+", "", excerpt, flags=re.IGNORECASE)
        company_prefix = next(iter(company_name.casefold().split()), "")
        for sentence in candidate_sentences(excerpt, limit=8):
            candidate = replace_first_person(sentence, company_name)
            if (
                company_prefix and candidate.casefold().startswith(company_prefix)
                and score_company_description(candidate, company_name) >= 35
            ):
                return candidate

    for source in source_inventory:
        if source.get("type") != "company_homepage":
            continue
        document = source_documents.get(source["source_id"], {})
        homepage_meta = select_best_company_description_candidate(
            document.get("meta_description", ""),
            company_name=company_name,
        )
        primary_company_token = company_name.split()[0] if company_name.split() else ""
        if (
            homepage_meta
            and primary_company_token
            and homepage_meta.lower().startswith(primary_company_token.lower())
            and score_company_description(homepage_meta, company_name) >= 35
        ):
            return homepage_meta

    for source in source_inventory:
        if source.get("type") not in {"company_homepage", "investor_relations_homepage"}:
            continue
        document = source_documents.get(source["source_id"], {})
        for key, base_bonus in (
            ("meta_description", 30),
            ("product_description", 22),
            ("text", 18),
            ("title", 8),
        ):
            value = document.get(key, "")
            candidate = select_best_company_description_candidate(
                value,
                company_name=company_name,
            )
            if candidate:
                score = score_company_description(candidate, company_name) + base_bonus
                candidates.append((score, candidate))

    if ten_k_text:
        for pattern in (
            r"overview\s+(we\s+are\s+(?:a|an)\s+(?!party\b|defendant\b)[^.]{25,220}\.)",
            r"overview\s+(we\s+(?:operate|provide|offer|deliver|design|develop)\s+[^.]{25,220}\.)",
            r"\b(we\s+are\s+(?:a|an)\s+(?!party\b|defendant\b)[^.]{25,220}\.)",
            r"\b(we\s+(?:operate|provide|offer|deliver|design|develop)\s+[^.]{25,220}\.)",
            r"\b(our\s+products\s+and\s+technologies\s+are\s+grouped\s+into\s+the\s+following\s+categories:\s+[^.]{20,220}\.)",
        ):
            match = re.search(pattern, ten_k_text, re.IGNORECASE)
            if match:
                candidate = replace_first_person(
                    normalize_text(match.group(1)),
                    company_name,
                )
                score = score_company_description(candidate, company_name)
                if score >= 25:
                    candidates.append((score + 20, candidate))

        candidate = select_best_company_description_candidate(
            ten_k_text,
            company_name=company_name,
        )
        if candidate:
            score = score_company_description(candidate, company_name) + 12
            candidates.append((score, candidate))

    if candidates:
        unique_candidates: dict[str, tuple[int, str]] = {}
        for score, candidate in sorted(candidates, key=lambda item: item[0], reverse=True):
            key = normalize_text(candidate).lower()
            unique_candidates.setdefault(key, (score, candidate))
        best_score, best_candidate = max(unique_candidates.values(), key=lambda item: item[0])
        if best_score > 0:
            return best_candidate

    if description_fallback:
        return description_fallback

    return f"{company_name} is a company with source-backed public disclosures and official web content."


def select_best_company_description_candidate(
    text: str,
    *,
    company_name: str,
) -> str:
    """Select the strongest company-overview sentence from a raw text blob."""
    candidates = candidate_sentences(text, limit=40)
    best_candidate = ""
    best_score = 0
    for candidate in candidates:
        normalized = replace_first_person(candidate, company_name)
        score = score_company_description(normalized, company_name)
        if score > best_score:
            best_score = score
            best_candidate = normalized
    return best_candidate if best_score >= 25 else ""


def score_company_description(candidate: str, company_name: str) -> int:
    """Score a sentence-like candidate for use as a company description."""
    normalized = normalize_text(candidate)
    lowered = normalized.lower()
    score = 0
    company_tokens = [token.lower() for token in company_name.split() if token]
    primary_company_token = company_tokens[0] if company_tokens else ""

    if company_name.lower() in lowered:
        score += 18
    elif primary_company_token and re.search(rf"\b{re.escape(primary_company_token)}\b", lowered):
        score += 12
    if lowered.startswith((company_name.lower(), "we ", "our ")):
        score += 12
    if any(hint in lowered for hint in COMPANY_DESCRIPTION_POSITIVE_HINTS):
        score += 18
    if any(hint in lowered for hint in COMPANY_DESCRIPTION_NEGATIVE_HINTS):
        score -= 60
    if not (primary_company_token and lowered.startswith(primary_company_token)):
        if lowered.startswith(("trade ", "build ", "explore ", "learn ", "discover ", "start ", "get ")):
            score -= 18
    if any(token in lowered for token in ("learn more", "get started", "view all", "choose ", "watch video")):
        score -= 20
    if 45 <= len(normalized) <= 220:
        score += 10
    elif len(normalized) < 30 or len(normalized) > 260:
        score -= 12
    if normalized.count(",") > 4:
        score -= 6

    return score


def build_segments(
    *,
    company_id: str,
    company_name: str,
    bootstrap: dict[str, Any],
    profile_name: str,
    ten_k_source: dict[str, Any] | None,
    ten_k_text: str,
    operating_segment_revenue: dict[str, list[int | float]] | None = None,
) -> list[dict[str, Any]]:
    """Build segment records from hints when available, or a generic fallback."""
    segment_hints = bootstrap.get("segment_hints", [])
    source_ids = [ten_k_source["source_id"]] if ten_k_source else []

    if segment_hints:
        segments = []
        table = operating_segment_revenue or {}
        for hint in segment_hints:
            revenue = None
            revenue_percent = None
            for revenue_label in hint.get("revenue_labels", [hint["segment_name"]]):
                extracted = table.get(revenue_label.casefold())
                if extracted is not None:
                    revenue, revenue_percent = extracted
                    break
            segments.append(
                {
                    "segment_id": hint["segment_id"],
                    "segment_name": hint["segment_name"],
                    "description": hint.get("description", hint["segment_name"]),
                    "revenue": revenue,
                    "revenue_percent": revenue_percent,
                    "sources": hint.get("sources", source_ids),
                }
            )
        total = table.get("consolidated revenue")
        amounts = [segment["revenue"] for segment in segments]
        if total and all(amount is not None for amount in amounts) and sum(amounts) != total[0]:
            raise ValueError("Reported operating segments do not reconcile to consolidated revenue.")
        return segments

    if profile_name == "fintech_brokerage":
        fintech_segments = extract_fintech_brokerage_segments(
            company_id=company_id,
            ten_k_text=ten_k_text,
            source_ids=source_ids,
        )
        if fintech_segments:
            return fintech_segments

    if profile_name == "networking_telecom_infrastructure":
        networking_segments = extract_networking_category_segments(
            company_id=company_id,
            ten_k_text=ten_k_text,
            source_ids=source_ids,
        )
        if networking_segments:
            return networking_segments

    if ten_k_text and SINGLE_SEGMENT_PATTERN.search(ten_k_text):
        description = first_sentence(
            SINGLE_SEGMENT_PATTERN.search(ten_k_text).group(0)
        )
    else:
        description = f"Generic fallback segment for {company_name} when explicit segment data is not yet configured."

    return [
        {
            "segment_id": f"seg_{slugify(company_id)}_companywide",
            "segment_name": "Companywide",
            "description": description,
            "revenue": None,
            "revenue_percent": None,
            "sources": source_ids,
        }
    ]


def build_products(
    *,
    company_id: str,
    company_name: str,
    source_inventory: list[dict[str, Any]],
    source_documents: dict[str, dict[str, Any]],
    segments: list[dict[str, Any]],
    bootstrap: dict[str, Any],
    profile_name: str,
    profile: dict[str, Any],
    routing_decision: dict[str, Any],
    technology_keywords: dict[str, list[str]],
    deployment_keywords: dict[str, list[str]],
    use_case_keywords: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Build products from curated hints or generic product-page inference."""
    product_hints = bootstrap.get("product_hints", [])
    if product_hints:
        return build_products_from_hints(
            product_hints=product_hints,
            source_documents=source_documents,
            segments=segments,
            technology_keywords=technology_keywords,
            deployment_keywords=deployment_keywords,
            use_case_keywords=use_case_keywords,
        )

    return build_products_from_sources(
        company_id=company_id,
        company_name=company_name,
        source_inventory=source_inventory,
        source_documents=source_documents,
        segments=segments,
        profile_name=profile_name,
        profile=profile,
        routing_decision=routing_decision,
        technology_keywords=technology_keywords,
        deployment_keywords=deployment_keywords,
        use_case_keywords=use_case_keywords,
    )


def build_products_from_hints(
    *,
    product_hints: list[dict[str, Any]],
    source_documents: dict[str, dict[str, Any]],
    segments: list[dict[str, Any]],
    technology_keywords: dict[str, list[str]],
    deployment_keywords: dict[str, list[str]],
    use_case_keywords: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Build products from bootstrap hints."""
    default_segment_id = segments[0]["segment_id"]
    products = []
    for hint in product_hints:
        source_ids = list(hint.get("source_ids", []))
        description_source_ids = []
        if hint.get("description_source_id"):
            description_source_ids.append(hint["description_source_id"])
            if hint["description_source_id"] not in source_ids:
                source_ids.append(hint["description_source_id"])
        description_source_ids.extend(
            source_id for source_id in source_ids if source_id not in description_source_ids
        )
        description_source_ids.sort(key=lambda source_id: source_id not in source_documents)

        description = resolve_description(
            source_ids=description_source_ids,
            source_documents=source_documents,
            description_fallback=hint.get("description_fallback", hint["product_name"]),
            prefer_fallback=hint.get("prefer_fallback_description", False),
        )
        # A shared filing is provenance, not a product-specific feature set.
        text_blob = " ".join((hint["product_name"], hint.get("product_family", ""), description))

        products.append(
            {
                "product_id": hint["product_id"],
                "product_name": hint["product_name"],
                "product_family": hint.get("product_family", hint["product_name"]),
                "segment_id": hint.get("segment_id", default_segment_id),
                "description": description,
                "deployment_context": merge_unique(
                    hint.get("deployment_context_hints", []),
                    hint.get("deployment_context", []),
                    classify_keywords(text_blob, deployment_keywords),
                ),
                "technology_tags": merge_unique(
                    hint.get("technology_tag_hints", []),
                    hint.get("technology_tags", []),
                    classify_keywords(text_blob, technology_keywords),
                ),
                "customer_use_cases": merge_unique(
                    hint.get("use_case_hints", []),
                    hint.get("customer_use_cases", []),
                    classify_keywords(text_blob, use_case_keywords),
                ),
                "importance_note": hint.get(
                    "importance_note",
                    "Configured from company bootstrap hints and official product sources.",
                ),
                "sources": description_source_ids,
            }
        )
    return products


def build_products_from_sources(
    *,
    company_id: str,
    company_name: str,
    source_inventory: list[dict[str, Any]],
    source_documents: dict[str, dict[str, Any]],
    segments: list[dict[str, Any]],
    profile_name: str,
    profile: dict[str, Any],
    routing_decision: dict[str, Any],
    technology_keywords: dict[str, list[str]],
    deployment_keywords: dict[str, list[str]],
    use_case_keywords: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Infer products from discovered product and offering pages."""
    segment_lookup = {segment["segment_id"]: segment for segment in segments}
    default_segment_id = segments[0]["segment_id"]

    candidates = []
    for source in source_inventory:
        if source.get("type") not in GENERIC_SOURCE_TYPES_FOR_PRODUCTS:
            continue
        document = source_documents.get(source["source_id"], {})
        name = normalize_product_name(
            document.get("product_name") or source.get("title", ""),
            company_name=company_name,
        )
        if not name or is_generic_product_name(name):
            continue
        if should_skip_inferred_product(source, document, name, profile=profile):
            continue

        description = resolve_description(
            source_ids=[source["source_id"]],
            source_documents=source_documents,
            description_fallback=source.get("title", name),
            prefer_fallback=False,
        )
        text_blob = normalize_text(
            " ".join(
                [
                    name,
                    source.get("title", ""),
                    description,
                ]
            )
        )
        segment_id = map_product_to_segment(
            text_blob,
            segment_lookup,
            default_segment_id,
            profile=profile,
        )
        technology_tags = classify_keywords(text_blob, technology_keywords)
        deployment_context = classify_keywords(text_blob, deployment_keywords)
        use_cases = classify_keywords(text_blob, use_case_keywords)
        path_signal = has_core_offering_path_hint(source, profile=profile)
        description_signal = has_descriptive_product_copy(description, name)
        signal_group_count = sum(
            1 for values in (technology_tags, deployment_context, use_cases) if values
        )
        candidate_score = (
            len(technology_tags)
            + len(deployment_context)
            + len(use_cases)
            + int(source.get("type") == "product_page")
            + int(path_signal)
            + int(description_signal)
        )
        if not passes_product_confidence_gate(
            product_name=name,
            profile=profile,
            routing_decision=routing_decision,
            candidate_score=candidate_score,
            signal_group_count=signal_group_count,
            description_signal=description_signal,
            path_signal=path_signal,
        ):
            continue

        candidates.append(
            {
                "product_id": f"{company_id}_{slugify(name)}",
                "product_name": name,
                "product_family": infer_product_family(
                    name,
                    company_name=company_name,
                    profile=profile,
                ),
                "segment_id": segment_id,
                "description": description,
                "deployment_context": deployment_context,
                "technology_tags": technology_tags,
                "customer_use_cases": use_cases,
                "importance_note": build_generic_importance_note(
                    source,
                    text_blob,
                    profile_name=profile_name,
                ),
                "sources": [source["source_id"]],
                "_score": candidate_score,
            }
        )

    deduped: dict[str, dict[str, Any]] = {}
    for candidate in sorted(candidates, key=lambda item: item["_score"], reverse=True):
        deduped.setdefault(candidate["product_id"], candidate)

    products = []
    for candidate in deduped.values():
        candidate.pop("_score", None)
        products.append(candidate)
    return products


def write_outputs(
    *,
    company_header: dict[str, Any],
    classification_record: dict[str, Any],
    routing_decision: dict[str, Any],
    segments: list[dict[str, Any]],
    products: list[dict[str, Any]],
    source_inventory: list[dict[str, Any]],
    master_record: dict[str, Any],
    discovery_report: dict[str, Any] | None,
    output_paths: dict[str, Path],
) -> None:
    """Persist generic company outputs."""
    write_json(output_paths["company_profile"], company_header)
    write_json(output_paths["classification"], classification_record)
    write_json(output_paths["routing"], routing_decision)
    write_json(output_paths["segments"], segments)
    write_json(output_paths["products"], products)
    write_json(output_paths["sources"], source_inventory)
    write_json(output_paths["master"], master_record)
    if discovery_report is not None:
        write_json(output_paths["source_inventory"], source_inventory)
        write_json(output_paths["discovery_report"], discovery_report)


def extract_fintech_brokerage_segments(
    *,
    company_id: str,
    ten_k_text: str,
    source_ids: list[str],
) -> list[dict[str, Any]] | None:
    """Extract revenue-line segments for fintech and brokerage companies."""
    if not ten_k_text:
        return None

    definitions = [
        {
            "segment_id": f"seg_{slugify(company_id)}_transaction_based_revenues",
            "segment_name": "Transaction-Based Revenues",
            "table_label": "Total transaction-based revenues",
            "description": (
                "Revenue stream driven by customer trading activity across options, "
                "cryptocurrencies, equities, and adjacent transaction features."
            ),
        },
        {
            "segment_id": f"seg_{slugify(company_id)}_net_interest_revenues",
            "segment_name": "Net Interest Revenues",
            "table_label": "Total net interest revenues",
            "description": (
                "Revenue stream driven by margin lending, cash sweep balances, "
                "interest-bearing assets, securities lending, and card balances."
            ),
        },
        {
            "segment_id": f"seg_{slugify(company_id)}_other_revenues",
            "segment_name": "Other Revenues",
            "table_label": "Total other revenues",
            "description": (
                "Revenue stream driven by subscriptions such as Robinhood Gold, "
                "proxy revenues, listing-related fees, and other platform monetization."
            ),
        },
    ]

    segments = []
    found_count = 0
    for definition in definitions:
        revenue, revenue_percent = extract_table_row_metrics(
            ten_k_text,
            definition["table_label"],
            unit_multiplier=1_000_000,
        )
        if revenue is not None or revenue_percent is not None:
            found_count += 1
        segments.append(
            {
                "segment_id": definition["segment_id"],
                "segment_name": definition["segment_name"],
                "description": definition["description"],
                "revenue": revenue,
                "revenue_percent": revenue_percent,
                "sources": source_ids,
            }
        )

    return segments if found_count >= 2 else None


def extract_networking_category_segments(
    *,
    company_id: str,
    ten_k_text: str,
    source_ids: list[str],
) -> list[dict[str, Any]] | None:
    """Extract product-category-style segments from a networking company's 10-K."""
    if not ten_k_text:
        return None

    categories_blob = ""
    for pattern in (
        r"products and technologies are grouped into the following categories:\s*([^.]{20,220})\.",
        r"offerings are grouped into the following categories:\s*([^.]{20,220})\.",
        r"portfolio is grouped into the following categories:\s*([^.]{20,220})\.",
    ):
        match = re.search(pattern, ten_k_text, re.IGNORECASE)
        if match:
            categories_blob = normalize_text(match.group(1))
            break

    if not categories_blob:
        return None

    category_names = split_inline_category_list(categories_blob)
    if (
        not category_names
        or len(category_names) < 2
        or len(category_names) > 6
    ):
        return None

    lowered_text = ten_k_text.lower()
    if (
        "services" not in {name.lower() for name in category_names}
        and any(term in lowered_text for term in ("services revenue", "technical support services", "advanced services"))
    ):
        category_names.append("Services")

    segments = []
    seen: set[str] = set()
    for name in category_names:
        cleaned_name = normalize_text(name).strip(",;")
        if not cleaned_name:
            continue
        slug = slugify(cleaned_name)
        if slug in seen:
            continue
        seen.add(slug)
        segments.append(
            {
                "segment_id": f"seg_{slugify(company_id)}_{slug}",
                "segment_name": cleaned_name,
                "description": NETWORKING_CATEGORY_DESCRIPTION_HINTS.get(
                    cleaned_name,
                    f"{cleaned_name} offerings disclosed in the company's business overview.",
                ),
                "revenue": None,
                "revenue_percent": None,
                "sources": source_ids,
            }
        )

    return segments if len(segments) >= 2 else None


def split_inline_category_list(value: str) -> list[str]:
    """Split an inline list such as 'Networking, Security, Collaboration and Observability'."""
    normalized = normalize_text(value)
    normalized = re.sub(r"\band\b", ",", normalized, flags=re.IGNORECASE)
    parts = [normalize_text(part) for part in normalized.split(",")]
    cleaned_parts = []
    for part in parts:
        if not part:
            continue
        if part.lower() in {"our products", "products", "technologies", "categories"}:
            continue
        cleaned_parts.append(part)
    return cleaned_parts


def extract_table_row_metrics(
    text: str,
    row_label: str,
    *,
    unit_multiplier: int = 1,
) -> tuple[int | None, float | None]:
    """Extract the latest revenue and share from a normalized table row."""
    normalized_text = normalize_text(text)
    start = normalized_text.lower().find(row_label.lower())
    if start == -1:
        return None, None

    narrative_label = row_label[6:] if row_label.lower().startswith("total ") else row_label
    narrative_start = normalized_text.lower().find(
        f"{narrative_label.lower()} increased",
        start + len(row_label),
    )
    if narrative_start == -1:
        snippet = normalized_text[start : start + 240]
    else:
        snippet = normalized_text[start:narrative_start]
    dollar_values = re.findall(r"\$\s*([\d,]+)", snippet)
    percent_values = re.findall(r"(?<!\$)(\d+(?:\.\d+)?)\s*%", snippet)

    revenue = None
    revenue_percent = None
    if dollar_values:
        revenue = int(dollar_values[-1].replace(",", "")) * unit_multiplier
    if percent_values:
        revenue_percent = float(percent_values[-1])
    return revenue, revenue_percent


def resolve_description(
    *,
    source_ids: list[str],
    source_documents: dict[str, dict[str, Any]],
    description_fallback: str,
    prefer_fallback: bool,
) -> str:
    """Resolve the best available description from fetched source docs."""
    if prefer_fallback:
        return description_fallback

    for source_id in source_ids:
        source_document = source_documents.get(source_id, {})
        for key in ("product_description", "meta_description"):
            value = normalize_text(source_document.get(key, ""))
            if value:
                return first_sentence(value)

        title = normalize_text(source_document.get("title", ""))
        title_key = normalize_text(description_fallback).lower()
        if title and title.lower() not in {title_key, title_key.replace(" products", "").strip()}:
            return first_sentence(title)

        candidate = select_best_product_description_candidate(
            source_document.get("text", ""),
            fallback=description_fallback,
        )
        if candidate:
            return candidate

    return description_fallback


def select_best_product_description_candidate(text: str, *, fallback: str) -> str:
    """Pick a usable product description from a source text blob."""
    fallback_lower = normalize_text(fallback).lower()
    fallback_tokens = {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9\-]+", fallback_lower)
        if len(token) > 2
    }
    best_candidate = ""
    best_score = 0
    for candidate in candidate_sentences(text, limit=30):
        lowered = candidate.lower()
        if lowered == fallback_lower:
            continue
        if any(token in lowered for token in PRODUCT_DESCRIPTION_NEGATIVE_HINTS):
            continue
        if len(candidate) < 35:
            continue
        overlap = sum(1 for token in fallback_tokens if token in lowered)
        score = overlap * 8
        if any(
            token in lowered
            for token in (
                "provides",
                "offers",
                "powered",
                "supports",
                "designed",
                "build",
                "performance",
                "automation",
                "orchestration",
                "visibility",
                "connectivity",
            )
        ):
            score += 10
        if lowered.endswith("home"):
            score -= 25
        if "view all" in lowered or "get started" in lowered:
            score -= 20
        if score > best_score:
            best_candidate = candidate
            best_score = score

    return best_candidate if best_score > 0 else ""


def candidate_sentences(text: str, *, limit: int) -> list[str]:
    """Extract sentence-like chunks from mixed source text."""
    candidates = []
    raw_lines = [line for line in str(text).splitlines() if normalize_text(line)]
    if not raw_lines:
        raw_lines = [str(text)]

    for raw_line in raw_lines:
        line = normalize_text(raw_line)
        parts = re.split(r"(?<=[.!?])\s+", line)
        if len(parts) == 1:
            parts = [line]
        for part in parts:
            cleaned = normalize_text(part)
            if not cleaned:
                continue
            if len(cleaned) > 320:
                cleaned = cleaned[:320].rsplit(" ", 1)[0].strip()
            candidates.append(cleaned)
            if len(candidates) >= limit:
                return candidates

    return candidates


def classify_keywords(text: str, mapping: dict[str, list[str]]) -> list[str]:
    """Map raw text into normalized labels using keyword rules."""
    normalized_text = text.lower()
    labels = []
    for label, keywords in mapping.items():
        if any(keyword_matches(normalized_text, keyword) for keyword in keywords):
            labels.append(label)
    return labels


def merge_unique(*groups: list[str]) -> list[str]:
    """Merge lists while preserving order and removing duplicates."""
    seen: set[str] = set()
    merged: list[str] = []
    for group in groups:
        for item in group:
            cleaned = normalize_text(str(item))
            if not cleaned or cleaned.casefold() in seen:
                continue
            seen.add(cleaned.casefold())
            merged.append(cleaned)
    return merged


def map_product_to_segment(
    text_blob: str,
    segments_by_id: dict[str, dict[str, Any]],
    default_segment_id: str,
    *,
    profile: dict[str, Any],
) -> str:
    """Map an inferred product to the most relevant segment."""
    if len(segments_by_id) == 1:
        return default_segment_id

    best_segment_id = default_segment_id
    best_score = -1
    normalized_blob = text_blob.lower()
    segment_keyword_rules = profile.get("segment_keyword_rules", {})
    for segment_id, segment in segments_by_id.items():
        score = 0
        for keyword in segment_keyword_rules.get(segment["segment_name"], []):
            if keyword.lower() in normalized_blob:
                score += 3
        tokens = {
            token
            for token in re.findall(r"[a-z0-9][a-z0-9\-]+", f"{segment['segment_name']} {segment['description']}".lower())
            if len(token) > 2
        }
        score += sum(1 for token in tokens if token in normalized_blob)
        if score > best_score:
            best_segment_id = segment_id
            best_score = score
    return best_segment_id


def infer_product_family(
    product_name: str,
    *,
    company_name: str,
    profile: dict[str, Any],
) -> str:
    """Infer a stable product-family label from a product name."""
    words = [word for word in product_name.split() if word]
    if len(words) >= 2 and words[0].isdigit():
        return " ".join(words[:2])
    brand_tokens = {token.lower() for token in profile.get("family_brand_tokens", set())}
    brand_tokens.update(token.lower() for token in company_name.split() if token)
    filtered_words = words[:]
    while len(filtered_words) > 1 and filtered_words[0].lower().strip("|") in brand_tokens:
        filtered_words = filtered_words[1:]
    if len(filtered_words) >= 2 and filtered_words[0].isdigit():
        return " ".join(filtered_words[:2])
    return filtered_words[0] if filtered_words else (words[0] if words else product_name)


def build_generic_importance_note(
    source: dict[str, Any],
    text_blob: str,
    *,
    profile_name: str,
) -> str:
    """Create a lightweight importance note for inferred products."""
    note = "Automatically discovered from an official product or offering page."
    lowered = text_blob.lower()
    if any(term in lowered for term in ("flagship", "leading", "popular", "high-performing", "core")):
        note = "Automatically discovered from an official offering page with language suggesting strategic importance."
    if profile_name == "fintech_brokerage" and any(
        term in lowered for term in ("subscription", "gold", "wallet", "crypto", "managed portfolio", "advisor")
    ):
        note = "Automatically discovered from an official fintech or brokerage offering page with product-language suggesting commercial relevance."
    if source.get("type") == "product_index":
        note = "Automatically inferred from an official product index page; may need human review for product granularity."
    return note


def normalize_product_name(value: str, *, company_name: str) -> str:
    """Clean a page title into a product-like name."""
    cleaned = normalize_text(value)
    company_pattern = re.escape(company_name)
    cleaned = re.sub(rf"\s*[-|:]\s*{company_pattern}.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*[-|:]\s*Robinhood.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*[-|:]\s*Ciena.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*\b(official site|overview|product page)\b\s*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^\s*all\s+", "", cleaned, flags=re.IGNORECASE)
    return normalize_text(cleaned)


def is_generic_product_name(value: str) -> bool:
    """Filter out non-product names from inferred offering pages."""
    lowered = value.lower()
    return lowered in GENERIC_PRODUCT_NAMES


def should_skip_inferred_product(
    source: dict[str, Any],
    document: dict[str, Any],
    product_name: str,
    *,
    profile: dict[str, Any],
) -> bool:
    """Skip obvious non-product pages from generic inference."""
    url = source.get("url", "").lower()
    title = normalize_text(source.get("title", "")).lower()
    description = normalize_text(document.get("product_description") or document.get("meta_description") or document.get("title") or "").lower()
    combined = " ".join([url, title, description, product_name.lower()])

    if any(token in combined for token in ("page not found", "sitemap", "sign up", "signup", "stock price quote", "quote & news")):
        return True
    if any(token in url for token in ("/stocks/", "/etfs/", "/signup", "/learn/", "/social/", "/partner", "/ventures/")):
        return True
    if url.startswith("https://go."):
        return True
    if "investor index" in combined:
        return True
    if re.search(r"/stocks/[a-z0-9\-]{1,8}/?$", url):
        return True

    if product_name.lower() in profile.get("generic_product_names", set()):
        return True
    if any(token in combined for token in profile.get("skip_combined_tokens", set())):
        return True
    if any(token in url for token in profile.get("skip_url_tokens", set())):
        return True
    if any(url.startswith(prefix) for prefix in profile.get("skip_host_prefixes", set())):
        return True

    if has_core_offering_path_hint(source, profile=profile):
        return False

    if source.get("type") == "product_index":
        return True

    return False


def has_core_offering_path_hint(
    source: dict[str, Any],
    *,
    profile: dict[str, Any],
) -> bool:
    """Return whether the source URL carries a strong product-path hint."""
    path = source.get("url", "").lower()
    offering_hints = set(CORE_OFFERING_PATH_HINTS)
    offering_hints.update(profile.get("core_offering_path_hints", set()))
    return any(hint in path for hint in offering_hints)


def has_descriptive_product_copy(description: str, product_name: str) -> bool:
    """Return whether product copy contains more than a bare title or slogan."""
    normalized_description = normalize_text(description)
    normalized_name = normalize_text(product_name)
    if not normalized_description or normalized_description.lower() == normalized_name.lower():
        return False
    return len(normalized_description.split()) >= 5


def passes_product_confidence_gate(
    *,
    product_name: str,
    profile: dict[str, Any],
    routing_decision: dict[str, Any],
    candidate_score: int,
    signal_group_count: int,
    description_signal: bool,
    path_signal: bool,
) -> bool:
    """Abstain from weak inferred products rather than over-extracting."""
    gate = profile.get("inferred_product_gate", {})
    min_candidate_score = int(gate.get("min_candidate_score", 4))
    min_signal_groups = int(gate.get("min_signal_groups", 1))
    require_description_signal = bool(gate.get("require_description_signal", False))
    require_path_hint = bool(gate.get("require_path_hint", False))

    if routing_decision.get("support_level") == "fallback":
        min_candidate_score = max(
            min_candidate_score,
            int(gate.get("generic_fallback_min_candidate_score", min_candidate_score + 1)),
        )
        min_signal_groups = max(
            min_signal_groups,
            int(gate.get("generic_fallback_min_signal_groups", 2)),
        )

    if candidate_score < min_candidate_score:
        return False
    if signal_group_count < min_signal_groups:
        return False
    if require_description_signal and not description_signal:
        return False
    if require_path_hint and not path_signal:
        return False
    if routing_decision.get("routing_mode") == "text_inference" and not (path_signal or signal_group_count >= 2):
        return False
    if routing_decision.get("support_level") == "fallback" and not (path_signal and description_signal):
        return False
    if len(product_name.split()) <= 1 and signal_group_count == 0:
        return False
    return True


def replace_first_person(text: str, company_name: str) -> str:
    """Convert a first-person company statement into third person."""
    normalized = normalize_text(text)
    replacements = {
        "we are": f"{company_name} is",
        "we operate": f"{company_name} operates",
        "we provide": f"{company_name} provides",
        "we offer": f"{company_name} offers",
        "our company is": f"{company_name} is",
    }
    for prefix, replacement in replacements.items():
        if normalized.lower().startswith(prefix):
            suffix = normalized[len(prefix):].strip()
            return f"{replacement} {suffix}".strip()
    return normalized


def first_sentence(text: str) -> str:
    """Return the first sentence-like chunk of text."""
    normalized = normalize_text(text)
    if not normalized:
        return ""
    match = re.search(r"^(.{0,400}?[.!?])(?:\s|$)", normalized)
    return match.group(1).strip() if match else normalized[:400].strip()


def normalize_text(text: str) -> str:
    """Normalize whitespace."""
    return re.sub(r"\s+", " ", str(text)).strip()


def slugify(value: str) -> str:
    """Slugify text for IDs."""
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company-id", required=True)
    parser.add_argument("--company-name", required=True)
    parser.add_argument("--ticker", required=True)
    parser.add_argument(
        "--domain",
        action="append",
        dest="domains",
        required=True,
        help="Official domain. Repeat for multiple domains.",
    )
    parser.add_argument(
        "--bootstrap-path",
        default="",
        help="Optional path to a company bootstrap JSON file.",
    )
    parser.add_argument(
        "--profile",
        default="",
        help="Optional industry profile, for example fintech_brokerage.",
    )
    parser.add_argument(
        "--source-inventory-path",
        default="",
        help="Optional path to a prebuilt source inventory JSON file.",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="Prompt used when source discovery is needed.",
    )
    parser.add_argument("--max-discovery-pages", type=int, default=20)
    parser.add_argument("--max-discovery-depth", type=int, default=1)
    parser.add_argument("--max-sitemap-urls-per-domain", type=int, default=50)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--fail-fast", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    master_record = build_company_anchor(
        company_id=args.company_id,
        company_name=args.company_name,
        ticker=args.ticker,
        official_domains=args.domains,
        profile_name=args.profile or None,
        discovery_prompt=args.prompt,
        refresh=args.refresh,
        fail_fast=args.fail_fast,
        bootstrap_path=args.bootstrap_path or None,
        source_inventory_path=args.source_inventory_path or None,
        max_discovery_pages=args.max_discovery_pages,
        max_discovery_depth=args.max_discovery_depth,
        max_sitemap_urls_per_domain=args.max_sitemap_urls_per_domain,
    )
    print("Wrote generic anchor-company outputs:")
    print("-", company_master_path(args.company_id))
    print("-", company_profile_path(args.company_id))
    print("-", company_classification_path(args.company_id))
    print("-", company_routing_path(args.company_id))
    print("-", company_segments_path(args.company_id))
    print("-", company_products_path(args.company_id))
    print("-", company_sources_path(args.company_id))
    print("Segment count:", len(master_record["segments"]))
    print("Product count:", len(master_record["products"]))


__all__ = [
    "build_company_anchor",
]


if __name__ == "__main__":
    main()
