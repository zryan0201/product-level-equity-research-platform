"""Build official company classification records plus internal extraction profile metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.schemas import (
    COMPANY_CLASSIFICATION_SCHEMA,
    INTERNAL_PROFILE_SCHEMA,
    STANDARD_CLASSIFICATION_ENTRY_SCHEMA,
    validate_record,
)
from scripts.company_profiles import resolve_profile
from scripts.sec_filing_loader import fetch_company_submissions, resolve_cik_from_ticker


def build_company_classification(
    *,
    company_id: str,
    company_name: str,
    ticker: str,
    profile_name: str,
    bootstrap: dict[str, Any],
    official_classifications: list[dict[str, Any]] | None = None,
    internal_profile_source: str | None = None,
    routing_decision: dict[str, Any] | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Build the external-standard and internal-profile classification payload."""
    official_classifications = official_classifications or collect_official_classifications(
        ticker=ticker,
        bootstrap=bootstrap,
        refresh=refresh,
    )

    internal_profile = {
        "profile_name": profile_name,
        "profile_label": resolve_profile(profile_name).get("profile_label", format_profile_label(profile_name)),
        "classification_role": "internal_extraction_profile",
        "source": internal_profile_source or ("bootstrap.profile" if bootstrap.get("profile") else "pipeline_profile_inference"),
    }
    validate_record(
        internal_profile,
        INTERNAL_PROFILE_SCHEMA,
        schema_name=f"{company_id}.internal_profile",
    )

    payload = {
        "company_id": company_id,
        "company_name": company_name,
        "ticker": ticker.upper(),
        "official_classifications": official_classifications,
        "internal_profile": internal_profile,
        "classification_notes": [
            *bootstrap.get("classification_notes", []),
            *build_routing_notes(routing_decision),
            "Official classifications are kept separate from internal extraction profiles.",
        ],
    }
    validate_record(
        payload,
        COMPANY_CLASSIFICATION_SCHEMA,
        schema_name=f"{company_id}.company_classification",
    )
    return payload


def collect_official_classifications(
    *,
    ticker: str,
    bootstrap: dict[str, Any],
    refresh: bool = False,
) -> list[dict[str, Any]]:
    """Collect official classification entries from SEC and bootstrap inputs."""
    collected = []

    sec_sic_entry = build_sec_sic_classification(
        ticker=ticker,
        refresh=refresh,
    )
    if sec_sic_entry is not None:
        collected.append(sec_sic_entry)

    for entry in bootstrap.get("official_classifications", []):
        normalized = normalize_classification_entry(entry)
        validate_record(
            normalized,
            STANDARD_CLASSIFICATION_ENTRY_SCHEMA,
            schema_name=f"{ticker}.official_classification",
        )
        collected.append(normalized)

    return dedupe_classification_entries(collected)


def build_sec_sic_classification(
    *,
    ticker: str,
    refresh: bool = False,
) -> dict[str, Any] | None:
    """Build one official SEC SIC classification entry from EDGAR submissions metadata."""
    cik, _company_title = resolve_cik_from_ticker(ticker, refresh=refresh)
    submissions = fetch_company_submissions(cik, refresh=refresh)
    sic_code = submissions.get("sic")
    sic_label = str(submissions.get("sicDescription", "")).strip()
    if not sic_code or not sic_label:
        return None

    return {
        "standard_name": "SEC_SIC",
        "standard_version": "EDGAR company submissions",
        "level_name": "Industry",
        "code": str(sic_code).strip(),
        "label": sic_label,
        "source": f"https://data.sec.gov/submissions/CIK{cik}.json",
        "source_type": "sec_submissions_json",
        "is_primary": True,
    }


def normalize_classification_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Normalize a manually supplied official classification entry."""
    return {
        "standard_name": str(entry.get("standard_name", "")).strip(),
        "standard_version": str(entry.get("standard_version", "")).strip(),
        "level_name": str(entry.get("level_name", "")).strip(),
        "code": str(entry.get("code", "")).strip(),
        "label": str(entry.get("label", "")).strip(),
        "source": str(entry.get("source", "")).strip(),
        "source_type": str(entry.get("source_type", "")).strip(),
        "is_primary": bool(entry.get("is_primary", False)),
    }


def dedupe_classification_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate official classification entries while preserving order."""
    deduped = []
    seen: set[tuple[str, str, str]] = set()
    for entry in entries:
        key = (
            entry["standard_name"].upper(),
            entry["code"],
            entry["label"].lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(entry)
    return deduped


def build_routing_notes(routing_decision: dict[str, Any] | None) -> list[str]:
    """Convert routing metadata into lightweight classification notes."""
    if not routing_decision:
        return []
    return [
        (
            "Internal extraction profile routed via "
            f"{routing_decision.get('routing_mode', 'unknown')} with "
            f"{routing_decision.get('confidence_label', 'unknown')} confidence and "
            f"{routing_decision.get('support_level', 'unknown')} support coverage."
        )
    ]


def format_profile_label(profile_name: str) -> str:
    """Convert an internal profile name to a user-facing label."""
    cleaned = " ".join(profile_name.replace("_", " ").split()).strip()
    if not cleaned:
        return "Generic"
    return cleaned.title()


__all__ = [
    "build_company_classification",
    "collect_official_classifications",
]
