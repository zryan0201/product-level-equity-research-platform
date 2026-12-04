"""Import manual accuracy review for completed Technology Hardware subsectors."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)

DEFAULT_SOURCE_FILE = Path.home() / "Downloads" / "completed_subsectors_manual_accuracy_review_second_pass.csv"
MANUAL_ACCURACY_JSON_PATH = SECTOR_DIR / "outputs" / "manual_accuracy_review_registry.json"
MANUAL_ACCURACY_CSV_PATH = SECTOR_DIR / "outputs" / "manual_accuracy_review_registry.csv"
MANUAL_CORRECTION_JSON_PATH = SECTOR_DIR / "outputs" / "manual_accuracy_correction_queue.json"
MANUAL_CORRECTION_CSV_PATH = SECTOR_DIR / "outputs" / "manual_accuracy_correction_queue.csv"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
    },
]
COMPLETED_SUBSECTOR_LABEL_BY_CODE = {config["code"]: config["label"] for config in SUBSECTORS}
COMPLETED_SUBSECTOR_DECISION_BY_CODE = {
    "10102010": "reclassify_to_10102010_semiconductors",
    "10102015": "reclassify_to_10102015_electronic_components",
    "10102020": "reclassify_to_10102020_production_technology_equipment",
    "10102030": "reclassify_to_10102030_computer_hardware",
    "10102035": "reclassify_to_10102035_electronic_office_equipment",
}

CSV_FIELDS = [
    "ticker",
    "company_name",
    "source_subsector_code",
    "source_subsector_label",
    "source_smart_review_priority",
    "source_pipeline_consistency_score",
    "manual_accuracy_review_status",
    "manual_accuracy_decision",
    "manual_effective_scope_status",
    "corrected_subsector_code",
    "corrected_subsector_label",
    "corrected_fit_status",
    "manual_confidence",
    "review_severity",
    "manual_evidence_summary",
    "manual_issue_note",
    "recommended_corrective_action_manual",
    "source_urls",
    "source_ref_notes",
    "second_pass_review_status",
    "second_pass_change_type",
    "second_pass_audit_note",
    "second_pass_reviewer_confidence",
    "second_pass_needs_followup",
    "third_pass_audit_verdict",
    "third_pass_change_type",
    "third_pass_final_decision",
    "third_pass_final_subsector_code",
    "third_pass_final_subsector_label",
    "third_pass_final_fit_status",
    "third_pass_audit_note",
    "third_pass_confidence",
    "third_pass_needs_followup",
    "third_pass_reviewed_at",
    "source_file",
    "reviewed_at",
]

KEEP_DECISIONS = {"keep_current"}
ADJACENT_DECISIONS = {"downgrade_to_adjacent_product_fit", "downgrade_to_adjacent_ecosystem_fit"}
RECLASSIFY_DECISIONS = {
    "reclassify_out_of_current_subsector",
    "reclassify_to_10102010_semiconductors",
    "reclassify_to_10102015_electronic_components",
    "reclassify_to_10102020_production_technology_equipment",
    "reclassify_to_10102030_computer_hardware",
    "reclassify_to_10102035_electronic_office_equipment",
}
EXCLUDE_DECISIONS = {"exclude_from_current_technology_hardware_lane"}


def build_manual_accuracy_registry(source_file: Path = DEFAULT_SOURCE_FILE) -> dict[str, Any]:
    """Build normalized manual accuracy registry."""
    source_file = source_file.expanduser().resolve()
    rows = load_csv(source_file)
    records = [normalize_manual_row(row, source_file) for row in rows if clean(row.get("ticker"))]
    records = dedupe_records(records)

    payload = {
        "registry_id": "technology_hardware_completed_subsectors_manual_accuracy_review_v1",
        "status": "generated_from_second_pass_manual_review",
        "source_file": str(source_file),
        "generated_at": date.today().isoformat(),
        "record_count": len(records),
        "decision_counts": dict(Counter(record["manual_accuracy_decision"] for record in records)),
        "review_status_counts": dict(Counter(record["manual_accuracy_review_status"] for record in records)),
        "effective_scope_counts": dict(Counter(record["manual_effective_scope_status"] for record in records)),
        "severity_counts": dict(Counter(record["review_severity"] for record in records)),
        "records": records,
    }
    write_json(MANUAL_ACCURACY_JSON_PATH, payload)
    write_csv(MANUAL_ACCURACY_CSV_PATH, records, CSV_FIELDS)
    correction_records = [
        record
        for record in records
        if record.get("manual_accuracy_review_status") in {"manual_correction_required", "manual_followup_recommended"}
    ]
    write_json(
        MANUAL_CORRECTION_JSON_PATH,
        {
            "queue_id": "technology_hardware_completed_subsectors_manual_accuracy_correction_queue_v1",
            "status": "generated",
            "record_count": len(correction_records),
            "records": correction_records,
        },
    )
    write_csv(MANUAL_CORRECTION_CSV_PATH, correction_records, CSV_FIELDS)

    by_subsector: dict[str, list[dict[str, str]]] = {}
    for record in records:
        by_subsector.setdefault(record["source_subsector_code"], []).append(record)
    for config in SUBSECTORS:
        subset = by_subsector.get(config["code"], [])
        output_json = config["dir"] / "outputs" / "manual_accuracy_review_registry.json"
        output_csv = config["dir"] / "outputs" / "manual_accuracy_review_registry.csv"
        output_correction_json = config["dir"] / "outputs" / "manual_accuracy_correction_queue.json"
        output_correction_csv = config["dir"] / "outputs" / "manual_accuracy_correction_queue.csv"
        correction_subset = [
            record
            for record in subset
            if record.get("manual_accuracy_review_status") in {"manual_correction_required", "manual_followup_recommended"}
        ]
        write_json(
            output_json,
            {
                **{key: value for key, value in payload.items() if key != "records"},
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "record_count": len(subset),
                "records": subset,
            },
        )
        write_csv(output_csv, subset, CSV_FIELDS)
        write_json(
            output_correction_json,
            {
                "queue_id": f"{config['code']}_manual_accuracy_correction_queue_v1",
                "status": "generated",
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "record_count": len(correction_subset),
                "records": correction_subset,
            },
        )
        write_csv(output_correction_csv, correction_subset, CSV_FIELDS)
    return payload


def normalize_manual_row(row: dict[str, str], source_file: Path) -> dict[str, str]:
    """Normalize one manual review row."""
    decision = clean_code(row.get("audit_final_decision")) or clean_code(row.get("manual_accuracy_decision"))
    corrected_code = clean(row.get("audit_final_subsector_code")) or clean(row.get("corrected_subsector_code"))
    source_code = clean(row.get("source_subsector_code")) or clean(row.get("subsector_code"))
    status = manual_review_status(decision, row)
    source_urls = " | ".join(
        value
        for value in [
            clean(row.get("source_urls")),
            clean(row.get("source_url_1")),
            clean(row.get("source_url_2")),
        ]
        if value
    )
    return {
        "ticker": clean(row.get("ticker")).upper(),
        "company_name": clean(row.get("company_name")),
        "source_subsector_code": source_code,
        "source_subsector_label": clean(row.get("source_subsector_label")) or clean(row.get("subsector_label")),
        "source_smart_review_priority": clean(row.get("source_smart_review_priority"))
        or clean(row.get("smart_review_priority")),
        "source_pipeline_consistency_score": clean(row.get("source_pipeline_consistency_score"))
        or clean(row.get("pipeline_consistency_score")),
        "manual_accuracy_review_status": status,
        "manual_accuracy_decision": decision,
        "manual_effective_scope_status": effective_scope_status(decision, corrected_code, source_code),
        "corrected_subsector_code": corrected_code,
        "corrected_subsector_label": clean(row.get("audit_final_subsector_label"))
        or clean(row.get("corrected_subsector_label")),
        "corrected_fit_status": clean(row.get("audit_final_fit_status")) or clean(row.get("corrected_fit_status")),
        "manual_confidence": clean(row.get("audit_confidence"))
        or clean(row.get("manual_confidence"))
        or clean(row.get("second_pass_reviewer_confidence")),
        "review_severity": clean_code(row.get("review_severity")) or "unknown",
        "manual_evidence_summary": clean(row.get("manual_evidence_summary")),
        "manual_issue_note": clean(row.get("manual_issue_note")),
        "recommended_corrective_action_manual": clean(row.get("recommended_corrective_action_manual"))
        or clean(row.get("audit_note")),
        "source_urls": source_urls,
        "source_ref_notes": clean(row.get("source_ref_notes")),
        "second_pass_review_status": clean(row.get("second_pass_review_status")),
        "second_pass_change_type": clean(row.get("second_pass_change_type")),
        "second_pass_audit_note": clean(row.get("second_pass_audit_note")),
        "second_pass_reviewer_confidence": clean(row.get("second_pass_reviewer_confidence")),
        "second_pass_needs_followup": clean(row.get("second_pass_needs_followup")),
        "third_pass_audit_verdict": clean(row.get("audit_verdict")) or clean(row.get("third_pass_audit_verdict")),
        "third_pass_change_type": clean(row.get("audit_change_type")) or clean(row.get("third_pass_change_type")),
        "third_pass_final_decision": clean(row.get("audit_final_decision")) or clean(row.get("third_pass_final_decision")),
        "third_pass_final_subsector_code": clean(row.get("audit_final_subsector_code"))
        or clean(row.get("third_pass_final_subsector_code")),
        "third_pass_final_subsector_label": clean(row.get("audit_final_subsector_label"))
        or clean(row.get("third_pass_final_subsector_label")),
        "third_pass_final_fit_status": clean(row.get("audit_final_fit_status"))
        or clean(row.get("third_pass_final_fit_status")),
        "third_pass_audit_note": clean(row.get("audit_note")) or clean(row.get("third_pass_audit_note")),
        "third_pass_confidence": clean(row.get("audit_confidence")) or clean(row.get("third_pass_confidence")),
        "third_pass_needs_followup": clean(row.get("audit_needs_followup"))
        or clean(row.get("third_pass_needs_followup")),
        "third_pass_reviewed_at": clean(row.get("audit_reviewed_at")) or clean(row.get("third_pass_reviewed_at")),
        "source_file": str(source_file),
        "reviewed_at": date.today().isoformat(),
    }


def manual_review_status(decision: str, row: dict[str, str]) -> str:
    """Return normalized manual review status."""
    followup = clean(row.get("audit_needs_followup")) or clean(row.get("second_pass_needs_followup"))
    followup = followup.lower()
    severity = clean_code(row.get("review_severity"))
    if decision in KEEP_DECISIONS and severity in {"ok", "minor", ""}:
        if is_blocking_followup(followup):
            return "manual_followup_recommended"
        return "manual_validated_keep"
    if decision in ADJACENT_DECISIONS:
        if is_blocking_followup(followup):
            return "manual_followup_recommended"
        return "manual_validated_adjacent_reference"
    if decision in RECLASSIFY_DECISIONS | EXCLUDE_DECISIONS:
        return "manual_correction_required"
    if is_blocking_followup(followup):
        return "manual_followup_recommended"
    return "manual_review_recorded"


def is_blocking_followup(followup: str) -> bool:
    """Return whether follow-up text should change the review status."""
    if not followup or followup in {"no", "n", "false", "0"}:
        return False
    return not followup.startswith("optional")


def effective_scope_status(decision: str, corrected_code: str, source_code: str) -> str:
    """Return effective scope status from manual decision."""
    if decision in ADJACENT_DECISIONS:
        return "current_subsector_adjacent_reference"
    if decision in KEEP_DECISIONS or (corrected_code and corrected_code == source_code):
        return "current_subsector_validated"
    if decision in EXCLUDE_DECISIONS or corrected_code == "OUT_OF_SCOPE":
        return "exclude_from_current_technology_hardware_lane"
    if decision in RECLASSIFY_DECISIONS:
        if corrected_code.startswith("101020"):
            return "reclassify_to_technology_hardware_subsector"
        return "reclassify_out_of_current_subsector"
    return "manual_scope_unclear"


def load_manual_accuracy_index() -> dict[str, dict[str, str]]:
    """Load manual accuracy registry indexed by ticker and source subsector."""
    if not MANUAL_ACCURACY_JSON_PATH.exists():
        return {}
    payload = load_json(MANUAL_ACCURACY_JSON_PATH)
    records = [record for record in payload.get("records", []) if record.get("ticker")]
    index: dict[str, dict[str, str]] = {}
    by_ticker: dict[str, list[dict[str, str]]] = {}
    for record in records:
        ticker = record.get("ticker", "").upper()
        source_code = record.get("source_subsector_code", "")
        index[manual_index_key(ticker, source_code)] = record
        by_ticker.setdefault(ticker, []).append(record)
    for ticker, ticker_records in by_ticker.items():
        if len(ticker_records) == 1:
            index[ticker] = ticker_records[0]
    return index


def manual_index_key(ticker: str, source_subsector_code: str) -> str:
    """Return composite key for manual review records."""
    return f"{str(ticker).upper()}|{source_subsector_code}"


def manual_record_for_subsector(
    ticker: str,
    source_subsector_code: str,
    index: dict[str, dict[str, str]] | None = None,
) -> dict[str, str] | None:
    """Return manual record for one ticker/source-subsector pair."""
    idx = index or load_manual_accuracy_index()
    ticker = str(ticker).upper()
    exact = idx.get(manual_index_key(ticker, source_subsector_code))
    if exact:
        return exact
    if not source_subsector_code:
        return idx.get(ticker)
    ticker_records = manual_records_for_ticker(ticker, idx)
    if len(ticker_records) == 1:
        return infer_cross_subsector_manual_record(ticker_records[0], source_subsector_code)
    return None


def infer_cross_subsector_manual_record(record: dict[str, str], requested_subsector_code: str) -> dict[str, str] | None:
    """Infer the current row action from a source-specific manual record on the same ticker.

    This prevents a manual "keep current" in one subsector from validating the same ticker
    in another subsector. Instead, the duplicate source row is routed to the manually
    confirmed/corrected completed subsector when possible.
    """
    original_source_code = record.get("source_subsector_code", "")
    if not original_source_code or original_source_code == requested_subsector_code:
        return record

    target_code = record.get("corrected_subsector_code", "") or original_source_code
    if target_code == "OUT_OF_SCOPE":
        return inferred_record(record, requested_subsector_code, "exclude_from_current_technology_hardware_lane", target_code)
    if target_code in COMPLETED_SUBSECTOR_LABEL_BY_CODE:
        if target_code == requested_subsector_code:
            return inferred_record(record, requested_subsector_code, "keep_current", target_code)
        return inferred_record(record, requested_subsector_code, decision_for_completed_subsector(target_code), target_code)
    scope = record.get("manual_effective_scope_status", "")
    if scope in {"exclude_from_current_technology_hardware_lane", "reclassify_out_of_current_subsector"}:
        return inferred_record(record, requested_subsector_code, "reclassify_out_of_current_subsector", target_code)
    return None


def inferred_record(
    record: dict[str, str],
    requested_subsector_code: str,
    decision: str,
    target_code: str,
) -> dict[str, str]:
    """Return a source-row-specific inferred manual action."""
    output = dict(record)
    target_label = COMPLETED_SUBSECTOR_LABEL_BY_CODE.get(target_code, record.get("corrected_subsector_label", ""))
    output["source_subsector_code"] = requested_subsector_code
    output["source_subsector_label"] = COMPLETED_SUBSECTOR_LABEL_BY_CODE.get(requested_subsector_code, "")
    output["manual_accuracy_decision"] = decision
    output["manual_effective_scope_status"] = effective_scope_status(decision, target_code, requested_subsector_code)
    output["corrected_subsector_code"] = target_code
    output["corrected_subsector_label"] = target_label
    output["manual_accuracy_review_status"] = inferred_review_status(decision, target_code, requested_subsector_code)
    output["review_severity"] = "major" if output["manual_accuracy_review_status"] == "manual_correction_required" else "ok"
    output["source_ref_notes"] = append_note(
        output.get("source_ref_notes", ""),
        f"inferred_cross_subsector_action_from={record.get('source_subsector_code', '')}",
    )
    return output


def decision_for_completed_subsector(code: str) -> str:
    """Return the shared reclassification decision string for a completed subsector."""
    return COMPLETED_SUBSECTOR_DECISION_BY_CODE.get(code, "reclassify_out_of_current_subsector")


def inferred_review_status(decision: str, target_code: str, requested_subsector_code: str) -> str:
    """Return review status for an inferred cross-subsector action."""
    if decision == "keep_current" and target_code == requested_subsector_code:
        return "manual_validated_keep"
    if decision.startswith("downgrade_to_adjacent"):
        return "manual_validated_adjacent_reference"
    return "manual_correction_required"


def append_note(existing: str, note: str) -> str:
    """Append a compact note to a pipe-delimited field."""
    existing = clean(existing)
    note = clean(note)
    if not existing:
        return note
    if not note or note in existing:
        return existing
    return f"{existing} | {note}"


def manual_records_for_ticker(
    ticker: str,
    index: dict[str, dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Return all manual records for a ticker from an index."""
    idx = index or load_manual_accuracy_index()
    ticker = str(ticker).upper()
    records = []
    seen = set()
    for key, record in idx.items():
        if key == ticker or key.startswith(f"{ticker}|"):
            marker = (record.get("ticker"), record.get("source_subsector_code"))
            if marker not in seen:
                seen.add(marker)
                records.append(record)
    return records


