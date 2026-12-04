"""Build the Ciena anchor-company record through the generic company builder."""

from __future__ import annotations

import argparse
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.build_company_anchor import build_company_anchor
from scripts.config import (
    BOOTSTRAP_DIR,
    CIENA_CLASSIFICATION_PATH,
    CIENA_COMPANY_PROFILE_PATH,
    CIENA_FETCH_CACHE_DIR,
    CIENA_MASTER_PATH,
    CIENA_PRODUCTS_PATH,
    CIENA_SEGMENTS_PATH,
    CIENA_SOURCE_INVENTORY_PATH,
    CIENA_SOURCES_PATH,
    CIENA_ROUTING_PATH,
)


def build_anchor_company(*, refresh: bool = False, fail_fast: bool = False) -> dict:
    """Build the Ciena anchor-company record using the generic framework."""
    return build_company_anchor(
        company_id="ciena",
        company_name="Ciena",
        ticker="CIEN",
        official_domains=["ciena.com", "blueplanet.com"],
        refresh=refresh,
        fail_fast=fail_fast,
        bootstrap_path=BOOTSTRAP_DIR / "ciena_anchor_bootstrap.json",
        source_inventory_path=CIENA_SOURCE_INVENTORY_PATH,
        fetch_cache_dir=CIENA_FETCH_CACHE_DIR,
        output_paths={
            "company_profile": CIENA_COMPANY_PROFILE_PATH,
            "classification": CIENA_CLASSIFICATION_PATH,
            "routing": CIENA_ROUTING_PATH,
            "segments": CIENA_SEGMENTS_PATH,
            "products": CIENA_PRODUCTS_PATH,
            "sources": CIENA_SOURCES_PATH,
            "master": CIENA_MASTER_PATH,
            "source_inventory": CIENA_SOURCE_INVENTORY_PATH,
        },
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-fetch and overwrite cached source documents.",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Abort immediately if any source fetch fails.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    master_record = build_anchor_company(
        refresh=args.refresh,
        fail_fast=args.fail_fast,
    )
    print("Wrote anchor-company outputs:")
    print("-", CIENA_MASTER_PATH)
    print("-", CIENA_COMPANY_PROFILE_PATH)
    print("-", CIENA_CLASSIFICATION_PATH)
    print("-", CIENA_ROUTING_PATH)
    print("-", CIENA_SEGMENTS_PATH)
    print("-", CIENA_PRODUCTS_PATH)
    print("-", CIENA_SOURCES_PATH)
    print("Segment count:", len(master_record["segments"]))
    print("Product count:", len(master_record["products"]))


if __name__ == "__main__":
    main()
