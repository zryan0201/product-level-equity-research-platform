"""Build initial manual review package for Consumer Digital Services."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_software_initial_review_package as shared_review
from build_consumer_digital_services_subsector_pipeline import CONSUMER_DIGITAL_SERVICES_DIR, REVIEW_DIR

OUTPUT_CSV = REVIEW_DIR / "consumer_digital_services_initial_manual_review_queue.csv"
SUMMARY_JSON = REVIEW_DIR / "consumer_digital_services_initial_manual_review_summary.json"


def build_review_package() -> dict:
    """Build combined review queue from source, revenue, and NLP outputs."""
    configure_shared_review()
    summary = shared_review.build_review_package()
    summary["package_id"] = "consumer_digital_services_initial_manual_review_package_v1"
    summary["output_csv"] = str(OUTPUT_CSV)
    write_json(SUMMARY_JSON, summary)
    return summary


def configure_shared_review() -> None:
    """Point shared Software review packaging at Consumer Digital Services files."""
    shared_review.OUTPUT_CSV = OUTPUT_CSV
    shared_review.SUMMARY_JSON = SUMMARY_JSON
    shared_review.SOURCE_BACKED_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "source_backed_full_pipeline.json"
    shared_review.REVENUE_MAP_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "revenue_product_map.json"
    shared_review.NLP_DISCOVERY_PATH = CONSUMER_DIGITAL_SERVICES_DIR / "outputs" / "nlp_comparable_discovery.json"


def write_json(path: Path, data: dict) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    return argparse.ArgumentParser(description=__doc__).parse_args()


def main() -> None:
    parse_args()
    summary = build_review_package()
    print("Consumer Digital Services initial review package written.")
    print("Review rows:", summary["review_row_count"])
    print("Priority counts:", summary["priority_counts"])
    print("Output:", summary["output_csv"])


if __name__ == "__main__":
    main()
