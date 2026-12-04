"""Replay all cached company revenue contexts and publish a portable read-only supplement.

Numeric coverage, named-product coverage and company search coverage are separate.
No broad category/segment value is allocated to a product or promoted to named revenue.
"""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from build_specific_product_revenue_v2 import BASE_DIR, CONTINUOUS_OUTPUT_DIR, DEFAULT_REVENUE, export
from continuous_intelligence_common import read_csv, read_json
from product_revenue.specific_product_revenue_evidence import digest, replay_xbrl_fact, write_json
from product_revenue.reported_share_evidence import validate as validate_reported_shares

VERSION = "product_revenue_serving_v1"


def source_url(value):
    parsed = urlparse(value or "")
    return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else ""


def number(value):
    if value in {None, ""}:
        return None
    parsed = float(value)
    if not math.isfinite(parsed) or parsed < 0:
        raise ValueError("Invalid public revenue value")
    return parsed


def context_kind(row):
    label = " ".join(row.get(k, "") for k in ["axis_name", "member_name", "member_label"])
    if re.search(r"customer|related.?part", label, re.I):
        return "customer"
    if re.search(r"geograph|country|region", label, re.I):
        return "geography"
    if re.search(r"end.?market", label, re.I):
        return "end_market"
    return "segment" if row.get("dimension_type") == "segment" else "product_service_category"


def validated_contexts(output, companies):
    facts = read_csv(output / "inputs/official_dimensional_revenue_facts.csv") + read_csv(output / "inputs/official_quarterly_dimensional_revenue_facts.csv")
    groups, rows, errors = defaultdict(list), [], []
    for fact in facts:
        groups[fact["source_local_path"]].append(fact)
    for index, (filename, group) in enumerate(groups.items()):
        path = Path(filename)
        if index % 50 == 0:
            print(json.dumps({"replaying_document": index + 1, "total_documents": len(groups), "ticker": group[0]["ticker"]}), flush=True)
        try:
            sha = digest(path)
            soup = BeautifulSoup(path.read_text(errors="replace"), "html.parser")
            parsed = {}
            for fact in group:
                try:
                    if not fact["source_url"].startswith("https://www.sec.gov/Archives/"):
                        raise ValueError("Context not from a verified SEC document")
                    fact = {**fact, "sec_cik": companies[fact["ticker"]]["sec_cik"]}
                    evidence = replay_xbrl_fact(fact, soup, parsed)
                    rows.append({**fact, **evidence, "source_sha256": sha, "context_kind": context_kind(fact)})
                except (ValueError, KeyError, TypeError) as error:
                    errors.append({"ticker": fact["ticker"], "source_path": filename, "context_id": fact.get("context_id"), "reason": str(error)})
            del soup, parsed
        except (OSError, ValueError) as error:
            errors.append({"ticker": group[0]["ticker"], "source_path": filename, "reason": str(error)})
    by_key = defaultdict(list)
    for row in rows:
        by_key[tuple(row[k] for k in ["ticker", "axis_name", "member_name", "period_start", "period_end"])].append(row)
    accepted = []
    for key, group in by_key.items():
        if len({float(r["revenue_amount"]) for r in group}) != 1:
            errors.append({"ticker": key[0], "reason": "Conflicting same-scope filing values quarantined", "context_id": str(key[1:])})
            continue
        accepted.append(sorted(group, key=lambda r: (r.get("filing_date", ""), r["source_url"]), reverse=True)[0])
    export(output / "validated_reported_revenue_context.csv", accepted)
    export(output / "reported_context_rejections.csv", errors)
    checked = ["validated_reported_revenue_context.csv", "reported_context_rejections.csv",
               "inputs/official_dimensional_revenue_facts.csv", "inputs/official_quarterly_dimensional_revenue_facts.csv",
               "inputs/canonical_company_universe.csv"]
    write_json(output / "context_replay_manifest.json", {"file_sha256": {f: digest(output / f) for f in checked}})
    return accepted, errors


def public_observation(row, context=False):
    return {"observation_id": row.get("observation_id") or hashlib.sha256("|".join(str(row.get(k, "")) for k in ["ticker", "axis_name", "member_name", "period_start", "period_end"]).encode()).hexdigest()[:24],
        "period_start": row["period_start"], "period_end": row["period_end"], "period_type": row["period_type"],
        "fiscal_year": row.get("fiscal_year") or None, "revenue_amount": number(row["revenue_amount"]),
        "lower_bound": number(row.get("reported_lower_bound")), "currency": "USD",
        "value_qualifier": row.get("value_qualifier") or "reported_at_filing_precision",
        "geography": row.get("geography") or "as_defined_by_reporting_scope",
        "customer_scope": row.get("customer_scope") or "as_defined_by_reporting_scope",
        "sales_scope": row.get("sales_scope") or "reported_context_only",
        "is_global_product_total": row.get("is_global_product_total") == "yes" and not context,
        "method": row.get("method") or "direct_reported_context_xbrl",
        "source_url": source_url(row["source_url"]), "source_quote": row["source_quote"],
        "source_filed_date": row.get("source_filed_date") or row.get("filing_date"),
        "source_sha256": row["source_sha256"], "source_type": row.get("source_type") or "official_filing",
        "xbrl_axis": row.get("xbrl_axis") or row.get("axis_name"),
        "xbrl_member": row.get("xbrl_member") or row.get("member_name"),
        "xbrl_context": row.get("xbrl_context") or row.get("context_id"),
        "forecast_eligible": False, "inherit_numeric_to_children": False}


