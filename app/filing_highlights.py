"""Revenue-focused filing highlights from the already validated serving evidence.

No web search, LLM claims, allocation, forecast or source mutation at request time.
"""
from collections import Counter
from datetime import date
import math
import re
from urllib.parse import urlparse

DIRECT_METHODS = {
    "direct_reported_context_xbrl", "direct_reported_scope_xbrl",
    "direct_reported_named_scope_xbrl", "direct_reported_named_scope_narrative",
    "official_narrative_rounded",
}
SOURCES = {"official_filing", "official_sec_filing", "official_earnings_release",
           "official_filing_exhibit", "official_cfo_commentary"}
QUALIFIERS = {"reported_at_filing_precision", "reported_exact", "reported_rounded",
              "approximately_reported", "calculated_from_reported"}


def rejection(row, as_of):
    if row.get("method") not in DIRECT_METHODS | {"sum_disclosed_geographies"}:
        return "unsupported_method"
    if row.get("source_type") not in SOURCES:
        return "unverified_source_type"
    if row.get("value_qualifier") not in QUALIFIERS:
        return "non_point_value_or_unknown_precision"
    value = row.get("revenue_amount")
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or value < 0:
        return "invalid_amount"
    source = urlparse(row.get("source_url", ""))
    if source.scheme != "https" or not source.hostname or source.username or source.password:
        return "invalid_source_url"
    if not re.fullmatch(r"[a-f0-9]{64}", row.get("source_sha256", "")) or not row.get("source_quote"):
        return "missing_source_trace"
    if not re.fullmatch(r"[A-Z]{3}", row.get("currency", "")):
        return "invalid_currency"
    try:
        start, end, filed = (date.fromisoformat(row[k]) for k in ["period_start", "period_end", "source_filed_date"])
        days = (end - start).days + 1
        valid_duration = 75 <= days <= 106 if row.get("period_type") == "Q" else 350 <= days <= 381 if row.get("period_type") == "FY" else False
        if not valid_duration or end > filed or filed > as_of:
            return "invalid_period_or_future_source"
    except (KeyError, ValueError, TypeError):
        return "missing_period_or_filed_date"
    return None


def observations(company, profile=None):
    if profile and profile.get("serving_policy", {}).get("catalog_mode", "replace") == "replace":
        return [dict(r, scope_kind=r["dimension"], scope_note="Customer, geographic and platform scopes are distinct.")
                for r in profile["revenue_observations"]]
    base = [dict(r, scope_id=s["scope_id"], name=s["name"], scope_kind=s["granularity"],
                 scope_note=s["scope_note"])
            for field in ["named_scopes", "reported_context"]
            for s in company[field] for r in s["observations"]]
    if not profile:
        return base
    def identity(r):
        if not r.get("xbrl_context"):
            return None
        return (r["source_sha256"], r["xbrl_context"], period_key(r), r["revenue_amount"])
    prior = {identity(r): r for r in base if identity(r)}
    mappings = {}
    for r in profile["revenue_observations"]:
        if identity(r) in prior:
            mappings.setdefault(r["scope_id"], set()).add(prior[identity(r)]["scope_id"])
    scoped = []
    for r in profile["revenue_observations"]:
        matched = prior.get(identity(r))
        aliases = mappings.get(r["scope_id"], set())
        scoped.append(dict(r, scope_id=next(iter(aliases)) if len(aliases)==1 else r["scope_id"],
                           scope_kind=matched["scope_kind"] if matched else r["dimension"],
                           scope_note=matched["scope_note"] if matched else r["scope_note"]))
    reviewed = {identity(r) for r in scoped if identity(r)}
    return scoped + [r for r in base if not identity(r) or identity(r) not in reviewed]


def period_key(row):
    return "|".join(row[k] for k in ["period_start", "period_end", "period_type", "currency"])


def prior_year(row, rows):
    """Compare only the same scope and disclosure vintage, including 52/53-week years."""
    candidates = []
    signature = ["scope_id", "period_type", "currency", "geography", "customer_scope", "sales_scope",
                 "xbrl_axis", "xbrl_member", "source_sha256", "value_qualifier"]
    for other in rows:
        if any(row.get(k) != other.get(k) for k in signature):
            continue
        start_gap = (date.fromisoformat(row["period_start"]) - date.fromisoformat(other["period_start"])).days
        end_gap = (date.fromisoformat(row["period_end"]) - date.fromisoformat(other["period_end"])).days
        if 350 <= start_gap <= 378 and 350 <= end_gap <= 378 and abs(start_gap - end_gap) <= 8:
            candidates.append(other)
    return candidates[0] if len(candidates) == 1 and candidates[0]["revenue_amount"] > 0 else None


def evidence(row):
    keys = ["period_start", "period_end", "period_type", "source_url", "source_filed_date",
            "source_sha256", "source_quote", "source_type", "xbrl_axis", "xbrl_member", "xbrl_context"]
    return {k: row.get(k) for k in keys}