def manual_allows_anchor_in_subsector(ticker: str, subsector_code: str, index: dict[str, dict[str, str]] | None = None) -> bool:
    """Return whether a manually reviewed ticker should anchor current subsector output."""
    record = manual_record_for_subsector(ticker, subsector_code, index)
    if not record:
        return True
    scope = record.get("manual_effective_scope_status", "")
    corrected_code = record.get("corrected_subsector_code", "")
    if scope == "current_subsector_validated":
        return True
    if scope == "current_subsector_adjacent_reference":
        return False
    if corrected_code == subsector_code:
        return True
    return False


def manual_allows_peer_candidate(
    ticker: str,
    index: dict[str, dict[str, str]] | None = None,
    source_subsector_code: str = "",
) -> bool:
    """Return whether a manually reviewed ticker can remain in peer candidate universe."""
    if source_subsector_code:
        records = [manual_record_for_subsector(ticker, source_subsector_code, index)]
    else:
        records = manual_records_for_ticker(ticker, index)
    records = [record for record in records if record]
    if not records:
        return True
    allowed_scopes = {
        "current_subsector_validated",
        "current_subsector_adjacent_reference",
        "reclassify_to_technology_hardware_subsector",
    }
    return any(record.get("manual_effective_scope_status", "") in allowed_scopes for record in records)


def dedupe_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe by ticker and source subsector, keeping the latest row in the source file."""
    by_key: dict[tuple[str, str], dict[str, str]] = {}
    order = []
    for record in records:
        ticker = record.get("ticker", "")
        if not ticker:
            continue
        key = (ticker, record.get("source_subsector_code", ""))
        if key not in by_key:
            order.append(key)
        by_key[key] = record
    return [by_key[key] for key in order]


def clean(value: Any) -> str:
    """Normalize text cell."""
    return " ".join(str(value or "").replace("\n", " ").split())


def clean_code(value: Any) -> str:
    """Normalize code-like text."""
    return clean(value).lower().replace(" ", "_")


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_file", nargs="?", type=Path, default=DEFAULT_SOURCE_FILE)
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_manual_accuracy_registry(args.source_file)
    print("Manual accuracy registry written.")
    print(f"records: {payload['record_count']}")
    print(f"decisions: {payload['decision_counts']}")
    print(f"review_status: {payload['review_status_counts']}")


if __name__ == "__main__":
    main()
