"""Incremental, source-replayed named-product revenue in an isolated shadow release.

No paid APIs, production database writes, equal-weight allocations or child SKU
inheritance. Defaults to cached sources; network budgets must be explicit.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlparse

import requests

from continuous_intelligence_common import BASE_DIR, CONTINUOUS_OUTPUT_DIR, SERVING_DB_PATH, read_csv, read_json
from build_specific_product_revenue_evidence import RevenueSourceCache, DEFAULT_REVENUE
from enrich_official_product_descriptions import MANIFEST_FIELDS

sys.path.insert(0, str(BASE_DIR / "product_revenue_pipeline/src"))
from product_revenue.specific_product_revenue_evidence import (
    build_specific_revenue_evidence, compact, digest, expand_comparative_facts, write_csv, write_json,
)
from product_revenue.revenue_discovery import discover_scopes, discover_ir_links, build_identity_links, version_rows, official_ir_total
from product_revenue.realized_metric_evidence import process_metric_inputs
from product_revenue.official_numeric_evidence_v2 import parse_inline_xbrl_annual_filing, parse_inline_xbrl_quarterly_filing
from resolve_revenue_company_identity import resolve_identities

CONFIG = BASE_DIR / "product_revenue_pipeline/configs"
STRICT = CONTINUOUS_OUTPUT_DIR / "verified_specific_product_registry_llm_guarded.csv"
TABLES = ["canonical_company_universe", "official_dimensional_revenue_facts", "official_quarterly_dimensional_revenue_facts",
          "official_annual_company_total_anchors", "official_quarterly_company_total_anchors"]


def export(path, rows, default_fields=()):
    fields = list(dict.fromkeys([*default_fields, *(k for row in rows for k in row)]))
    write_csv(path, rows, fields or ["status"])


def now():
    return datetime.now(timezone.utc).isoformat()


def secure_output(path):
    path = path.resolve()
    if DEFAULT_REVENUE.resolve() not in path.parents or path.name == "specific_product_revenue_evidence":
        raise ValueError("Output must be a new child shadow folder, never the legacy ledger or production root")
    return path


def submissions_queue(companies, tickers, output, budget, allow_proxy, seed_release=None):
    queue, status = [], []
    budget_used, paused = 0, False
    cache_root = output / "raw/sec_submissions"
    cache_root.mkdir(parents=True, exist_ok=True)
    for ticker in sorted(tickers):
        company = companies[ticker]
        cik = str(company.get("sec_cik", "")).zfill(10)
        if not cik.isdigit() or int(cik) == 0:
            continue
        path = cache_root / ("CIK" + cik + ".json")
        legacy = CONTINUOUS_OUTPUT_DIR / "raw/sec_submissions" / path.name
        options = [path]
        if seed_release:
            options.append(seed_release / "raw/sec_submissions" / path.name)
        options.extend([legacy, BASE_DIR / "data/raw/sec/submissions" / path.name])
        source = next((candidate for candidate in options if candidate.exists()), path)
        entry = {"ticker": ticker, "metadata_status": "cached_metadata_not_live_verified", "checked_at": now(), "error": ""}
        fresh = source.exists() and time.time() - source.stat().st_mtime < 86400
        if fresh:
            entry["metadata_status"] = "recent_v2_cache_under_24h"
        if not fresh and budget_used < budget and not paused:
            url = "https://data.sec.gov/submissions/CIK" + cik + ".json"
            budget_used += 1
            try:
                RevenueSourceCache.validate_public_url(url, url, allow_proxy)
                with requests.get(url, headers={"User-Agent": os.environ.get("SEC_USER_AGENT", "TechnologyCapstoneResearch/1.0 public academic research")},
                                  timeout=(5, 20), allow_redirects=False, stream=True) as response:
                    if response.status_code in {403, 429}:
                        paused = True
                    response.raise_for_status()
                    if response.status_code != 200:
                        raise ValueError("Unexpected SEC redirect/status")
                    chunks, size = [], 0
                    for chunk in response.iter_content(65536):
                        size += len(chunk)
                        if size > 12_000_000:
                            raise ValueError("SEC metadata exceeds bounded payload size")
                        chunks.append(chunk)
                data = json.loads(b"".join(chunks))
                if int(data.get("cik", 0)) != int(cik):
                    raise ValueError("SEC metadata issuer mismatch")
                version = cache_root / f"CIK{cik}_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}.json"
                write_json(version, data)
                write_json(path, data)
                source = path
                entry.update(metadata_status="live_sec_refreshed", snapshot_path=str(version), sha256=digest(version))
                time.sleep(0.2)
            except (requests.RequestException, ValueError, OSError) as exc:
                entry.update(metadata_status="live_refresh_failed_cached_fallback", error=str(exc)[:300])
        entry["metadata_path"] = str(source) if source.exists() else ""
        if not source.exists():
            entry["metadata_status"] = "metadata_unavailable"
            status.append(entry)
            continue
        data = read_json(source)
        if str(data.get("cik", "")).lstrip("0") != cik.lstrip("0"):
            entry.update(metadata_status="issuer_mismatch_rejected")
            status.append(entry)
            continue
        recent = data.get("filings", {}).get("recent", {})
        selected = Counter()
        for i, form in enumerate(recent.get("form", [])):
            if form not in {"10-K", "10-Q", "20-F", "40-F"} or selected[form] >= 2:
                continue
            accession = recent["accessionNumber"][i].replace("-", "")
            document = recent["primaryDocument"][i]
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", document):
                continue
            selected[form] += 1
            queue.append({"ticker": ticker, "form_type": form, "filed_date": recent["filingDate"][i],
                          "accession": accession, "source_url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{document}",
                          "metadata_status": entry["metadata_status"]})
        status.append(entry)
    return queue, status


def acquire(output, rules, queue, budget, allow_proxy, cached_facts):
    cache = RevenueSourceCache(output, CONTINUOUS_OUTPUT_DIR, allow_proxy)
    # Reuse SEC bytes by issuer/accession even if an earlier manifest had a folder URL.
    filings = {(r["ticker"], r.get("accession", "").replace("-", "")): Path(r["source_local_path"])
               for r in cached_facts if r.get("accession") and Path(r["source_local_path"]).is_file()}
    for task in queue:
        path = filings.get((task["ticker"], task["accession"]))
        if path:
            cache.entries[task["source_url"]] = {"source_url": task["source_url"], "owner_url": task["source_url"],
                "final_url": task["source_url"], "ticker": task["ticker"], "status": "ok", "content_type": "text/html",
                "local_path": str(path), "sha256": digest(path), "size_bytes": path.stat().st_size,
                "fetched_at": "", "cache_origin": "existing_sec_cache_same_issuer_accession", "error": ""}
    for entry in cache.entries.values():
        if "HTTPError: 403" in entry.get("error", "") or "HTTPError: 429" in entry.get("error", ""):
            try:
                if (datetime.now(timezone.utc) - datetime.fromisoformat(entry["fetched_at"])).total_seconds() < 86400:
                    cache.host_blocks[urlparse(entry["source_url"]).hostname] = 403
            except (ValueError, KeyError):
                pass
    tasks = [{**r, "owner_url": r["source_url"]} for r in rules["ir_seeds"]]
    tasks += [{**r, "owner_url": r["source_url"]} for r in queue]
    discovered, attempts, seen, task_status = [], 0, set(), []
    for task in tasks:
        url = task["source_url"]
        if url in seen:
            continue
        seen.add(url)
        entry = cache.get(url, task["owner_url"], task["ticker"])
        if not entry and attempts < budget and urlparse(url).hostname not in cache.host_blocks:
            entry = cache.fetch(task)
            attempts += 1
            cache.save()
            print(json.dumps({"source": url, "status": entry.get("status"), "error": entry.get("error", "")}), flush=True)
        task_status.append({**task, "status": entry.get("status", "not_fetched_budget_or_cache_only") if entry else "not_fetched_budget_or_cache_only"})
        if entry and entry.get("status") == "ok" and "pdf" not in entry.get("content_type", ""):
            rows = discover_ir_links(Path(entry["local_path"]).read_text(errors="replace"), url, task["ticker"])
            discovered.extend(rows)
    cache.save()
    export(output / "official_source_discovery_queue.csv", discovered)
    export(output / "source_acquisition_status.csv", task_status)
    return cache, {"url_attempts": attempts, "http_requests": cache.requests, "paid_api_calls": 0,
                   "discovered_ir_links": len(discovered), "note": "IR links are discovery candidates, not automatically verified revenue."}


def cached_filing_tasks(companies, tickers, queue, cache):
    tasks = {}
    for ticker in sorted(tickers):
        root = BASE_DIR / "data/raw/sec/filings" / ticker
        for form in ["10-K", "10-Q", "20-F", "40-F"]:
            paths = sorted([*root.glob(form + "_*.htm"), *root.glob(form + "_*.html")], reverse=True)[:2]
            for path in paths:
                m = re.match(r"(.+)_(\d{4}-\d{2}-\d{2})_(\d+)$", path.stem)
                if m:
                    tasks[str(path)] = {"ticker": ticker, "form_type": m[1], "filed_date": m[2], "accession": m[3], "path": path}
    for row in read_csv(CONTINUOUS_OUTPUT_DIR / "processed_source_refresh_status.csv"):
        path = Path(row.get("local_html_path") or "/nonexistent")
        if row["ticker"] in tickers and path.is_file():
            tasks[str(path)] = {**row, "path": path}
    for row in queue:
        entry = cache.entries.get(row["source_url"], {})
        if entry.get("status") == "ok" and Path(entry["local_path"]).is_file() and digest(Path(entry["local_path"])) == entry["sha256"]:
            tasks[entry["local_path"]] = {**row, "path": Path(entry["local_path"])}
    return list(tasks.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REVENUE / "specific_product_revenue_v2")
    parser.add_argument("--max-fetch", type=int, default=0)
    parser.add_argument("--max-sec-submissions", type=int, default=0)
    parser.add_argument("--allow-synthetic-proxy-dns", action="store_true")
    parser.add_argument("--extra-scopes", type=Path, action="append", default=[])
    parser.add_argument("--seed-release", type=Path)
    args = parser.parse_args()
    output = secure_output(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    from build_continuous_intelligence_v2 import build_protected_manifest
    baseline_path = output / "protected_baseline.json"
    if not baseline_path.exists():
        protected = [*DEFAULT_REVENUE.glob("*.csv"), STRICT,
                     *(DEFAULT_REVENUE / "specific_product_revenue_evidence").glob("*.csv"),
                     *CONTINUOUS_OUTPUT_DIR.glob("*comparable*.csv")]
        if args.seed_release and args.seed_release.resolve() != output:
            protected.extend(args.seed_release.glob("*.csv"))
        write_json(baseline_path, {"production": build_protected_manifest(db_path=SERVING_DB_PATH),
                                  "files": {str(p): digest(p) for p in protected if p.is_file()}, "captured_at": now()})
    baseline = read_json(baseline_path)
    if any(not Path(p).exists() or digest(Path(p)) != h for p, h in baseline["files"].items()):
        raise ValueError("Protected input changed since baseline; use a new version folder and inspect the change")
    inputs = output / "inputs"
    inputs.mkdir(exist_ok=True)
    tables = {name: read_csv(DEFAULT_REVENUE / (name + ".csv")) for name in TABLES}
    companies_list, identity_evidence = resolve_identities(tables["canonical_company_universe"], BASE_DIR / "data/raw/sec")
    tables["canonical_company_universe"] = companies_list
    export(inputs / "company_identity_resolution.csv", identity_evidence)
    companies = {r["ticker"]: r for r in companies_list}
    strict = read_csv(STRICT)
    legacy = [r for p in (BASE_DIR / "technology/sectors").glob("*/outputs/completed_subsectors_product_entity_layer.csv") for r in read_csv(p)]
    initial = read_json(CONFIG / "specific_revenue_scopes.json")["scopes"]
    rules = read_json(CONFIG / "specific_revenue_discovery_rules.json")
    for config_path in args.extra_scopes:
        extra = read_json(config_path)
        for key in ["scopes", "ir_seeds", "narrative_sources"]:
            rules[key].extend(extra.get(key, []))
    facts = tables["official_dimensional_revenue_facts"] + tables["official_quarterly_dimensional_revenue_facts"]
    scopes, candidates = discover_scopes(facts, strict, legacy, initial, rules["scopes"])
    tickers = {s["ticker"] for s in scopes if s["ticker"] in companies}
    queue, refresh = submissions_queue(companies, tickers, output, max(0, args.max_sec_submissions), args.allow_synthetic_proxy_dns, args.seed_release)
    export(output / "sec_metadata_refresh_status.csv", refresh)
    export(output / "incremental_sec_filing_queue.csv", queue)
    manifest_path = output / "source_manifest.csv"
    if not manifest_path.exists():
        seed = args.seed_release or DEFAULT_REVENUE / "specific_product_revenue_evidence"
        write_csv(manifest_path, read_csv(seed / "source_manifest.csv"), MANIFEST_FIELDS)
    cache, acquisition = acquire(output, rules, queue, max(0, args.max_fetch), args.allow_synthetic_proxy_dns, facts)
    write_json(output / "acquisition_summary.json", acquisition)
    write_json(output / "run_history" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_acquisition.json"), acquisition)
    tasks = cached_filing_tasks(companies, tickers, queue, cache)
    parse_status = []
    for task in tasks:
        path, ticker = task["path"], task["ticker"]
        form = task.get("form_type", "")
        parser_fn = parse_inline_xbrl_quarterly_filing if form == "10-Q" else parse_inline_xbrl_annual_filing
        key = "quarterly" if form == "10-Q" else "annual"
        print(json.dumps({"parse": ticker, "form": form, "path": path.name}), flush=True)
        try:
            totals, extracted, issues = parser_fn(path, companies[ticker], task)
            expected_cik = str(companies[ticker]["sec_cik"]).lstrip("0")
            if any(str(r.get("sec_cik", "")).lstrip("0") != expected_cik for r in [*totals, *extracted]):
                raise ValueError("Parsed issuer differs from canonical reviewed company")
            facts.extend(extracted)
            tables[f"official_{key}_company_total_anchors"].extend(totals)
            parse_status.append({"ticker": ticker, "source_path": str(path), "source_sha256": digest(path),
                                 "status": "parsed", "fact_count": len(extracted), "issue_count": len(issues)})
        except (OSError, ValueError, KeyError, TypeError) as error:
            parse_status.append({"ticker": ticker, "source_path": str(path), "status": "rejected", "error": str(error)})
    scopes, candidates = discover_scopes(facts, strict, legacy, initial, rules["scopes"])
    export(output / "scope_discovery_candidates.csv", candidates)
    export(output / "filing_parse_status.csv", parse_status)
    lookup = {(s["ticker"], compact(a)): s for s in scopes for a in [s["product_name"], *s.get("aliases", [])]}
    facts, _ = expand_comparative_facts(facts, lookup, include_quarters=True)
    unique = {(r["ticker"], r["source_local_path"], r["context_id"], r["xbrl_concept"]): r for r in facts}
    facts = list(unique.values())
    export(output / "source_fact_versions.csv", version_rows(facts))
    tables["official_dimensional_revenue_facts"] = [r for r in facts if r["period_type"] == "FY"]
    tables["official_quarterly_dimensional_revenue_facts"] = [r for r in facts if r["period_type"] == "Q"]
    ir_totals, ir_issues = [], []
    for source in rules["narrative_sources"]:
        try:
            anchor = official_ir_total(source, cache.entries.get(source["source_url"], {}))
            if anchor:
                ir_totals.append(anchor)
                tables["official_quarterly_company_total_anchors" if anchor["period_type"] == "Q" else "official_annual_company_total_anchors"].append(anchor)
        except (ValueError, KeyError, OSError) as error:
            ir_issues.append({"ticker": source["ticker"], "source_url": source["source_url"], "issue": str(error)})
    export(output / "official_ir_company_totals.csv", ir_totals)
    export(output / "official_ir_table_issues.csv", ir_issues)
    for name, rows in tables.items():
        export(inputs / (name + ".csv"), rows)
    sources = read_json(CONFIG / "specific_revenue_official_sources.json")["sources"] + rules["narrative_sources"]
    write_json(inputs / "scopes.json", {"scopes": scopes})
    write_json(inputs / "sources.json", {"sources": sources})
    result = build_specific_revenue_evidence(revenue_dir=inputs, output_dir=output,
                 scope_config=inputs / "scopes.json", source_config=inputs / "sources.json")
    observations = read_csv(output / "specific_product_revenue_observations.csv")
    metric_rows = read_csv(BASE_DIR / "product_revenue_pipeline/data/input/specific_product_unit_asp_evidence.csv")
    verified_metrics, estimates, metric_issues = process_metric_inputs(metric_rows, cache.entries, scopes)
    export(output / "validated_realized_metric_inputs.csv", verified_metrics, ["scope_id", "metric", "value", "source_url"])
    export(output / "realized_metric_revenue_estimates.csv", estimates, ["scope_id", "method", "estimated_revenue_mid", "direct_or_estimated"])
    export(output / "realized_metric_review_queue.csv", metric_issues, ["scope_id", "status", "reason"])
    links = build_identity_links(observations, scopes, strict, companies_list)
    export(output / "product_revenue_identity_links.csv", links,
           ["verified_product_id", "scope_id", "observation_id", "ticker", "relationship", "inherit_numeric_to_children"])
    scope_map = {s["scope_id"]: s for s in scopes}
    for row in observations:
        row.update(company_scope_status=companies[row["ticker"]].get("effective_scope_status", ""),
                   scope_note=scope_map[row["scope_id"]].get("scope_note", ""),
                   additivity="not_additive_across_reporting_scopes", forecast_eligible="no")
    export(output / "product_revenue_observations_with_scope.csv", observations)
    write_json(output / "product_revenue_drilldown.json", {"production_promoted": False,
        "numeric_inheritance": "forbidden", "additivity": "Do not sum overlapping scopes or annual and quarterly periods",
        "companies": [{"ticker": ticker, "company_name": companies[ticker]["company_name"],
            "company_scope_status": companies[ticker].get("effective_scope_status", ""),
            "revenue_scopes": [{**s, "observations": [o for o in observations if o["scope_id"] == s["scope_id"]],
                "existing_product_links": [link for link in links if link["scope_id"] == s["scope_id"]]}
                for s in scopes if s["ticker"] == ticker]}
            for ticker in sorted({o["ticker"] for o in observations})]})
    coverage = []
    for company in companies_list:
        rows = [r for r in observations if r["ticker"] == company["ticker"]]
        coverage.append({"ticker": company["ticker"], "company_name": company["company_name"],
                         "effective_scope_status": company.get("effective_scope_status", ""),
                         "named_revenue_observations": len(rows), "named_revenue_scopes": len({r["scope_id"] for r in rows}),
                         "latest_observed_period_end": max((r["period_end"] for r in rows), default=""),
                         "status": "official_named_revenue_found" if rows else "unresolved_not_zero_revenue",
                         "search_scope": "all_cached_dimensional_labels_scanned; bounded_live_search_not_exhaustive"})
    export(output / "company_revenue_coverage.csv", coverage)
    old = read_csv(DEFAULT_REVENUE / "specific_product_revenue_evidence/specific_product_revenue_observations.csv")
    key = lambda r: (r["scope_id"], r["period_start"], r["period_end"], r["sales_scope"], r["geography"], r["customer_scope"], r["revenue_amount"], r["reported_lower_bound"])
    old_keys, new_keys = set(map(key, old)), set(map(key, observations))
    unchanged = all(Path(p).exists() and digest(Path(p)) == h for p, h in baseline["files"].items())
    prod_unchanged = baseline["production"] == build_protected_manifest(db_path=SERVING_DB_PATH)
    comparison = {"generated_at": now(), "company_universe_scanned": len(companies),
                  "cached_reporting_label_candidates": len(candidates), "strict_products": len(strict),
                  "observations_before": len(old), "observations_after": len(observations),
                  "new_observation_business_keys": len(new_keys - old_keys), "old_observations_missing_or_changed": len(old_keys - new_keys),
                  "companies_before": len({r["ticker"] for r in old}), "companies_after": len({r["ticker"] for r in observations}),
                  "current_subsector_validated_company_count": len({r["ticker"] for r in observations if r["company_scope_status"] == "current_subsector_validated"}),
                  "reference_company_count": len({r["ticker"] for r in observations if r["company_scope_status"] != "current_subsector_validated"}),
                  "scopes_before": len({r["scope_id"] for r in old}), "scopes_after": len({r["scope_id"] for r in observations}),
                  "strict_product_ids_linked_after": len({r["verified_product_id"] for r in links}),
                  "metric_input_rows": len(metric_rows), "source_validated_metrics": len(verified_metrics), "realized_metric_estimates": len(estimates),
                  "period_types_after": dict(Counter(r["period_type"] for r in observations)),
                  "granularities_after": dict(Counter(r["granularity"] for r in observations)),
                  "metadata_refresh_status": dict(Counter(r["metadata_status"] for r in refresh)),
                  "protected_input_files": len(baseline["files"]), "protected_inputs_unchanged": unchanged,
                  "production_manifest_unchanged": prod_unchanged, "required_failures": result["required_failures"],
                  "paid_api_calls": 0, "production_promoted": False,
                  "limitations": ["Named family/bundle revenue is not individual SKU revenue", "IR discovery candidates require source-period extraction",
                                  "No valid real-world units/net-ASP pair yet", "No forecasts published", "Conflicting filing versions remain quarantined"]}
    write_json(output / "before_after_summary.json", comparison)
    print(json.dumps(comparison, indent=2), flush=True)
    if not unchanged or not prod_unchanged or result["required_failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
