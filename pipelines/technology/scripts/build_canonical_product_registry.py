"""Build a stable product registry, change candidates, and completeness scorecard."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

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


HARDWARE_SUPPLEMENT = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
    / "outputs"
    / "official_site_product_supplement_catalog.json"
)
SOFTWARE_SUPPLEMENT = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101010_software_and_computer_services"
    / "outputs"
    / "official_site_product_supplement_catalog.json"
)
REGISTRY_VERSION = "canonical_product_registry_v2"

REGISTRY_FIELDS = [
    "product_id",
    "ticker",
    "company_name",
    "canonical_name",
    "normalized_name",
    "aliases",
    "entity_class",
    "granularity",
    "subsector_codes",
    "product_lanes",
    "description",
    "description_status",
    "source_types",
    "source_product_row_count",
    "company_product_evidence_url",
    "evidence_scope",
    "registry_confidence",
    "active_status",
    "first_seen_at",
    "last_seen_at",
    "registry_version",
]

ALIAS_FIELDS = [
    "alias_id",
    "product_id",
    "ticker",
    "raw_product_row_id",
    "listing_id",
    "alias",
    "normalized_alias",
    "source",
    "subsector_code",
]

CANDIDATE_FIELDS = [
    "candidate_id",
    "ticker",
    "company_name",
    "candidate_name",
    "normalized_candidate_name",
    "candidate_description",
    "source_url",
    "evidence_path",
    "evidence_strength",
    "best_existing_product_id",
    "best_existing_product_name",
    "name_match_score",
    "proposed_action",
    "review_priority",
    "review_question",
    "human_decision",
    "reviewed_canonical_name",
    "reviewed_entity_class",
    "human_note",
    "reviewed_at",
]

SCORECARD_FIELDS = [
    "ticker",
    "company_name",
    "market_cap_usd",
    "include_in_product_display",
    "product_count",
    "specific_product_count",
    "named_product_line_count",
    "needs_review_product_count",
    "product_identity_score",
    "description_score",
    "official_source_score",
    "numeric_revenue_score",
    "quarter_history_score",
    "comparable_score",
    "human_validation_score",
    "freshness_score",
    "completeness_score",
    "completeness_label",
    "latest_official_source_date",
    "next_best_action",
]

CLASS_PRIORITY = {
    "needs_review": 0,
    "product_category": 1,
    "named_product_line": 2,
    "specific_product": 3,
}

GENERIC_NAMES = {
    "product",
    "products",
    "solution",
    "solutions",
    "services",
    "technology",
    "technologies",
    "applications",
    "platform",
    "platforms",
    "portfolio",
    "learn more",
    "read more",
}

PRODUCT_TERMS = {
    "accelerator", "adapter", "amplifier", "antenna", "asic", "camera", "chip", "chipset",
    "connector", "controller", "cpu", "device", "drive", "equipment", "fpga", "gpu", "ic",
    "inverter", "laser", "memory", "module", "platform", "processor", "sensor", "server",
    "software", "soc", "ssd", "switch", "system", "tool", "transceiver",
}

MARKETING_OR_NEWS_PATTERNS = re.compile(
    r"\b(announc(?:e|es|ed|ing)|award|blog|built for the future|comprehensive|contact us|"
    r"financial results|learn more|news|one platform|orders? exceeding|press release|"
    r"receives?|revolutioniz(?:e|es|ing)|showcase|subscribe|unleashing|webinar|whitepaper)\b",
    re.I,
)


def build_canonical_product_registry(
    *, output_dir: Path = CONTINUOUS_OUTPUT_DIR, db_path: Path = SERVING_DB_PATH
) -> dict[str, Any]:
    """Create versioned product and company completeness outputs without mutating inputs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_at = utc_now()
    prior_rows = read_csv(output_dir / "canonical_product_registry.csv")
    prior_by_id = {row["product_id"]: row for row in prior_rows}

    raw_products, company_names = load_products(db_path)
    evidence_urls = load_company_product_urls(db_path)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in raw_products:
        normalized = normalize_text(row["name"])
        if normalized:
            grouped[(row["ticker"], normalized)].append(row)

    registry: list[dict[str, Any]] = []
    aliases: list[dict[str, Any]] = []
    for (ticker, normalized), rows in sorted(grouped.items()):
        product_id = stable_id("prd", ticker, normalized)
        prior = prior_by_id.get(product_id, {})
        canonical_name = choose_canonical_name(rows)
        entity_class = choose_entity_class(rows)
        description = choose_description(rows)
        source_types = sorted({str(row.get("source") or "pipeline") for row in rows})
        raw_aliases = sorted({str(row["name"]).strip() for row in rows if str(row["name"]).strip()})
        prior_aliases = [item.strip() for item in str(prior.get("aliases") or "").split("|") if item.strip()]
        all_aliases = sorted(set(raw_aliases + prior_aliases), key=lambda value: (normalize_text(value) != normalized, len(value), value))
        registry_confidence = product_confidence(entity_class, description, ticker in evidence_urls)
        registry.append(
            {
                "product_id": product_id,
                "ticker": ticker,
                "company_name": company_names.get(ticker, ""),
                "canonical_name": canonical_name,
                "normalized_name": normalized,
                "aliases": " | ".join(all_aliases),
                "entity_class": entity_class,
                "granularity": choose_granularity(rows),
                "subsector_codes": " | ".join(sorted({str(row.get("subsector_code") or "") for row in rows if row.get("subsector_code")})),
                "product_lanes": " | ".join(sorted({str(row.get("product_lane") or "") for row in rows if row.get("product_lane")})),
                "description": description,
                "description_status": "available" if description else "missing",
                "source_types": " | ".join(source_types),
                "source_product_row_count": len(rows),
                "company_product_evidence_url": evidence_urls.get(ticker, ""),
                "evidence_scope": "company_product_catalog" if ticker in evidence_urls else "",
                "registry_confidence": f"{registry_confidence:.4f}",
                "active_status": "possibly_active" if entity_class == "needs_review" else "active",
                "first_seen_at": prior.get("first_seen_at") or generated_at,
                "last_seen_at": generated_at,
                "registry_version": REGISTRY_VERSION,
            }
        )
        for row in rows:
            aliases.append(
                {
                    "alias_id": stable_id("als", ticker, row["id"], row["name"]),
                    "product_id": product_id,
                    "ticker": ticker,
                    "raw_product_row_id": row["id"],
                    "listing_id": row["listing_id"],
                    "alias": row["name"],
                    "normalized_alias": normalize_text(row["name"]),
                    "source": row.get("source") or "pipeline",
                    "subsector_code": row.get("subsector_code") or "",
                }
            )

    current_ids = {row["product_id"] for row in registry}
    retired_count = 0
    for prior in prior_rows:
        if prior["product_id"] in current_ids:
            continue
        preserved = dict(prior)
        preserved.update({"active_status": "possibly_inactive", "last_seen_at": generated_at})
        registry.append(preserved)
        retired_count += 1

    product_review_rows = read_csv(output_dir / "human_product_candidate_registry.csv")
    reviewed_stats = apply_human_product_decisions(
        registry=registry,
        aliases=aliases,
        review_rows=product_review_rows,
        prior_by_id=prior_by_id,
        generated_at=generated_at,
    )

    registry_by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in registry:
        if row["active_status"] != "possibly_inactive":
            registry_by_ticker[row["ticker"]].append(row)
    prior_candidate_decisions = {
        row["candidate_id"]: row
        for row in read_csv(output_dir / "new_product_candidate_queue.csv")
        if row.get("candidate_id")
    }
    for row in product_review_rows:
        candidate_id = row.get("candidate_id", "")
        if not candidate_id:
            continue
        prior_candidate_decisions[candidate_id] = {
            **prior_candidate_decisions.get(candidate_id, {}),
            "human_decision": row.get("human_decision", ""),
            "reviewed_canonical_name": row.get("reviewed_canonical_name", ""),
            "reviewed_entity_class": row.get("reviewed_entity_class", ""),
            "human_note": row.get("human_note", ""),
            "reviewed_at": row.get("reviewed_at", ""),
        }
    candidates, candidate_stats = build_new_product_candidates(
        registry_by_ticker,
        company_names,
        prior_candidate_decisions=prior_candidate_decisions,
        live_candidate_path=output_dir / "live_product_candidate_evidence.csv",
    )
    scorecard = build_company_completeness_scorecard(db_path, registry_by_ticker, output_dir)

    write_csv(output_dir / "canonical_product_registry.csv", registry, REGISTRY_FIELDS)
    write_csv(output_dir / "product_alias_registry.csv", aliases, ALIAS_FIELDS)
    write_csv(output_dir / "new_product_candidate_queue.csv", candidates, CANDIDATE_FIELDS)
    write_csv(output_dir / "company_information_completeness.csv", scorecard, SCORECARD_FIELDS)

    summary = {
        "status": "generated_shadow_only",
        "generated_at": generated_at,
        "registry_version": REGISTRY_VERSION,
        "source_product_row_count": len(raw_products),
        "canonical_product_count": len(registry) - retired_count,
        "retained_inactive_product_count": retired_count,
        "alias_row_count": len(aliases),
        "company_count": len(registry_by_ticker),
        "entity_class_counts": dict(Counter(row["entity_class"] for row in registry if row["active_status"] != "possibly_inactive")),
        "new_product_candidate_count": len(candidates),
        "candidate_stats": candidate_stats,
        "reviewed_product_decision_stats": reviewed_stats,
        "completeness_company_count": len(scorecard),
        "average_completeness_score": round(sum(safe_float(row["completeness_score"]) for row in scorecard) / max(len(scorecard), 1), 2),
        "production_database_mutated": False,
    }
    write_json(output_dir / "canonical_product_registry_summary.json", summary)
    return summary


