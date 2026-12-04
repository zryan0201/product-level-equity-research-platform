"""CLI for prompt-driven discovery of company source inventories."""

from __future__ import annotations

import argparse
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import DISCOVERY_PROCESSED_DIR
from scripts.source_discovery import DEFAULT_PROMPT, discover_company_sources
from scripts.utils_io import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company-id", required=True, help="Stable internal company ID, such as ciena.")
    parser.add_argument("--company-name", required=True, help="Display company name, such as Ciena.")
    parser.add_argument("--ticker", default="", help="Stock ticker used for SEC filing discovery.")
    parser.add_argument(
        "--domain",
        action="append",
        dest="domains",
        required=True,
        help="Official company domain. Repeat for multiple domains.",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="Prompt describing the source types you want to discover.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refresh crawler and SEC caches instead of reusing local results.",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=40,
        help="Maximum number of official HTML pages to crawl.",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=2,
        help="Maximum crawl depth from the seed pages.",
    )
    parser.add_argument(
        "--max-sitemap-urls-per-domain",
        type=int,
        default=250,
        help="Maximum sitemap URLs to read per official domain.",
    )
    parser.add_argument(
        "--inventory-output",
        default="",
        help="Optional custom output path for the discovered source inventory list.",
    )
    parser.add_argument(
        "--report-output",
        default="",
        help="Optional custom output path for the full discovery report.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = discover_company_sources(
        company_id=args.company_id,
        company_name=args.company_name,
        ticker=args.ticker or None,
        official_domains=args.domains,
        prompt=args.prompt,
        refresh=args.refresh,
        max_pages=args.max_pages,
        max_depth=args.max_depth,
        max_sitemap_urls_per_domain=args.max_sitemap_urls_per_domain,
    )

    inventory_output = Path(args.inventory_output) if args.inventory_output else (
        DISCOVERY_PROCESSED_DIR / f"{args.company_id}_discovered_source_inventory.json"
    )
    report_output = Path(args.report_output) if args.report_output else (
        DISCOVERY_PROCESSED_DIR / f"{args.company_id}_source_discovery_report.json"
    )

    write_json(inventory_output, report["sources"])
    write_json(report_output, report)

    print("Wrote discovery outputs:")
    print("-", inventory_output)
    print("-", report_output)
    print("Source count:", report["source_count"])
    print("Source types:", ", ".join(sorted(report["source_counts_by_type"])))


if __name__ == "__main__":
    main()