def public_derived_observation(row):
    base = public_observation({**row, "revenue_amount": "", "value_qualifier": "derived_rounding_sensitivity",
        "source_type": "official_earnings_release", "sales_scope": "as_defined_in_disclosed_parent_share"})
    return {**base, **{k: row[k] for k in ["estimated_revenue_low", "estimated_revenue_mid", "estimated_revenue_high"]},
        "calculation": {k: row[k] for k in ["parent_name", "reported_parent_revenue", "reported_share_percent",
            "parent_rounding_unit_usd", "share_rounding_unit_percentage_points", "range_assumption"]}}


def build(output, publish_dir=None, reuse_context=False):
    companies = {r["ticker"]: r for r in read_csv(output / "inputs/canonical_company_universe.csv")}
    if read_json(output / "run_summary.json").get("required_failures") != 0:
        raise ValueError("Named revenue contract must pass before export")
    audit = read_json(output / "independent_audit_summary.json")
    required = {"product_revenue_observations_with_scope.csv", "product_revenue_identity_links.csv", "inputs/scopes.json",
                "inputs/canonical_company_universe.csv", "inputs/company_identity_resolution.csv"}
    if audit.get("status") != "pass" or not required.issubset(audit.get("audited_file_sha256", {})):
        raise ValueError("Independent source replay audit must pass before export")
    for file, expected in audit["audited_file_sha256"].items():
        if digest(output / file) != expected:
            raise ValueError("Named revenue evidence changed after independent audit")
    if reuse_context:
        manifest = read_json(output / "context_replay_manifest.json").get("file_sha256", {})
        if not manifest or any(digest(output / f) != expected for f, expected in manifest.items()):
            raise ValueError("Context inputs or replayed results changed; rerun source replay")
    contexts, errors = (read_csv(output / "validated_reported_revenue_context.csv"), read_csv(output / "reported_context_rejections.csv")) if reuse_context else validated_contexts(output, companies)
    if reuse_context:
        for path, expected in {(r["source_local_path"], r["source_sha256"]) for r in contexts}:
            if digest(Path(path)) != expected:
                raise ValueError("Context source changed; rerun source replay")
    named = read_csv(output / "product_revenue_observations_with_scope.csv")
    derived = validate_reported_shares(output)
    if any(r["ticker"] not in companies for r in derived):
        raise ValueError("Derived evidence has an unknown company")
    definitions = {s["scope_id"]: s for s in read_json(output / "inputs/scopes.json")["scopes"]}
    products = read_csv(CONTINUOUS_OUTPUT_DIR / "description_enrichment/enriched_product_registry.csv")
    if not products:
        products = read_csv(CONTINUOUS_OUTPUT_DIR / "verified_specific_product_registry_llm_guarded.csv")
    links = read_csv(output / "product_revenue_identity_links.csv")
    named_by_ticker, context_by_ticker, product_by_ticker = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in named:
        if digest(Path(row["source_path"])) != row["source_sha256"]:
            raise ValueError("Named revenue source changed")
        named_by_ticker[row["ticker"]].append(row)
    for row in contexts:
        context_by_ticker[row["ticker"]].append(row)
    for product in products:
        product_by_ticker[product["ticker"]].append(product)
    payload, coverage = {}, []
    for ticker, company in sorted(companies.items()):
        scopes = []
        derived_groups = defaultdict(list)
        for row in derived:
            if row["ticker"] == ticker:
                derived_groups[row["scope_id"]].append(row)
        derived_scopes = [{"scope_id": sid, "name": rows[0]["product_name"], "granularity": rows[0]["granularity"],
            "scope_note": "Same-period official parent revenue multiplied by the explicitly disclosed product share. No propagation to other names, periods or models.",
            "observations": sorted([public_derived_observation(r) for r in rows], key=lambda r:r["period_end"], reverse=True)}
            for sid, rows in sorted(derived_groups.items())]
        scope_groups = defaultdict(list)
        for row in named_by_ticker[ticker]:
            scope_groups[row["scope_id"]].append(row)
        named_context_keys = {(r.get("xbrl_axis"), r.get("xbrl_member"), r["period_start"], r["period_end"]) for r in named_by_ticker[ticker]}
        for sid, rows in sorted(scope_groups.items()):
            spec = definitions[sid]
            scopes.append({"scope_id": sid, "name": spec["product_name"], "granularity": spec["granularity"],
                           "scope_note": spec.get("scope_note", ""), "observations": sorted([public_observation(r) for r in rows], key=lambda r:r["period_end"], reverse=True)})
        context_groups = defaultdict(list)
        for row in context_by_ticker[ticker]:
            if (row["axis_name"], row["member_name"], row["period_start"], row["period_end"]) not in named_context_keys:
                context_groups[row["axis_name"], row["member_name"], row["member_label"], row["context_kind"]].append(row)
        broader = [{"scope_id": "context:" + hashlib.sha256((ticker + "|" + key[0] + "|" + key[1]).encode()).hexdigest()[:20],
                    "name": key[2], "granularity": key[3], "scope_note": "Reported financial context; not evidence of an individual product's revenue.",
                    "observations": sorted([public_observation(r, True) for r in rs], key=lambda r:r["period_end"], reverse=True)}
                   for key, rs in sorted(context_groups.items())]
        public_products = [{"product_id": p["verified_product_id"], "name": p["product_name"],
            "description": p.get("display_description") or p.get("description", ""), "entity_type": p.get("entity_type", ""),
            "source_url": source_url(p.get("description_source_url") or p.get("source_url")),
            "same_scope_ids": sorted({l["scope_id"] for l in links if l["verified_product_id"] == p["verified_product_id"]}),
            "revenue_status": "same_scope_evidence" if any(l["verified_product_id"] == p["verified_product_id"] for l in links) else "numeric_evidence_not_found"}
            for p in product_by_ticker[ticker]]
        status = "named_revenue_available" if scopes else "broader_revenue_only" if broader else "no_verified_revenue_evidence"
        coverage_row = {"ticker": ticker, "company_name": company["company_name"], "subsector_code": company.get("canonical_subsector_code", ""),
            "company_scope_status": company.get("effective_scope_status", ""), "status": status,
            "named_scope_count": len(scopes), "named_observation_count": len(named_by_ticker[ticker]),
            "derived_scope_count": len(derived_scopes), "derived_observation_count": sum(len(s["observations"]) for s in derived_scopes),
            "reported_context_count": sum(len(s["observations"]) for s in broader), "verified_product_count": len(public_products)}
        coverage.append(coverage_row)
        payload[ticker] = {**coverage_row, "named_scopes": scopes, "derived_scopes": derived_scopes, "reported_context": broader, "products": public_products,
            "policies": {"numeric_inheritance": "forbidden", "scopes_are_additive": False, "missing_revenue_is_zero": False,
                         "product_forecasts_available": False, "broader_context_is_product_revenue": False,
                         "derived_is_direct_reported": False, "derived_ranges_are_confidence_intervals": False}}
    body = {"schema_version": 1, "companies": payload, "coverage": coverage}
    content = json.dumps(body, sort_keys=True, ensure_ascii=True, allow_nan=False).encode()
    release_id = "revenue-" + hashlib.sha256(content).hexdigest()[:20]
    summary = {"release_id": release_id, "company_count": len(companies), "status_counts": dict(Counter(r["status"] for r in coverage)),
        "named_revenue_observations": len(named), "named_revenue_companies": sum(bool(v) for v in named_by_ticker.values()),
        "derived_revenue_observations": len(derived), "derived_revenue_companies": len({r["ticker"] for r in derived}),
        "validated_context_observations": len(contexts), "context_rejections": len(errors),
        "verified_products": len(products), "paid_api_calls": 0, "database_modified": False,
        "source_replay_complete": True, "serving_schema": 1, "interpretation": "Company coverage is not SKU revenue coverage"}
    export(output / "frontend_company_coverage.csv", coverage)
    next_actions = []
    for row in coverage:
        ticker = row["ticker"]
        cik = str(companies[ticker].get("sec_cik", "")).zfill(10)
        next_actions.append({**row,
            "next_action": "refresh_named_scope_filings_and_ir" if row["named_scope_count"] else
                "retrieve_official_named_product_numeric_evidence" if row["reported_context_count"] else "discover_official_numeric_source",
            "sec_submissions_url": f"https://data.sec.gov/submissions/CIK{cik}.json" if cik.isdigit() and int(cik) else "",
            "verified_product_source_urls": json.dumps(sorted({p["source_url"] for p in payload[ticker]["products"] if p["source_url"]})),
            "automation_policy": "source_replay_and_scope_validation_required;no_parent_allocation;no_text_only_estimate",
            "priority": 1 if row["verified_product_count"] and not row["named_scope_count"] else 2 if row["reported_context_count"] else 3})
    export(output / "product_revenue_next_actions.csv", sorted(next_actions, key=lambda r:(r["priority"], r["ticker"])))
    write_json(output / "frontend_serving_summary.json", summary)
    write_json(output / "frontend_revenue_bundle.json", body)
    if publish_dir:
        path = publish_dir / (release_id + ".json")
        write_json(path, body)
        write_json(publish_dir / "current.json", {"schema_version": 1, "release_id": release_id, "file": path.name,
            "sha256": digest(path), "built_at": datetime.now(timezone.utc).isoformat(), "summary": summary})
    print(json.dumps(summary, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v3")
    parser.add_argument("--publish-dir", type=Path)
    parser.add_argument("--reuse-validated-context", action="store_true")
    args = parser.parse_args()
    build(args.output_dir, args.publish_dir, args.reuse_validated_context)