def build(company, profile=None, *, as_of=None, release=None):
    from app.offering_store import merge_products, product_rows
    as_of = as_of or date.today()
    rejected = Counter()
    grouped = {}
    for row in observations(company, profile):
        reason = rejection(row, as_of)
        if reason:
            rejected[reason] += 1
            continue
        key = (row["scope_id"], period_key(row))
        grouped.setdefault(key, []).append(row)
    rows = []
    for candidates in grouped.values():
        signatures = {(r["revenue_amount"], r["value_qualifier"], r.get("xbrl_member")) for r in candidates}
        if len(signatures) != 1:
            rejected["conflicting_same_scope_period"] += len(candidates)
        else:
            rows.append(max(candidates, key=lambda r: (r["source_filed_date"], r["source_sha256"])))
    lookup = {(r["scope_id"], period_key(r)): r for r in rows}
    validated = []
    for row in rows:
        if row["method"] == "sum_disclosed_geographies":
            ids = row.get("input_scope_ids", [])
            parts = [lookup.get((scope, period_key(row))) for scope in ids]
            if (len(ids) < 2 or len(ids) != len(set(ids)) or
                    any(p is None or p["method"] not in DIRECT_METHODS for p in parts) or
                    abs(sum(p["revenue_amount"] for p in parts) - row["revenue_amount"]) > 1):
                rejected["unreconciled_derived_subtotal"] += 1
                continue
        validated.append(row)
    rows = validated
    priority = {"company": 0, "specific_model": 1, "platform_family": 1, "product_family": 1,
                "branded_service_suite": 1, "customer_segment": 2, "segment": 2,
                "product_service_category": 3, "geography": 4, "geography_rollup": 5, "customer_geography": 6}
    items = []
    for row in sorted(rows, key=lambda r: (priority.get(r["scope_kind"], 3), -r["revenue_amount"], r["scope_id"])):
        previous = prior_year(row, rows)
        calculated = row["method"] == "sum_disclosed_geographies"
        items.append({"id": row["scope_id"] + "|" + period_key(row), "period_key": period_key(row),
                      "scope_id": row["scope_id"], "label": row["name"], "scope_kind": row["scope_kind"],
                      "scope_note": row["scope_note"], "amount": row["revenue_amount"], "currency": row["currency"],
                      "value_qualifier": row["value_qualifier"], "method": row["method"],
                      "basis": "calculated_subtotal" if calculated else "official_disclosure",
                      "is_global_product_total": row.get("is_global_product_total", False),
                      "geography": row.get("geography"), "customer_scope": row.get("customer_scope"),
                      "sales_scope": row.get("sales_scope"),
                      "yoy_percent": (row["revenue_amount"] / previous["revenue_amount"] - 1) * 100 if previous else None,
                      "prior_amount": previous["revenue_amount"] if previous else None,
                      "comparison_basis": "same_scope_same_filing_vintage" if previous else "no_verified_same_vintage_comparison",
                      "evidence": [evidence(row)] + ([evidence(previous)] if previous else []),
                      "calculation_note": row.get("calculation_note"), "input_scope_ids": row.get("input_scope_ids", [])})
    periods = [{"key": key, "period_start": r["period_start"], "period_end": r["period_end"],
                "period_type": r["period_type"], "currency": r["currency"]}
               for key, r in sorted({period_key(r): r for r in rows}.items(), key=lambda p: (p[1]["period_end"], p[1]["period_type"] == "FY"), reverse=True)]
    quality = "reviewed_offering_profile" if profile else "existing_validated_revenue_evidence" if rows else "needs_source_backfill"
    return {"ticker": company["ticker"], "company_name": company["company_name"], "schema_version": 1,
            "status": "available" if items else "needs_source_backfill", "evaluated_as_of": as_of.isoformat(),
            "method": "deterministic_revenue_highlights_v1", "release": release or {}, "coverage_level": quality,
            "periods": periods, "highlights": items, "rejected_observations": dict(rejected),
            "latest_period_end": max((r["period_end"] for r in rows), default=None),
            "latest_filed_date": max((r["source_filed_date"] for r in rows), default=None),
            "days_since_latest_filing": (as_of - max(date.fromisoformat(r["source_filed_date"]) for r in rows)).days if rows else None,
            "verified_product_count": len(merge_products(company.get("products",[]), product_rows(profile), profile)) if profile else company["verified_product_count"],
            "selected_offering_chain_reviewed": bool(profile),
            "full_offering_chain_reviewed": bool(profile and profile.get("exhaustive_catalog_verified")),
            "next_steps": ([] if profile else ["Review named offerings, commercial models and component-level relationships."]) +
                          (["Find official matched-period revenue evidence."] if not items else []) +
                          ["Add source-backed earnings, cash flow, guidance and material-risk highlights.",
                           "Discover and validate newer filings; current evidence is a cached snapshot."],
            "limitations": ["Revenue highlights only, not a complete earnings or risk summary.",
                            "Latest means latest evidence in this snapshot, not the latest filing available online.",
                            "Do not add overlapping reporting scopes or assign broader revenue to individual products.",
                            "Missing comparisons are not zero growth. No causal drivers, guidance or forecasts are inferred."]}
