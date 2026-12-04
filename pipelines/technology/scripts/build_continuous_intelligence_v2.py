"""Run the continuous filing, product, comparable, and QA pipeline in shadow mode."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from audit_continuous_intelligence_upgrade import audit_continuous_intelligence_upgrade
from build_canonical_product_registry import build_canonical_product_registry
from build_hybrid_comparable_engine_v2 import build_hybrid_comparable_engine_v2
from build_incremental_source_registry import build_incremental_source_registry
from build_new_comparable_discovery import build_new_comparable_discovery
from build_verified_specific_product_layer import build_verified_specific_product_layer
from continuous_intelligence_common import (
    BASE_DIR,
    CONTINUOUS_OUTPUT_DIR,
    CURRENT_RELEASE_DIR,
    SERVING_DB_PATH,
    read_csv,
    sha256_file,
    stable_id,
    utc_now,
    write_json,
)
from extract_filing_product_candidates_llm import extract_filing_product_candidates_llm
from refresh_official_product_pages_shadow import refresh_official_product_pages_shadow
from refresh_sec_submissions_shadow import refresh_sec_submissions_shadow
from process_source_refresh_queue_shadow import process_source_refresh_queue_shadow
from run_specific_product_llm_verification import run_specific_product_llm_verification
from enrich_official_product_descriptions import build_description_enrichment


def build_continuous_intelligence_v2(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    db_path: Path = SERVING_DB_PATH,
    since_date: str = "2026-01-01",
    hash_content: bool = True,
    live_sec_refresh: bool = False,
    live_sec_limit: int = 0,
    live_product_refresh: bool = False,
    live_product_page_limit: int = 0,
    live_product_ticker: str = "",
    process_source_limit: int = 0,
    review_limit: int = 500,
    run_specific_product_llm: bool = False,
    run_product_revenue_intelligence_v2: bool = False,
    product_revenue_output_dir: Path | None = None,
    skip_product_revenue_llm: bool = False,
    cache_only_llm: bool = False,
) -> dict[str, Any]:
    """Execute all v2 stages and prove that protected legacy artifacts are unchanged."""
    output_dir = output_dir.expanduser().resolve()
    db_path = db_path.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = utc_now()
    run_id = stable_id("continuous_run", started_at, db_path, output_dir)
    protected_before = {
        "run_id": run_id,
        "captured_at": started_at,
        "files": build_protected_manifest(db_path=db_path),
    }
    write_json(output_dir / "protected_inputs_before.json", protected_before)

    sec_refresh: dict[str, Any] = {"status": "not_requested"}
    if live_sec_refresh:
        sec_refresh = refresh_sec_submissions_shadow(
            output_dir=output_dir,
            db_path=db_path,
            limit=live_sec_limit,
        )

    product_refresh: dict[str, Any] = {"status": "not_requested"}
    if live_product_refresh:
        product_refresh = refresh_official_product_pages_shadow(
            output_dir=output_dir,
            limit=live_product_page_limit,
            ticker=live_product_ticker,
        )

    source_summary = build_incremental_source_registry(
        output_dir=output_dir,
        db_path=db_path,
        since_date=since_date,
        hash_content=hash_content,
    )
    source_processing: dict[str, Any] = {"status": "not_requested"}
    if process_source_limit > 0:
        source_processing = process_source_refresh_queue_shadow(
            output_dir=output_dir,
            limit=process_source_limit,
        )
        source_summary = build_incremental_source_registry(
            output_dir=output_dir,
            db_path=db_path,
            since_date=since_date,
            hash_content=hash_content,
        )
    filing_product_candidate_summary: dict[str, Any] = {"status": "not_requested"}
    if run_specific_product_llm and not cache_only_llm:
        filing_product_candidate_summary = extract_filing_product_candidates_llm(output_dir=output_dir)
    elif run_specific_product_llm:
        filing_product_candidate_summary = {"status": "existing_cached_candidates_reused", "api_requests": 0}
    product_summary = build_canonical_product_registry(output_dir=output_dir, db_path=db_path)
    specific_product_summary = build_verified_specific_product_layer(output_dir=output_dir, db_path=db_path)
    specific_product_llm_summary: dict[str, Any] = {"status": "not_requested"}
    if run_specific_product_llm:
        specific_product_llm_summary = run_specific_product_llm_verification(
            output_dir=output_dir,
            batch_size=24,
            workers=4,
            cache_only=cache_only_llm,
        )
    discovery_summary = build_new_comparable_discovery(output_dir=output_dir, db_path=db_path)
    comparable_summary = build_hybrid_comparable_engine_v2(
        output_dir=output_dir,
        db_path=db_path,
        review_limit=review_limit,
    )
    product_revenue_summary: dict[str, Any] = {"status": "not_requested"}
    if run_product_revenue_intelligence_v2:
        product_revenue_summary = run_product_revenue_intelligence_stage(
            output_dir=product_revenue_output_dir,
            skip_llm=skip_product_revenue_llm,
            cache_only_llm=cache_only_llm,
        )

    description_summary: dict[str, Any] = {"status": "strict_registry_not_available_or_empty"}
    if read_csv(output_dir / "verified_specific_product_registry_llm_guarded.csv"):
        description_kwargs: dict[str, Any] = {"shadow_dir": output_dir}
        if product_revenue_output_dir is not None:
            description_kwargs["revenue_dir"] = product_revenue_output_dir
        # Display-only enrichment always reuses cached evidence; live fetches are explicit.
        description_summary = build_description_enrichment(**description_kwargs)

    protected_after = {
        "run_id": run_id,
        "captured_at": utc_now(),
        "files": build_protected_manifest(db_path=db_path),
    }
    write_json(output_dir / "protected_inputs_after.json", protected_after)
    audit_summary = audit_continuous_intelligence_upgrade(output_dir=output_dir, db_path=db_path)
    summary = {
        "status": "pass" if audit_summary["required_fail_count"] == 0 and description_summary.get("required_fail_count", 0) == 0 else "fail",
        "run_id": run_id,
        "started_at": started_at,
        "completed_at": utc_now(),
        "mode": "shadow_only",
        "cache_only_llm": cache_only_llm,
        "live_sec_refresh": sec_refresh,
        "live_product_refresh": product_refresh,
        "source_registry": source_summary,
        "source_processing": source_processing,
        "product_registry": product_summary,
        "filing_product_candidate_extraction": filing_product_candidate_summary,
        "verified_specific_product_layer": specific_product_summary,
        "specific_product_llm_verification": specific_product_llm_summary,
        "new_comparable_discovery": discovery_summary,
        "comparable_v2": comparable_summary,
        "product_revenue_intelligence_v2": product_revenue_summary,
        "official_product_description_enrichment": description_summary,
        "contract_audit": audit_summary,
        "protected_file_count": len(protected_after["files"]),
        "legacy_inputs_unchanged": protected_before["files"] == protected_after["files"],
        "production_database_mutated": False,
        "promotion_note": "Promotion is intentionally separate. Shadow outputs are not served automatically.",
    }
    write_json(output_dir / "run_summary.json", summary)
    return summary


def run_product_revenue_intelligence_stage(
    *,
    output_dir: Path | None = None,
    skip_llm: bool = False,
    cache_only_llm: bool = False,
) -> dict[str, Any]:
    """Run the accuracy-first product-revenue layer without promoting its outputs."""
    source_dir = BASE_DIR / "product_revenue_pipeline" / "src"
    source_dir_text = str(source_dir)
    if source_dir_text not in sys.path:
        sys.path.insert(0, source_dir_text)

    from product_revenue.pipeline_v2 import build_parser, run_pipeline

    args = build_parser().parse_args([])
    if output_dir is not None:
        args.output_dir = str(output_dir.expanduser().resolve())
    args.skip_llm = skip_llm
    args.cache_only_llm = cache_only_llm
    return run_pipeline(args)


def build_protected_manifest(*, db_path: Path) -> dict[str, dict[str, Any]]:
    """Hash the serving DB and all completed release/final-data contracts."""
    paths: set[Path] = {db_path}
    if CURRENT_RELEASE_DIR.exists():
        paths.update(path for path in CURRENT_RELEASE_DIR.rglob("*") if path.is_file())
    sectors_dir = BASE_DIR / "technology" / "sectors"
    for pattern in (
        "**/*final_all_data.csv",
        "**/*contract_audit*.csv",
        "**/*contract_audit*.json",
    ):
        paths.update(path for path in sectors_dir.glob(pattern) if path.is_file())
    manifest: dict[str, dict[str, Any]] = {}
    for path in sorted(paths):
        key = str(path.resolve())
        stat = path.stat()
        manifest[key] = {
            "size": stat.st_size,
            "sha256": sha256_file(path),
        }
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--db-path", type=Path, default=SERVING_DB_PATH)
    parser.add_argument("--since-date", default="2026-01-01")
    parser.add_argument("--metadata-hash-only", action="store_true")
    parser.add_argument("--live-sec-refresh", action="store_true")
    parser.add_argument("--live-sec-limit", type=int, default=0)
    parser.add_argument("--live-product-refresh", action="store_true")
    parser.add_argument("--live-product-page-limit", type=int, default=0)
    parser.add_argument("--live-product-ticker", default="")
    parser.add_argument("--process-source-limit", type=int, default=0)
    parser.add_argument("--review-limit", type=int, default=500)
    parser.add_argument("--cache-only-llm", action="store_true", help="Reuse valid cached judgments without LLM API calls; uncached candidates stay pending.")
    parser.add_argument(
        "--run-specific-product-llm",
        action="store_true",
        help="Run the cached/API LLM evidence judge after deterministic product extraction.",
    )
    parser.add_argument(
        "--run-product-revenue-intelligence-v2",
        action="store_true",
        help="Run the accuracy-first product-revenue and forecast layer in its own shadow directory.",
    )
    parser.add_argument(
        "--product-revenue-output-dir",
        type=Path,
        default=None,
        help="Optional product-revenue shadow output directory.",
    )
    parser.add_argument(
        "--skip-product-revenue-llm",
        action="store_true",
        help="Use deterministic product-to-revenue-lane mappings only.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_continuous_intelligence_v2(
        output_dir=args.output_dir,
        db_path=args.db_path,
        since_date=args.since_date,
        hash_content=not args.metadata_hash_only,
        live_sec_refresh=args.live_sec_refresh,
        live_sec_limit=args.live_sec_limit,
        live_product_refresh=args.live_product_refresh,
        live_product_page_limit=args.live_product_page_limit,
        live_product_ticker=args.live_product_ticker,
        process_source_limit=args.process_source_limit,
        review_limit=args.review_limit,
        run_specific_product_llm=args.run_specific_product_llm,
        run_product_revenue_intelligence_v2=args.run_product_revenue_intelligence_v2,
        product_revenue_output_dir=args.product_revenue_output_dir,
        skip_product_revenue_llm=args.skip_product_revenue_llm,
        cache_only_llm=args.cache_only_llm,
    )
    print("Continuous-intelligence v2 shadow run complete.")
    print("status:", summary["status"])
    print("required failures:", summary["contract_audit"]["required_fail_count"])
    if summary["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
