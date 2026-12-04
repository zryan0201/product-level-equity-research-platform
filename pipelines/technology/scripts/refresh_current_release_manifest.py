"""Regenerate the current-release file manifest with sizes and SHA-256 hashes."""

from __future__ import annotations

import argparse
import csv
import hashlib
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE_DIR = BASE_DIR / "technology" / "outputs" / "current_release_20260609"
MANIFEST_RELATIVE_PATH = Path("00_read_me_first/current_release_file_manifest.csv")

PURPOSES = {
    "00_read_me_first": "Release navigation and metadata",
    "01_master_universe_and_coverage": "Master universe and coverage proof",
    "02_final_all_data_by_subsector": "Final subsector and merged all-data tables",
    "03_frontend_ready_outputs": "Frontend display universes and hierarchy payloads",
    "04_global_QA_audits": "Contract, granularity, and extraction-quality audits",
    "05_LLM_AB_test": "LLM versus rule/NLP evaluation",
    "06_reports_and_presentations": "Reports, presentation, script, and walkthrough",
    "07_forecasting_and_revenue_supplement": "Forecasting and product-revenue supplements",
    "08_key_pipeline_code": "Representative code for review",
    "09_submission_package": "Direct submission archive",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(release_dir: Path) -> tuple[Path, int]:
    manifest_path = release_dir / MANIFEST_RELATIVE_PATH
    rows = []
    for path in sorted(release_dir.rglob("*")):
        if not path.is_file() or path == manifest_path:
            continue
        relative = path.relative_to(release_dir)
        folder = relative.parts[0] if len(relative.parts) > 1 else "."
        rows.append(
            {
                "relative_path": relative.as_posix(),
                "folder": folder,
                "file_name": path.name,
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
                "purpose": PURPOSES.get(folder, ""),
            }
        )

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["relative_path", "folder", "file_name", "size_bytes", "sha256", "purpose"],
        )
        writer.writeheader()
        writer.writerows(rows)
    return manifest_path, len(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-dir", type=Path, default=DEFAULT_RELEASE_DIR)
    args = parser.parse_args()
    manifest_path, row_count = build_manifest(args.release_dir.resolve())
    print(f"Wrote {row_count} manifest rows to {manifest_path}")


if __name__ == "__main__":
    main()
