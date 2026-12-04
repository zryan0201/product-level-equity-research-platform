"""Build the Robinhood anchor-company record through the generic company builder."""

from __future__ import annotations

import argparse
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.build_company_anchor import build_company_anchor
from scripts.config import (
    company_classification_path,
    company_fetch_cache_dir,
    company_master_path,
    company_products_path,
    company_profile_path,
    company_routing_path,
    company_segments_path,
    company_source_inventory_path,
    company_sources_path,
    reusable_company_inventory,
)


def build_robinhood_anchor(*, refresh: bool = False, fail_fast: bool = False) -> dict:
    """Build the Robinhood anchor-company record using the generic framework."""
    company_id = "robinhood"
    return build_company_anchor(
        company_id=company_id,
        company_name="Robinhood Markets",
        ticker="HOOD",
        official_domains=["robinhood.com", "aboutrobinhood.com", "investors.robinhood.com"],
        refresh=refresh,
        fail_fast=fail_fast,
        source_inventory_path=reusable_company_inventory(company_id),
        fetch_cache_dir=company_fetch_cache_dir(company_id),
        output_paths={
            "company_profile": company_profile_path(company_id),
            "classification": company_classification_path(company_id),
            "routing": company_routing_path(company_id),
            "segments": company_segments_path(company_id),
            "products": company_products_path(company_id),
            "sources": company_sources_path(company_id),
            "master": company_master_path(company_id),
            "source_inventory": company_source_inventory_path(company_id),
        },
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Re-fetch and overwrite cached source documents.")
    parser.add_argument("--fail-fast", action="store_true", help="Abort immediately if any source fetch fails.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    master_record = build_robinhood_anchor(
        refresh=args.refresh,
        fail_fast=args.fail_fast,
    )
    company_id = "robinhood"
    print("Wrote anchor-company outputs:")
    print("-", company_master_path(company_id))
    print("-", company_profile_path(company_id))
    print("-", company_classification_path(company_id))
    print("-", company_routing_path(company_id))
    print("-", company_segments_path(company_id))
    print("-", company_products_path(company_id))
    print("-", company_sources_path(company_id))
    print("Segment count:", len(master_record["segments"]))
    print("Product count:", len(master_record["products"]))


if __name__ == "__main__":
    main()
