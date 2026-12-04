"""Run the full anchor, peer, and comparison pipeline end to end."""

from __future__ import annotations

import argparse
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.build_anchor_company import build_anchor_company
from scripts.build_app_payload import build_app_payload
from scripts.build_comparison_pipeline import build_comparison_pipeline
from scripts.build_mobile_agent_state import build_mobile_agent_state
from scripts.build_peer_catalog import build_peer_catalog
from scripts.sync_flutter_payload import sync_flutter_assets


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-fetch source documents before rebuilding the pipeline.",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Abort immediately when a source fetch fails.",
    )
    parser.add_argument(
        "--skip-sec-public-check",
        action="store_true",
        help="Skip SEC ticker-exchange verification for peer-company eligibility.",
    )
    parser.add_argument("--backend-only", action="store_true", help="Do not copy payloads to Flutter.")
    return parser.parse_args()


def run_full_pipeline(
    *,
    refresh: bool = False,
    fail_fast: bool = False,
    skip_sec_public_check: bool = False,
    sync_assets: bool = True,
) -> dict:
    """Run the complete pipeline and return the main generated payloads."""
    build_anchor_company(refresh=refresh, fail_fast=fail_fast)
    build_peer_catalog(
        refresh=refresh,
        fail_fast=fail_fast,
        verify_public_listings=not skip_sec_public_check,
    )
    pipeline = build_comparison_pipeline()
    app_payload = build_app_payload()
    mobile_agent_state = build_mobile_agent_state()
    flutter_asset_paths = sync_flutter_assets() if sync_assets else {}
    return {
        "pipeline": pipeline,
        "app_payload": app_payload,
        "mobile_agent_state": mobile_agent_state,
        "flutter_asset_paths": flutter_asset_paths,
    }


def main() -> None:
    args = parse_args()
    results = run_full_pipeline(
        refresh=args.refresh,
        fail_fast=args.fail_fast,
        skip_sec_public_check=args.skip_sec_public_check,
        sync_assets=not args.backend_only,
    )
    pipeline = results["pipeline"]
    app_payload = results["app_payload"]
    mobile_agent_state = results["mobile_agent_state"]
    flutter_asset_paths = results["flutter_asset_paths"]
    print("Full pipeline rebuilt.")
    print("Comparison count:", len(pipeline["comparison_records"]))
    print("Ranked peer count:", len(pipeline["ranked_comparable_companies"]))
    print("App payload anchor:", app_payload["anchor_company_name"])
    print("Mobile app featured company:", mobile_agent_state["featured_company"]["name"])
    if flutter_asset_paths:
        print("Flutter payload asset:", flutter_asset_paths["app_dashboard_payload"])
        print("Flutter mobile state asset:", flutter_asset_paths["mobile_agent_app_state"])


if __name__ == "__main__":
    main()
