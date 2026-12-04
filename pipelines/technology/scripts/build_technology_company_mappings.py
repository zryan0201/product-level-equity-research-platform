"""Map the classified Technology company CSV into sector and subsector workspaces."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import (
    BASE_DIR,
    TAXONOMY_PATH,
    TECHNOLOGY_WORKSPACE_DIR,
    TECHNOLOGY_WORKSPACE_MASTER_DIR,
    get_sector_nodes,
    get_subsector_nodes,
    load_taxonomy,
    sector_workspace_dir,
    slugify,
    subsector_workspace_dir,
)

COMPANY_CSV_PATH = TECHNOLOGY_WORKSPACE_DIR / "us_technology_sector_companies_icb_classified_2cols.csv"
MASTER_INPUTS_DIR = TECHNOLOGY_WORKSPACE_MASTER_DIR / "inputs"
MASTER_COMPANY_UNIVERSE_PATH = MASTER_INPUTS_DIR / "company_universe_registry.json"
MASTER_COMPANY_UNIVERSE_CSV_PATH = MASTER_INPUTS_DIR / "company_universe_registry.csv"


def read_classified_companies(path: Path = COMPANY_CSV_PATH) -> list[dict[str, Any]]:
    """Read and normalize the user-classified Technology company CSV."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [normalize_company_row(row) for row in rows]


def normalize_company_row(row: dict[str, str]) -> dict[str, Any]:
    """Normalize one CSV row into a stable company seed record."""
    sector_code, sector_label = split_code_name(row["icb_sector_code_name"])
    subsector_code, subsector_label = split_code_name(row["icb_subsector_code_name"])
    ticker = clean_text(row["symbol"]).upper()
    company_name = clean_text(row["company"])
    return {
        "rank": parse_int(row.get("rank")),
        "company_id": slugify(ticker or company_name),
        "ticker": ticker,
        "company_name": company_name,
        "market_cap_display": clean_text(row.get("market_cap_display")),
        "market_cap_usd_approx": parse_int(row.get("market_cap_usd_approx")),
        "source_sector": clean_text(row.get("source_sector")),
        "classification_review_status": clean_text(row.get("industry_segment_check")),
        "source_url": clean_text(row.get("source_url")),
        "notes": clean_text(row.get("notes")),
        "icb": {
            "standard_name": "ICB",
            "standard_version": "v5.0",
            "industry_code": "10",
            "industry_label": "Technology",
            "sector_code": sector_code,
            "sector_label": sector_label,
            "subsector_code": subsector_code,
            "subsector_label": subsector_label,
            "classification_source": str(COMPANY_CSV_PATH.relative_to(BASE_DIR)),
            "classification_source_type": "user_classified_csv",
        },
    }


def validate_company_mappings(
    companies: list[dict[str, Any]],
    taxonomy: dict[str, Any],
) -> None:
    """Ensure every CSV classification maps to a known ICB Technology node."""
    sector_codes = {node["code"] for node in get_sector_nodes(taxonomy)}
    subsector_codes = {node["code"] for node in get_subsector_nodes(taxonomy)}
    errors = []
    for company in companies:
        sector_code = company["icb"]["sector_code"]
        subsector_code = company["icb"]["subsector_code"]
        if sector_code not in sector_codes:
            errors.append(f"{company['ticker']} unknown sector code {sector_code}")
        if subsector_code not in subsector_codes:
            errors.append(f"{company['ticker']} unknown subsector code {subsector_code}")
    if errors:
        raise ValueError("Invalid company ICB mapping: " + "; ".join(errors[:20]))


