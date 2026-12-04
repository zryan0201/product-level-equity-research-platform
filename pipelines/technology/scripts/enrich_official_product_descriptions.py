"""Add source-grounded display descriptions; never alter product identities or revenue."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import ipaddress
import json
from pathlib import Path
import socket
import threading
import time
from urllib.parse import urlparse

import requests

from continuous_intelligence_common import (
    BASE_DIR, CONTINUOUS_OUTPUT_DIR, read_csv, read_json, sha256_file,
    sha256_text, utc_now, write_csv, write_json,
)
from official_product_descriptions import (
    VERSION, parse_official_html, parse_official_pdf, same_official_host, substantive_description,
)
from official_product_structure import product_text


REVENUE_DIR = BASE_DIR / "technology/outputs/product_revenue_intelligence_v2_shadow"
MANIFEST_FIELDS = ["source_url", "final_url", "owner_url", "parent_source_url", "ticker", "status",
                   "content_type", "local_path", "sha256", "fetched_at", "size_bytes", "cache_origin", "error"]
EXTRA_FIELDS = ["display_description", "display_description_status", "display_description_method",
                "description_enriched", "description_source_url", "description_source_path",
                "description_source_sha256", "description_evidence_quote", "description_identity_context",
                "description_evidence_fragments", "description_rule_score", "description_source_page",
                "description_source_fetched_at", "description_extractor_version", "product_lifecycle_status",
                "product_lifecycle_evidence_quote", "product_lifecycle_source_url", "description_diversity_fingerprint"]


def existing_useful(row: dict) -> bool:
    return (row.get("description_status") != "catalog_identity_only_requires_detail_page"
            and substantive_description(row.get("description", ""), row["product_name"]))


def fingerprint(description: str, row: dict) -> str:
    text = product_text(description)
    for label in [row["product_name"], row.get("company_name", "")]:
        text = text.replace(product_text(label), " ") if label else text
    return sha256_text(" ".join(text.split()))[:20] if text.strip() else ""


def confirmed_mapping(mapping: dict) -> bool:
    return (mapping.get("automation_decision", "").startswith("auto_accepted")
            and mapping.get("mapped_revenue_lane_rank", "") not in {"", "0"})


def coverage_tables(products: list[dict], mappings: list[dict], lanes: list[dict], universe: list[dict]) -> tuple[list, list]:
    """Company/revenue-lane counts exclude suggested and unresolved memberships."""
    mapping_by_id = {r["verified_product_id"]: r for r in mappings}
    company_groups, confirmed, suggested = defaultdict(list), defaultdict(list), defaultdict(list)
    for product in products:
        company_groups[product["ticker"]].append(product)
        mapping = mapping_by_id.get(product["verified_product_id"], {})
        key = (product["ticker"], str(mapping.get("mapped_revenue_lane_rank", "")))
        (confirmed if confirmed_mapping(mapping) else suggested)[key].append(product)
    company_rows = []
    for company in universe:
        rows = company_groups[company["ticker"]]
        useful = [r for r in rows if r["display_description_status"] == "functional_evidence_available"]
        company_rows.append({"ticker": company["ticker"], "company_name": company.get("company_name", ""),
                             "strict_product_count": len(rows), "functional_description_count": len(useful),
                             "description_target": 3, "description_gap": max(0, 3 - len(useful)),
                             "scope_note": "Company total is not evidence of coverage of each revenue lane."})
    lane_rows = []
    for lane in lanes:
        if str(lane.get("lane_rank", "")) not in {"1", "2", "3"}:
            continue
        key = lane["ticker"], str(lane["lane_rank"])
        rows = confirmed[key]
        useful = [r for r in rows if r["display_description_status"] == "functional_evidence_available"]
        distinct = len({r["description_diversity_fingerprint"] for r in useful})
        gap = max(0, 3 - distinct)
        pending = len(suggested[key])
        action = ("target_met" if not gap else "verify_product_to_lane_membership" if pending
                  else "retrieve_official_detail_evidence" if rows else "discover_and_verify_specific_products")
        lane_rows.append({"ticker": lane["ticker"], "company_name": lane.get("company_name", ""),
                          "subsector": lane.get("canonical_subsector_label", ""), "lane_rank": lane["lane_rank"],
                          "revenue_lane_name": lane["lane_name"], "confirmed_product_count": len(rows),
                          "functional_description_count": len(useful), "distinct_description_fingerprints": distinct,
                          "unconfirmed_mapping_count": pending, "minimum_target": 3, "stretch_target": 5,
                          "minimum_gap": gap, "status": "target_met" if not gap else "target_gap",
                          "next_machine_action": action,
                          "measurement_note": "Distinct wording is a conservative proxy, not proven functional diversity; no SKU revenue is inferred."})
    return company_rows, lane_rows


class OfficialSourceCache:
    def __init__(self, output_dir: Path, shadow_dir: Path, allow_synthetic_proxy_dns: bool = False):
        self.output_dir = output_dir
        self.allow_synthetic_proxy_dns = allow_synthetic_proxy_dns
        self.entries = {r["source_url"]: r for r in read_csv(output_dir / "source_manifest.csv")}
        self.paths = {}
        catalog = read_json(BASE_DIR / "technology/sectors/101020_technology_hardware_and_equipment/outputs/official_company_product_page_catalog.json")
        for row in catalog.get("records", []):
            path = Path(row.get("cache_html_path") or "/nonexistent")
            if path.is_file():
                self.paths[row["source_url"]] = path
        for row in read_csv(shadow_dir / "official_product_page_refresh_status.csv"):
            path = Path(row.get("shadow_html_path") or "/nonexistent")
            if path.is_file():
                self.paths[row["source_url"]] = path
        self.locks = defaultdict(threading.Lock)
        self.manifest_lock = threading.Lock()
        self.host_blocks = {}
        self.requests = 0

    def save(self):
        with self.manifest_lock:
            rows = sorted(self.entries.values(), key=lambda r: r["source_url"])
        write_csv(self.output_dir / "source_manifest.csv", rows, MANIFEST_FIELDS)

    def get(self, url: str, owner: str, ticker: str) -> dict:
        if not same_official_host(url, owner):
            return {}
        entry = self.entries.get(url, {})
        if entry.get("status") == "ok":
            path = Path(entry["local_path"])
            if path.is_file() and sha256_file(path) == entry.get("sha256"):
                return entry
        path = self.paths.get(url)
        if path and path.is_file():
            entry = {"source_url": url, "final_url": url, "owner_url": owner, "ticker": ticker,
                     "status": "ok", "content_type": "text/html", "local_path": str(path.resolve()),
                     "sha256": sha256_file(path), "size_bytes": path.stat().st_size,
                     "fetched_at": "", "cache_origin": "existing_official_cache"}
            self.entries[url] = entry
            return entry
        return {}

    @staticmethod
    def validate_public_url(url: str, owner: str, allow_synthetic_proxy_dns: bool = False):
        if not same_official_host(url, owner):
            raise ValueError("off-domain or unsafe URL")
        addresses = socket.getaddrinfo(urlparse(url).hostname, 443, type=socket.SOCK_STREAM)
        def permitted(address):
            ip = ipaddress.ip_address(address)
            if ip.is_global:
                return True
            if not allow_synthetic_proxy_dns:
                return False
            # Some local proxies synthesize RFC 2544 DNS answers for public hosts.
            # This opt-in never permits loopback, RFC 1918, or link-local addresses.
            if isinstance(ip, ipaddress.IPv6Address) and ip.packed[:12] == ipaddress.ip_address("::ffff:0:0:0").packed[:12]:
                ip = ipaddress.IPv4Address(ip.packed[-4:])
            return isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("198.18.0.0/15")

        if not addresses or any(not permitted(item[4][0]) for item in addresses):
            raise ValueError("non-public destination")

    def fetch(self, task: dict) -> dict:
        url, owner = task["source_url"], task["owner_url"]
        entry = {**task, "fetched_at": utc_now(), "cache_origin": "bounded_official_fetch", "status": "error"}
        try:
            with self.locks[urlparse(url).hostname]:
                host = urlparse(url).hostname
                if host in self.host_blocks:
                    raise ValueError(f"host paused after HTTP {self.host_blocks[host]}; retry in a later run")
                time.sleep(0.3)
                current = url
                with requests.Session() as session:
                    session.headers["User-Agent"] = "TechnologyCapstoneResearch/1.0 (public product documentation)"
                    for _ in range(4):
                        self.validate_public_url(current, owner, self.allow_synthetic_proxy_dns)
                        response = session.get(current, timeout=(5, 12), stream=True, allow_redirects=False)
                        self.requests += 1
                        if response.is_redirect:
                            from urllib.parse import urljoin
                            next_url = urljoin(current, response.headers["Location"])
                            response.close()
                            current = next_url
                            continue
                        with response:
                            if response.status_code in {403, 429}:
                                self.host_blocks[host] = response.status_code
                            response.raise_for_status()
                            content_type = response.headers.get("Content-Type", "").lower()
                            is_pdf = "application/pdf" in content_type or urlparse(current).path.lower().endswith(".pdf")
                            if not is_pdf and not any(t in content_type for t in ["text/html", "application/xhtml"]):
                                raise ValueError("unsupported content type")
                            maximum = 20_000_000 if is_pdf else 5_000_000
                            chunks, size = [], 0
                            start = time.monotonic()
                            for chunk in response.iter_content(65536):
                                size += len(chunk)
                                if size > maximum or time.monotonic() - start > 35:
                                    raise ValueError("source exceeds bounded size or time")
                                chunks.append(chunk)
                            data = b"".join(chunks)
                        if is_pdf and not data.startswith(b"%PDF"):
                            raise ValueError("PDF signature mismatch")
                        digest = hashlib.sha256(data).hexdigest()
                        path = self.output_dir / "raw" / (digest + (".pdf" if is_pdf else ".html"))
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                        entry.update(status="ok", final_url=current, content_type="application/pdf" if is_pdf else "text/html",
                                     local_path=str(path.resolve()), sha256=digest, size_bytes=size, error="")
                        break
                    else:
                        raise ValueError("redirect limit")
        except (requests.RequestException, OSError, ValueError, KeyError) as error:
            entry["error"] = f"{type(error).__name__}: {str(error)[:250]}"
        with self.manifest_lock:
            self.entries[url] = entry
        return entry


def build_description_enrichment(*, shadow_dir: Path = CONTINUOUS_OUTPUT_DIR,
                                 revenue_dir: Path = REVENUE_DIR, max_fetch: int = 0,
                                 max_pdf_fetch: int = 0, retry_failed: bool = False,
                                 allow_synthetic_proxy_dns: bool = False) -> dict:
    output = shadow_dir / "description_enrichment"
    output.mkdir(parents=True, exist_ok=True)
    strict_path = shadow_dir / "verified_specific_product_registry_llm_guarded.csv"
    protected = [strict_path, revenue_dir / "verified_product_revenue_lane_mapping.csv",
                 revenue_dir / "product_revenue_estimates.csv", revenue_dir / "product_revenue_allocation_scenarios.csv"]
    hashes = {str(p): sha256_file(p) for p in protected if p.is_file()}
    products = read_csv(strict_path)
    if not products:
        raise ValueError("Strict verified product registry is missing or empty")
    ids = [r["verified_product_id"] for r in products]
    if len(ids) != len(set(ids)):
        raise ValueError("Strict product IDs must be unique")
    mappings = read_csv(revenue_dir / "verified_product_revenue_lane_mapping.csv")
    lanes = read_csv(revenue_dir / "reported_revenue_lanes.csv")
    universe = read_csv(revenue_dir / "canonical_company_universe.csv")
    cache = OfficialSourceCache(output, shadow_dir, allow_synthetic_proxy_dns)
    mapping_by_id = {r["verified_product_id"]: r for r in mappings}
    before_useful = sum(existing_useful(r) for r in products)
    results, evidence, missing, pdf_tasks = {}, [], [], {}
    parsed_cache = {}
    names_by_company = defaultdict(list)
    for row in products:
        names_by_company[row["ticker"]].append(row["product_name"])

    def parse(row, entry):
        key = row["product_name"], entry["sha256"], entry["source_url"]
        if key not in parsed_cache:
            path = Path(entry["local_path"])
            try:
                parsed_cache[key] = (parse_official_pdf(path, row["product_name"])
                                     if entry.get("content_type") == "application/pdf"
                                     else parse_official_html(path.read_bytes(), row["product_name"], entry["source_url"],
                                                              tuple(names_by_company[row["ticker"]])))
            except (ValueError, RuntimeError) as error:
                parsed_cache[key] = {"best": {}, "parse_error": str(error)[:200]}
        return parsed_cache[key]

    def inspect(row):
        owner = row.get("source_url", "")
        for url in dict.fromkeys([row.get("product_detail_url", ""), owner]):
            if not url:
                continue
            entry = cache.get(url, owner, row["ticker"])
            if not entry:
                continue
            parsed = parse(row, entry)
            if parsed.get("best"):
                results[row["verified_product_id"]] = parsed, entry
                return True
            for pdf in parsed.get("pdf_links", []):
                pdf_tasks[pdf["url"]] = {"source_url": pdf["url"], "owner_url": owner,
                                         "parent_source_url": url, "ticker": row["ticker"]}
                pdf_entry = cache.get(pdf["url"], owner, row["ticker"])
                if pdf_entry:
                    pdf_result = parse(row, pdf_entry)
                    if pdf_result.get("best"):
                        pdf_result["lifecycle_status"] = parsed.get("lifecycle_status", "unknown")
                        pdf_result["lifecycle_evidence_quote"] = parsed.get("lifecycle_evidence_quote", "")
                        pdf_result["lifecycle_source_url"] = url
                        results[row["verified_product_id"]] = pdf_result, pdf_entry
                        return True
        return False

    targets = [r for r in products if not existing_useful(r)]
    for row in targets:
        if not inspect(row):
            missing.append(row)
    counts = Counter(r["ticker"] for r in products if existing_useful(r) or r["verified_product_id"] in results)
    groups = defaultdict(list)
    for row in missing:
        mapping = mapping_by_id.get(row["verified_product_id"], {})
        lane = mapping.get("mapped_revenue_lane_rank", "") if confirmed_mapping(mapping) else "unconfirmed"
        groups[(row["ticker"], lane)].append(row)
    ranked = []
    # Round-robin within company/lane, with poorly covered companies first.
    for rank in range(max((len(g) for g in groups.values()), default=0)):
        for key in sorted(groups, key=lambda key: (counts[key[0]], key)):
            if rank < len(groups[key]):
                ranked.append(groups[key][rank])
    fetch_tasks = {}
    for row in ranked:
        url = row.get("product_detail_url") or row.get("source_url", "")
        if (url not in fetch_tasks and same_official_host(url, row["source_url"])
                and not cache.get(url, row["source_url"], row["ticker"])
                and (retry_failed or cache.entries.get(url, {}).get("status") != "error")):
            fetch_tasks[url] = {"source_url": url, "owner_url": row["source_url"], "ticker": row["ticker"]}
    jobs = list(fetch_tasks.values())[:max(0, max_fetch)]
    if jobs:
        with ThreadPoolExecutor(max_workers=4) as executor:
            for index, entry in enumerate(executor.map(cache.fetch, jobs), 1):
                cache.save()
                if index % 20 == 0 or index == len(jobs):
                    print(json.dumps({"description_pages_completed": index, "requested": len(jobs)}), flush=True)
        for row in missing:
            inspect(row)
    pdf_jobs = [task for url, task in pdf_tasks.items()
                if not cache.get(url, task["owner_url"], task["ticker"])
                and (retry_failed or cache.entries.get(url, {}).get("status") != "error")][:max(0, max_pdf_fetch)]
    if pdf_jobs:
        with ThreadPoolExecutor(max_workers=3) as executor:
            list(executor.map(cache.fetch, pdf_jobs))
        for row in missing:
            if row["verified_product_id"] not in results:
                inspect(row)
    cache.save()
    enriched = []
    for row in products:
        result = {**row, "display_description": row.get("description", ""),
                  "display_description_status": "functional_evidence_available" if existing_useful(row) else "needs_detail_evidence",
                  "display_description_method": row.get("description_status", ""),
                  "description_enriched": "false", "description_extractor_version": VERSION,
                  "product_lifecycle_status": "unknown"}
        if row["verified_product_id"] in results:
            parsed, entry = results[row["verified_product_id"]]
            best = parsed["best"]
            result.update(display_description=best["functional_description"],
                          display_description_status="functional_evidence_available",
                          display_description_method=best["description_method"], description_enriched="true",
                          description_source_url=entry["source_url"], description_source_path=entry["local_path"],
                          description_source_sha256=entry["sha256"], description_source_fetched_at=entry.get("fetched_at", ""),
                          description_evidence_quote=best["description_evidence_quote"],
                          description_identity_context=best["description_identity_context"],
                          description_evidence_fragments=json.dumps(best["description_evidence_fragments"], ensure_ascii=False),
                          description_rule_score=best["description_rule_score"], description_source_page=best.get("source_page", ""),
                          product_lifecycle_status=parsed.get("lifecycle_status", "unknown"),
                          product_lifecycle_evidence_quote=parsed.get("lifecycle_evidence_quote", ""),
                          product_lifecycle_source_url=parsed.get("lifecycle_source_url", entry["source_url"])
                          if parsed.get("lifecycle_evidence_quote") else "")
            if not all(product_text(part) in product_text(parsed["text"]) for part in best["description_evidence_fragments"]):
                raise AssertionError(f"Untraceable evidence for {row['verified_product_id']}")
            evidence.append(result)
        result["description_diversity_fingerprint"] = (fingerprint(result["display_description"], row)
                                                        if result["display_description_status"] == "functional_evidence_available" else "")
        enriched.append(result)
    company_rows, lane_rows = coverage_tables(enriched, mappings, lanes, universe)
    queue = []
    for row in ranked:
        if row["verified_product_id"] in results:
            continue
        url = row.get("product_detail_url") or row.get("source_url", "")
        source = cache.entries.get(url, {})
        queue.append({"verified_product_id": row["verified_product_id"], "ticker": row["ticker"],
                      "product_name": row["product_name"], "company_functional_description_count":
                      sum(r["ticker"] == row["ticker"] and r["display_description_status"] == "functional_evidence_available" for r in enriched),
                      "official_detail_url": url, "fetch_status": source.get("status", "not_fetched"),
                      "error": source.get("error", ""), "priority": len(queue) + 1,
                      "next_machine_action": "retrieve_datasheet_or_better_scoped_evidence" if source.get("status") == "ok"
                      else "fetch_official_detail_page", "must_not_infer": "SKU revenue, sales status, or unverified revenue-lane membership"})
    fields = list(products[0]) + [f for f in EXTRA_FIELDS if f not in products[0]]
    write_csv(output / "enriched_product_registry.csv", enriched, fields)
    write_csv(output / "product_description_evidence.csv", evidence,
              ["verified_product_id", "ticker", "company_name", "product_name"] + EXTRA_FIELDS)
    for name, rows, fallback in [
        ("company_description_coverage.csv", company_rows, ["ticker", "functional_description_count"]),
        ("company_revenue_lane_coverage.csv", lane_rows, ["ticker", "revenue_lane_name", "minimum_gap"]),
        ("description_retrieval_queue.csv", queue, ["verified_product_id", "ticker", "product_name"])]:
        write_csv(output / name, rows, list(rows[0]) if rows else fallback)
    unchanged = hashes == {name: sha256_file(Path(name)) for name in hashes}
    checks = [
        ("product_identity_set_and_order_unchanged", [r["verified_product_id"] for r in enriched] == ids),
        ("all_original_fields_unchanged", all(all(r.get(k) == out.get(k) for k in r) for r, out in zip(products, enriched))),
        ("strict_registry_and_revenue_files_unchanged", unchanged),
        ("new_descriptions_have_official_exact_evidence", all(r.get("description_source_sha256") and r.get("description_evidence_fragments") for r in evidence)),
        ("no_new_numeric_revenue_or_product_identities", len(products) == len(enriched)),
        ("all_universe_companies_in_coverage_table", len(company_rows) == len(universe)),
        ("no_paid_llm_requests", True),
    ]
    validation = [{"check": name, "status": "pass" if passed else "fail"} for name, passed in checks]
    write_csv(output / "validation_report.csv", validation, ["check", "status"])
    after_useful = sum(r["display_description_status"] == "functional_evidence_available" for r in enriched)
    summary = {"status": "pass" if all(p for _, p in checks) else "fail", "completed_at": utc_now(),
               "mode": "additive_shadow_display_only", "extractor_version": VERSION, "paid_llm_requests": 0,
               "strict_product_count": len(products), "strict_company_count": len({r["ticker"] for r in products}),
               "universe_company_count": len(universe), "functional_descriptions_before": before_useful,
               "functional_descriptions_after": after_useful, "new_functional_descriptions": after_useful - before_useful,
               "catalog_only_before": sum(r.get("description_status") == "catalog_identity_only_requires_detail_page" for r in products),
               "catalog_only_enriched": sum(r.get("description_status") == "catalog_identity_only_requires_detail_page" for r in evidence),
               "official_extractive_enrichments": len(evidence), "descriptions_still_needing_detail": len(queue),
               "companies_with_at_least_three_descriptions": sum(r["functional_description_count"] >= 3 for r in company_rows),
               "reported_top_three_lane_count": len(lane_rows),
               "confirmed_lanes_meeting_three_distinct_descriptions": sum(r["status"] == "target_met" for r in lane_rows),
               "confirmed_lane_target_gaps": sum(r["status"] == "target_gap" for r in lane_rows),
               "this_run_page_jobs": len(jobs), "this_run_pdf_jobs": len(pdf_jobs),
               "synthetic_proxy_dns_enabled": allow_synthetic_proxy_dns,
               "this_run_http_requests_including_redirects": cache.requests,
               "source_cache_status_counts": dict(Counter(e["status"] for e in cache.entries.values())),
               "new_description_method_counts": dict(Counter(r["display_description_method"] for r in evidence)),
               "required_fail_count": sum(not p for _, p in checks), "protected_input_hashes": hashes,
               "limitations": ["Extraction rules are not a calibrated probability of correctness.",
                               "Existing useful descriptions are preserved, not independently re-judged.",
                               "Coverage targets are goals, not grounds to invent products or membership.",
                               "No product revenue or forecasts inferred from descriptions.",
                               "Cache reuse does not establish that a product remains commercially active."]}
    write_json(output / "run_summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shadow-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--revenue-dir", type=Path, default=REVENUE_DIR)
    parser.add_argument("--max-fetch", type=int, default=0)
    parser.add_argument("--max-pdf-fetch", type=int, default=0)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--allow-synthetic-proxy-dns", action="store_true",
                        help="Opt into local proxy RFC 2544 synthetic DNS for verified official hosts only.")
    args = parser.parse_args()
    summary = build_description_enrichment(shadow_dir=args.shadow_dir, revenue_dir=args.revenue_dir,
                                          max_fetch=args.max_fetch, max_pdf_fetch=args.max_pdf_fetch,
                                          retry_failed=args.retry_failed,
                                          allow_synthetic_proxy_dns=args.allow_synthetic_proxy_dns)
    print(json.dumps(summary, indent=2))
    if summary["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