def load_products(db_path: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    query = """
        SELECT p.id, p.listing_id, p.ticker, p.name, p.description, p.granularity,
               p.source, p.name_class, l.subsector_code, l.product_lane, c.name company_name
        FROM products p
        JOIN listings l ON l.id = p.listing_id
        JOIN companies c ON c.ticker = p.ticker
    """
    with connect_read_only(db_path) as connection:
        rows = [dict(row) for row in connection.execute(query).fetchall()]
    return rows, {row["ticker"]: row["company_name"] for row in rows}


def load_company_product_urls(db_path: Path) -> dict[str, str]:
    with connect_read_only(db_path) as connection:
        rows = connection.execute(
            """
            SELECT ticker, MIN(value) source_url
            FROM evidence
            WHERE kind='url' AND value LIKE 'http%' AND context IN ('named_products','manual_product_backfill')
            GROUP BY ticker
            """
        ).fetchall()
    return {str(row["ticker"]): str(row["source_url"]) for row in rows}


def apply_human_product_decisions(
    *,
    registry: list[dict[str, Any]],
    aliases: list[dict[str, Any]],
    review_rows: list[dict[str, str]],
    prior_by_id: dict[str, dict[str, str]],
    generated_at: str,
) -> dict[str, int]:
    """Promote only explicit human product decisions into the shadow registry."""
    stats: Counter[str] = Counter()
    by_id = {row["product_id"]: row for row in registry}
    by_ticker_name = {(row["ticker"], row["normalized_name"]): row for row in registry}
    existing_alias_ids = {row["alias_id"] for row in aliases}
    for review in review_rows:
        decision = str(review.get("human_decision") or "")
        ticker = str(review.get("ticker") or "").upper()
        candidate_name = str(review.get("reviewed_canonical_name") or review.get("candidate_name") or "").strip()
        normalized = normalize_text(candidate_name)
        if not ticker or not normalized:
            stats["invalid_review_row"] += 1
            continue
        if decision == "reject":
            stats["human_rejected"] += 1
            continue
        if decision == "add_alias":
            target = by_id.get(str(review.get("best_existing_product_id") or ""))
            if not target:
                stats["invalid_alias_target"] += 1
                continue
            alias_id = stable_id("als_review", ticker, review.get("candidate_id"), candidate_name)
            if alias_id not in existing_alias_ids:
                aliases.append(
                    {
                        "alias_id": alias_id,
                        "product_id": target["product_id"],
                        "ticker": ticker,
                        "raw_product_row_id": "",
                        "listing_id": "",
                        "alias": candidate_name,
                        "normalized_alias": normalized,
                        "source": "human_product_candidate_registry",
                        "subsector_code": "",
                    }
                )
                existing_alias_ids.add(alias_id)
            target_aliases = {item.strip() for item in str(target.get("aliases") or "").split("|") if item.strip()}
            target_aliases.add(candidate_name)
            target["aliases"] = " | ".join(sorted(target_aliases))
            stats["human_alias_added"] += 1
            continue
        if decision != "create_product":
            stats["unrecognized_decision"] += 1
            continue
        if (ticker, normalized) in by_ticker_name:
            stats["already_present"] += 1
            continue
        product_id = stable_id("prd", ticker, normalized)
        prior = prior_by_id.get(product_id, {})
        row = {
            "product_id": product_id,
            "ticker": ticker,
            "company_name": review.get("company_name", ""),
            "canonical_name": candidate_name,
            "normalized_name": normalized,
            "aliases": candidate_name,
            "entity_class": review.get("reviewed_entity_class") or "named_product_line",
            "granularity": "named_product_or_platform",
            "subsector_codes": "",
            "product_lanes": "",
            "description": str(review.get("candidate_description") or "")[:600],
            "description_status": "available" if review.get("candidate_description") else "missing",
            "source_types": "human_reviewed_official_product_page",
            "source_product_row_count": 0,
            "company_product_evidence_url": review.get("source_url", ""),
            "evidence_scope": "candidate_specific_official_page",
            "registry_confidence": "0.9800",
            "active_status": "active",
            "first_seen_at": prior.get("first_seen_at") or review.get("reviewed_at") or generated_at,
            "last_seen_at": generated_at,
            "registry_version": REGISTRY_VERSION,
        }
        registry.append(row)
        by_id[product_id] = row
        by_ticker_name[(ticker, normalized)] = row
        alias_id = stable_id("als_review", ticker, review.get("candidate_id"), candidate_name)
        aliases.append(
            {
                "alias_id": alias_id,
                "product_id": product_id,
                "ticker": ticker,
                "raw_product_row_id": "",
                "listing_id": "",
                "alias": candidate_name,
                "normalized_alias": normalized,
                "source": "human_product_candidate_registry",
                "subsector_code": "",
            }
        )
        existing_alias_ids.add(alias_id)
        stats["human_product_created"] += 1
    return dict(stats)


def choose_canonical_name(rows: list[dict[str, Any]]) -> str:
    return min(
        (str(row["name"]).strip() for row in rows if str(row["name"]).strip()),
        key=lambda value: (len(value) > 100, len(value), value.lower()),
    )


def choose_entity_class(rows: list[dict[str, Any]]) -> str:
    classes = [str(row.get("name_class") or "needs_review") for row in rows]
    return max(classes, key=lambda value: CLASS_PRIORITY.get(value, 0))


def choose_granularity(rows: list[dict[str, Any]]) -> str:
    priority = {"model_or_sku": 3, "named_product_or_platform": 2, "product_family": 1}
    values = [str(row.get("granularity") or "") for row in rows]
    return max(values, key=lambda value: priority.get(value, 0), default="")


def choose_description(rows: list[dict[str, Any]]) -> str:
    candidates = [str(row.get("description") or "").strip() for row in rows]
    candidates = [value for value in candidates if value and not obvious_description_noise(value)]
    if not candidates:
        return ""
    return max(candidates, key=lambda value: (sentence_quality(value), min(len(value), 500)))[:600]


def sentence_quality(value: str) -> int:
    score = 0
    if 30 <= len(value) <= 360:
        score += 2
    if value.endswith((".", "!", "?")):
        score += 1
    if not re.search(r"\b(log in|read more|cookie|contact us|register)\b", value, re.I):
        score += 2
    return score


def obvious_description_noise(value: str) -> bool:
    return bool(re.search(r"\b(log in|register|cookie policy|privacy policy|read more about)\b", value, re.I))


def product_confidence(entity_class: str, description: str, has_official_url: bool) -> float:
    base = {
        "specific_product": 0.78,
        "named_product_line": 0.70,
        "product_category": 0.52,
        "needs_review": 0.28,
    }.get(entity_class, 0.25)
    return bounded(base + (0.08 if description else 0.0) + (0.08 if has_official_url else 0.0))


def build_new_product_candidates(
    registry_by_ticker: dict[str, list[dict[str, Any]]],
    company_names: dict[str, str],
    *,
    prior_candidate_decisions: dict[str, dict[str, str]] | None = None,
    live_candidate_path: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    source_products = []
    for path in [HARDWARE_SUPPLEMENT, SOFTWARE_SUPPLEMENT]:
        source_products.extend(read_json(path, {}).get("products", []))
    if live_candidate_path:
        source_products.extend(read_csv(live_candidate_path))
    stats: Counter[str] = Counter()
    candidates = []
    seen: set[tuple[str, str, str]] = set()
    for item in source_products:
        ticker = str(item.get("ticker") or "").upper()
        candidate_name = str(item.get("product_name") or "").strip()
        normalized = normalize_text(candidate_name)
        source_url = str(item.get("source_url") or "")
        key = (ticker, normalized, source_url)
        if not ticker or not normalized or key in seen:
            continue
        seen.add(key)
        existing = registry_by_ticker.get(ticker, [])
        exact = next((row for row in existing if row["normalized_name"] == normalized), None)
        if exact:
            stats["already_registered"] += 1
            continue
        best_row: dict[str, Any] | None = None
        best_score = 0.0
        for row in existing:
            score = SequenceMatcher(None, normalized, row["normalized_name"]).ratio()
            if score > best_score:
                best_score = score
                best_row = row
        noise = candidate_is_noise(candidate_name, source_url)
        distinctive = distinctive_product_candidate(candidate_name, source_url)
        evidence_strength = safe_float(item.get("confidence"), 0.0)
        if noise:
            action = "reject_noise"
            priority = "low"
        elif best_score >= 0.92:
            action = "add_alias_after_review"
            priority = "medium"
        elif distinctive and source_url and evidence_strength >= 0.80:
            action = "create_provisional_product"
            priority = "high"
        else:
            action = "manual_review_required"
            priority = "medium"
        prior = (prior_candidate_decisions or {}).get(stable_id("pcd", ticker, candidate_name, source_url), {})
        human_decision = str(prior.get("human_decision") or "")
        if human_decision == "reject":
            action = "human_rejected"
            priority = "none"
        elif human_decision == "add_alias":
            action = "human_approved_alias"
            priority = "none"
        stats[action] += 1
        candidate_id = stable_id("pcd", ticker, candidate_name, source_url)
        prior = (prior_candidate_decisions or {}).get(candidate_id, {})
        candidates.append(
            {
                "candidate_id": candidate_id,
                "ticker": ticker,
                "company_name": company_names.get(ticker, str(item.get("company_name") or "")),
                "candidate_name": candidate_name,
                "normalized_candidate_name": normalized,
                "candidate_description": str(item.get("product_description") or "")[:600],
                "source_url": source_url,
                "evidence_path": str(item.get("evidence_path") or ""),
                "evidence_strength": f"{evidence_strength:.4f}",
                "best_existing_product_id": (best_row or {}).get("product_id", ""),
                "best_existing_product_name": (best_row or {}).get("canonical_name", ""),
                "name_match_score": f"{best_score:.4f}",
                "proposed_action": action,
                "review_priority": priority,
                "review_question": review_question(action, candidate_name, (best_row or {}).get("canonical_name", "")),
                "human_decision": prior.get("human_decision", ""),
                "reviewed_canonical_name": prior.get("reviewed_canonical_name", ""),
                "reviewed_entity_class": prior.get("reviewed_entity_class", ""),
                "human_note": prior.get("human_note", ""),
                "reviewed_at": prior.get("reviewed_at", ""),
            }
        )
    priority = {"high": 0, "medium": 1, "low": 2, "none": 3}
    candidates.sort(key=lambda row: (priority[row["review_priority"]], -safe_float(row["evidence_strength"]), row["ticker"], row["candidate_name"]))
    return candidates, dict(stats)


def candidate_is_noise(value: str, source_url: str = "") -> bool:
    normalized = normalize_text(value)
    if normalized in GENERIC_NAMES or len(normalized) < 3:
        return True
    if len(normalized.split()) > 14 or len(value) > 140:
        return True
    if MARKETING_OR_NEWS_PATTERNS.search(value):
        return True
    if re.search(r"\$\s*\d|\b20\d{2}\b", value):
        return True
    return bool(re.search(r"\b(contact|privacy|cookie|investor|careers|read more|learn more)\b", normalized))


def distinctive_product_candidate(value: str, source_url: str) -> bool:
    """Require product-like morphology before any automatic provisional creation."""
    normalized = normalize_text(value)
    tokens = set(normalized.split())
    if not normalized or len(value) > 90 or len(tokens) > 10:
        return False
    url_path = source_url.lower()
    official_product_path = "/product" in url_path and not re.search(r"/(news|press|blog|events?)/", url_path)
    has_product_term = bool(tokens & PRODUCT_TERMS)
    has_model_shape = bool(
        re.search(r"\b[A-Z]{2,}[A-Z0-9-]*\d[A-Z0-9-]*\b", value)
        or re.search(r"\b[A-Z][A-Za-z]+[- ]?[A-Z]*\d{2,}\w*\b", value)
    )
    return official_product_path and (has_product_term or has_model_shape)


def review_question(action: str, candidate: str, existing: str) -> str:
    if action == "add_alias_after_review":
        return f"Is {candidate} an alias or model variant of {existing}?"
    if action == "create_provisional_product":
        return f"Does the official source prove that {candidate} is a distinct active product or product line?"
    if action == "reject_noise":
        return f"Confirm that {candidate} is page chrome or marketing text rather than a product."
    return f"Verify whether {candidate} is a product, category, service, or unsupported marketing phrase."


def build_company_completeness_scorecard(
    db_path: Path,
    registry_by_ticker: dict[str, list[dict[str, Any]]],
    output_dir: Path,
) -> list[dict[str, Any]]:
    with connect_read_only(db_path) as connection:
        companies = [dict(row) for row in connection.execute("SELECT ticker,name,market_cap_usd,include_in_product_display FROM companies").fetchall()]
        numeric = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM revenue_sources WHERE percent IS NOT NULL OR revenue_usd_millions IS NOT NULL GROUP BY ticker")
        segment_numeric = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM segment_market_revenue GROUP BY ticker")
        quarters = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM revenue_quarterly GROUP BY ticker")
        matches = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM product_matches GROUP BY ticker")
        human_nonreject = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM peers WHERE source='human' AND tier<>'reject' GROUP BY ticker")
        human_any = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM peers WHERE source='human' GROUP BY ticker")
        public_urls = grouped_counts(connection, "SELECT ticker, COUNT(*) n FROM evidence WHERE kind='url' AND value LIKE 'http%' GROUP BY ticker")
    latest_dates: dict[str, str] = {}
    for row in read_csv(output_dir / "source_document_registry.csv"):
        ticker = row.get("ticker", "")
        candidate_date = row.get("filed_date") or row.get("last_seen_at", "")[:10]
        if candidate_date and candidate_date > latest_dates.get(ticker, ""):
            latest_dates[ticker] = candidate_date

    scorecard = []
    today = date.today()
    for company in companies:
        ticker = company["ticker"]
        products = registry_by_ticker.get(ticker, [])
        class_counts = Counter(row["entity_class"] for row in products)
        product_count = len(products)
        if class_counts["specific_product"]:
            identity_score = 1.0
        elif class_counts["named_product_line"]:
            identity_score = 0.72
        elif product_count:
            identity_score = 0.42
        else:
            identity_score = 0.0
        description_score = sum(bool(row["description"]) for row in products) / max(product_count, 1)
        official_source_score = 1.0 if public_urls.get(ticker, 0) else 0.0
        if segment_numeric.get(ticker, 0):
            revenue_score = 1.0
        elif numeric.get(ticker, 0):
            revenue_score = 0.65
        else:
            revenue_score = 0.25
        quarter_score = bounded(quarters.get(ticker, 0) / 20.0)
        comparable_score = bounded(matches.get(ticker, 0) / 5.0)
        if human_nonreject.get(ticker, 0):
            human_score = 1.0
        elif human_any.get(ticker, 0):
            human_score = 0.45
        elif matches.get(ticker, 0):
            human_score = 0.20
        else:
            human_score = 0.0
        latest_date = latest_dates.get(ticker, "")
        freshness_score = freshness_from_date(latest_date, today)
        components = {
            "product_identity": identity_score,
            "description": description_score,
            "official_source": official_source_score,
            "numeric_revenue": revenue_score,
            "quarter_history": quarter_score,
            "comparable": comparable_score,
            "human_validation": human_score,
            "freshness": freshness_score,
        }
        weights = {
            "product_identity": 0.18,
            "description": 0.10,
            "official_source": 0.12,
            "numeric_revenue": 0.18,
            "quarter_history": 0.12,
            "comparable": 0.12,
            "human_validation": 0.10,
            "freshness": 0.08,
        }
        completeness = 100.0 * sum(components[key] * weights[key] for key in components)
        weakest = min(components, key=lambda key: (components[key], -weights[key]))
        scorecard.append(
            {
                "ticker": ticker,
                "company_name": company["name"],
                "market_cap_usd": company["market_cap_usd"] or "",
                "include_in_product_display": company["include_in_product_display"] or 0,
                "product_count": product_count,
                "specific_product_count": class_counts["specific_product"],
                "named_product_line_count": class_counts["named_product_line"],
                "needs_review_product_count": class_counts["needs_review"],
                "product_identity_score": f"{identity_score:.4f}",
                "description_score": f"{description_score:.4f}",
                "official_source_score": f"{official_source_score:.4f}",
                "numeric_revenue_score": f"{revenue_score:.4f}",
                "quarter_history_score": f"{quarter_score:.4f}",
                "comparable_score": f"{comparable_score:.4f}",
                "human_validation_score": f"{human_score:.4f}",
                "freshness_score": f"{freshness_score:.4f}",
                "completeness_score": f"{completeness:.2f}",
                "completeness_label": completeness_label(completeness),
                "latest_official_source_date": latest_date,
                "next_best_action": next_action(weakest),
            }
        )
    return sorted(scorecard, key=lambda row: (safe_float(row["completeness_score"]), -safe_float(row["market_cap_usd"]), row["ticker"]))


def grouped_counts(connection: Any, query: str) -> dict[str, int]:
    return {str(row["ticker"]): int(row["n"]) for row in connection.execute(query).fetchall()}


def freshness_from_date(value: str, today: date) -> float:
    if not value:
        return 0.0
    try:
        source_date = datetime.fromisoformat(value[:10]).date()
    except ValueError:
        return 0.0
    age = max((today - source_date).days, 0)
    if age <= 180:
        return 1.0
    if age <= 365:
        return 0.80
    if age <= 730:
        return 0.50
    return 0.20


def completeness_label(score: float) -> str:
    if score >= 85:
        return "high"
    if score >= 70:
        return "medium"
    if score >= 55:
        return "low"
    return "needs_more_research"


def next_action(component: str) -> str:
    return {
        "product_identity": "extract_specific_products_from_official_pages",
        "description": "clean_and_source_one_sentence_product_descriptions",
        "official_source": "attach_official_product_or_filing_url",
        "numeric_revenue": "extract_numeric_segment_or_product_revenue_anchor",
        "quarter_history": "backfill_sec_quarterly_revenue_history",
        "comparable": "generate_hybrid_product_comparable_candidates",
        "human_validation": "send_high_impact_pairs_to_active_learning_review",
        "freshness": "refresh_latest_sec_and_official_product_sources",
    }[component]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_canonical_product_registry(output_dir=args.output_dir, db_path=args.db_path)
    print("Canonical product registry generated in shadow mode.")
    print("canonical products:", summary["canonical_product_count"])
    print("new-product review candidates:", summary["new_product_candidate_count"])


if __name__ == "__main__":
    main()