def write_company_mappings() -> dict[str, Any]:
    """Write master, sector, and subsector company registries."""
    taxonomy = load_taxonomy()
    companies = read_classified_companies()
    validate_company_mappings(companies, taxonomy)

    write_json(
        MASTER_COMPANY_UNIVERSE_PATH,
        {
            "source_csv_path": str(COMPANY_CSV_PATH.relative_to(BASE_DIR)),
            "taxonomy_path": str(TAXONOMY_PATH.relative_to(BASE_DIR)),
            "company_count": len(companies),
            "companies": companies,
        },
    )
    write_company_csv(MASTER_COMPANY_UNIVERSE_CSV_PATH, companies)

    sectors = {node["code"]: node for node in get_sector_nodes(taxonomy)}
    subsectors = {node["code"]: node for node in get_subsector_nodes(taxonomy)}
    companies_by_sector: dict[str, list[dict[str, Any]]] = {}
    companies_by_subsector: dict[str, list[dict[str, Any]]] = {}
    for company in companies:
        companies_by_sector.setdefault(company["icb"]["sector_code"], []).append(company)
        companies_by_subsector.setdefault(company["icb"]["subsector_code"], []).append(company)

    sector_outputs = []
    for sector_code, sector_companies in sorted(companies_by_sector.items()):
        sector = sectors[sector_code]
        sector_dir = sector_workspace_dir(sector)
        sector_inputs_dir = sector_dir / "inputs"
        sector_outputs_dir = sector_dir / "outputs"
        sector_review_dir = sector_dir / "review"
        for directory in (sector_inputs_dir, sector_outputs_dir, sector_review_dir):
            write_text(directory / ".gitkeep", "")
        sector_registry_path = sector_inputs_dir / "company_registry.json"
        write_json(
            sector_registry_path,
            {
                "sector_code": sector_code,
                "sector_label": sector["label"],
                "company_count": len(sector_companies),
                "companies": sorted(sector_companies, key=company_sort_key),
            },
        )
        sector_outputs.append(str(sector_registry_path.relative_to(BASE_DIR)))

    subsector_outputs = []
    for subsector_code, subsector_companies in sorted(companies_by_subsector.items()):
        subsector = subsectors[subsector_code]
        sector = sectors[subsector["parent_code"]]
        subsector_dir = subsector_workspace_dir(sector, subsector)
        seed_path = subsector_dir / "inputs" / "company_seed_registry.json"
        write_json(
            seed_path,
            {
                "subsector_code": subsector_code,
                "subsector_label": subsector["label"],
                "sector_code": sector["code"],
                "sector_label": sector["label"],
                "company_count": len(subsector_companies),
                "companies": sorted(subsector_companies, key=company_sort_key),
            },
        )
        subsector_outputs.append(str(seed_path.relative_to(BASE_DIR)))

    return {
        "company_count": len(companies),
        "sector_count": len(companies_by_sector),
        "subsector_count": len(companies_by_subsector),
        "master_registry_path": str(MASTER_COMPANY_UNIVERSE_PATH.relative_to(BASE_DIR)),
        "sector_registry_paths": sector_outputs,
        "subsector_seed_paths": subsector_outputs,
    }


def split_code_name(value: str) -> tuple[str, str]:
    """Split values such as '10102010 Semiconductors' into code and label."""
    cleaned = clean_text(value)
    if " " not in cleaned:
        raise ValueError(f"Expected '<code> <label>' classification value, got: {value!r}")
    code, label = cleaned.split(" ", 1)
    return code.strip(), label.strip()


def clean_text(value: Any) -> str:
    """Normalize text values from CSV."""
    return " ".join(str(value or "").split()).strip()


def parse_int(value: Any) -> int | None:
    """Parse a CSV integer, preserving missing values as null."""
    cleaned = clean_text(value)
    if not cleaned:
        return None
    return int(cleaned)


def company_sort_key(company: dict[str, Any]) -> tuple[int, str]:
    """Sort by CSV rank, then ticker."""
    rank = company.get("rank")
    return (rank if isinstance(rank, int) else 10**9, company["ticker"])


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write stable JSON output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_text(path: Path, content: str) -> None:
    """Write text output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write(content)


def write_company_csv(path: Path, companies: list[dict[str, Any]]) -> None:
    """Write a flat CSV copy of the normalized company universe."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "rank",
        "ticker",
        "company_name",
        "market_cap_display",
        "market_cap_usd_approx",
        "sector_code",
        "sector_label",
        "subsector_code",
        "subsector_label",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for company in sorted(companies, key=company_sort_key):
            writer.writerow(
                {
                    "rank": company["rank"],
                    "ticker": company["ticker"],
                    "company_name": company["company_name"],
                    "market_cap_display": company["market_cap_display"],
                    "market_cap_usd_approx": company["market_cap_usd_approx"],
                    "sector_code": company["icb"]["sector_code"],
                    "sector_label": company["icb"]["sector_label"],
                    "subsector_code": company["icb"]["subsector_code"],
                    "subsector_label": company["icb"]["subsector_label"],
                }
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate CSV mappings without writing files.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.check:
        taxonomy = load_taxonomy()
        companies = read_classified_companies()
        validate_company_mappings(companies, taxonomy)
        print("Company mappings validated.")
        print("Company count:", len(companies))
        return

    outputs = write_company_mappings()
    print("Technology company mappings written.")
    print("Company count:", outputs["company_count"])
    print("Sector count:", outputs["sector_count"])
    print("Subsector count:", outputs["subsector_count"])
    print("Master registry:", outputs["master_registry_path"])


if __name__ == "__main__":
    main()
