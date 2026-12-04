"""Fetch bounded official revenue sources and build an additive, scope-aware ledger."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from continuous_intelligence_common import BASE_DIR, CONTINUOUS_OUTPUT_DIR, SERVING_DB_PATH, read_json, sha256_file, utc_now, write_json
from enrich_official_product_descriptions import OfficialSourceCache

sys.path.insert(0, str(BASE_DIR / "product_revenue_pipeline/src"))
DEFAULT_REVENUE = BASE_DIR / "technology/outputs/product_revenue_intelligence_v2_shadow"
CONFIG = BASE_DIR / "product_revenue_pipeline/configs/specific_revenue_official_sources.json"


class RevenueSourceCache(OfficialSourceCache):
    @staticmethod
    def validate_public_url(url, owner, allow_synthetic_proxy_dns=False):
        # This exact CDN destination was verified from NVIDIA's own HTTP 302.
        approved = {
            "https://investor.nvidia.com/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf":
            "https://s201.q4cdn.com/141608511/files/doc_financials/2025/Q425/Q4FY25-CFO-Commentary.pdf"
        }
        effective_owner = url if approved.get(owner) == url else owner
        OfficialSourceCache.validate_public_url(url, effective_owner, allow_synthetic_proxy_dns)


def fetch_sources(output: Path, *, limit: int, allow_synthetic_proxy_dns: bool = False):
    cache = RevenueSourceCache(output, CONTINUOUS_OUTPUT_DIR, allow_synthetic_proxy_dns)
    sources = read_json(CONFIG)["sources"]
    requested = 0
    for source in sources:
        url = source["source_url"]
        if cache.get(url, url, source["ticker"]):
            continue
        if cache.entries.get(url, {}).get("error", "").startswith("HTTPError: 403") or "paused after HTTP 403" in cache.entries.get(url, {}).get("error", ""):
            continue
        if requested >= limit:
            continue
        entry = cache.fetch({"source_url": url, "owner_url": url, "ticker": source["ticker"]})
        requested += 1
        cache.save()
        print(json.dumps({"source_id": source["source_id"], "status": entry["status"], "error": entry.get("error", "")}), flush=True)
    cache.save()
    return {"requested_urls": requested, "http_requests": cache.requests, "paid_api_calls": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revenue-dir", type=Path, default=DEFAULT_REVENUE)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--max-fetch", type=int, default=0)
    parser.add_argument("--allow-synthetic-proxy-dns", action="store_true")
    parser.add_argument("--fetch-only", action="store_true")
    args = parser.parse_args()
    output = args.output_dir or args.revenue_dir / "specific_product_revenue_evidence"
    output.mkdir(parents=True, exist_ok=True)
    baseline = output / "baseline_before.json"
    if not baseline.exists():
        from build_continuous_intelligence_v2 import build_protected_manifest
        paths = [*args.revenue_dir.glob("*.csv"), CONTINUOUS_OUTPUT_DIR / "verified_specific_product_registry_llm_guarded.csv",
                 *CONTINUOUS_OUTPUT_DIR.glob("*comparable*.csv")]
        write_json(baseline, {"captured_at": utc_now(), "production": build_protected_manifest(db_path=SERVING_DB_PATH),
                            "shadow": {str(p): sha256_file(p) for p in paths if p.is_file()}})
    acquisition = fetch_sources(output, limit=max(0, args.max_fetch), allow_synthetic_proxy_dns=args.allow_synthetic_proxy_dns)
    write_json(output / "last_acquisition_summary.json", acquisition)
    if args.fetch_only:
        print(json.dumps(acquisition))
        return
    from product_revenue.specific_product_revenue_evidence import build_specific_revenue_evidence
    result = build_specific_revenue_evidence(revenue_dir=args.revenue_dir, output_dir=output)
    print(json.dumps(result, indent=2))
    if result["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
