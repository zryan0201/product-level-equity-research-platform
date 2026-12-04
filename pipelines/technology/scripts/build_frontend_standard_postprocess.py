"""Build standardized frontend display and cleaned-description outputs.

This postprocess is intentionally sector-level. It consumes the completed
Technology Hardware subsector outputs and produces a stable frontend contract:

1. One row per searchable company for primary company display.
2. One row per active company/subsector membership for subsector pages.
3. An audit table explaining rows suppressed from display because they are
   duplicate cross-subsector audit records.
4. Cleaned, display-safe product descriptions while preserving raw evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from build_frontend_company_hierarchy import (  # noqa: E402
    PREVIEW_FIELDS,
    build_company_hierarchy,
    write_schema,
)
from icb_technology_taxonomy import BASE_DIR  # noqa: E402


SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
OUTPUTS_DIR = SECTOR_DIR / "outputs"
DEFAULT_OUTPUT_DIR = OUTPUTS_DIR / "frontend_standardized_current"

FALLBACK_SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "slug": "semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
        "final_csv_name": "semiconductors_final_all_data.csv",
        "standard_csv_name": "10102010_semiconductors_frontend_standardized_final_all_data.csv",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "slug": "electronic_components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
        "final_csv_name": "electronic_components_final_all_data.csv",
        "standard_csv_name": "10102015_electronic_components_frontend_standardized_final_all_data.csv",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "slug": "production_technology_equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
        "final_csv_name": "production_technology_equipment_final_all_data.csv",
        "standard_csv_name": "10102020_production_technology_equipment_frontend_standardized_final_all_data.csv",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "slug": "computer_hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
        "final_csv_name": "computer_hardware_final_all_data.csv",
        "standard_csv_name": "10102030_computer_hardware_frontend_standardized_final_all_data.csv",
    },
]

ACTIVE_CORE_ROLES = {
    "active_core_unreviewed",
    "active_core_manual_validated",
    "active_core_reclassified",
}

DISPLAY_POLICY_FIELDS = [
    "frontend_display_scope",
    "frontend_primary_company_display",
    "frontend_subsector_membership_display",
    "frontend_display_company_key",
    "frontend_display_membership_key",
    "frontend_display_selection_rank",
    "frontend_display_selection_reason",
    "frontend_display_policy_version",
]

DESCRIPTION_FIELDS = [
    "product_description",
    "product_entity_descriptions",
    "product_entity_one_sentence_descriptions",
    "source_1_product_descriptions",
    "source_2_product_descriptions",
    "source_3_product_descriptions",
]

PRODUCT_COMPARABLE_DESCRIPTION_FIELDS = [
    "anchor_product_description",
    "peer_product_description",
    "anchor_evidence_snippet",
    "peer_evidence_snippet",
]

ENTITY_COMPARABLE_DESCRIPTION_FIELDS = [
    "anchor_entity_description",
    "peer_entity_description",
    "anchor_evidence_snippet",
    "peer_evidence_snippet",
]

DESCRIPTION_AUDIT_FIELDS = [
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "description_field_count",
    "changed_description_field_count",
    "artifact_hit_before",
    "artifact_hit_after",
    "remaining_artifact_fields",
    "description_quality_status",
    "description_review_reason",
]

MOJIBAKE_REPLACEMENTS = {
    "\u00e2\u0080\u0099": "'",
    "\u00e2\u0080\u0098": "'",
    "\u00e2\u0080\u009c": '"',
    "\u00e2\u0080\u009d": '"',
    "\u00e2\u0080\u0093": "-",
    "\u00e2\u0080\u0094": "-",
    "\u00c2\u00a0": " ",
    "\u00c2\u00ae": "",
    "\u00c2\u00a9": "",
    "\ufffd": "",
}

ARTIFACT_SIGNALS = [
    "skip to main content",
    "source context:",
    "source context",
    "evidence context:",
    "evidence context",
    "products solutions about us",
    "careers company investors newsroom",
    "features and benefits applications",
    "technology back",
    "all about chips back",
    "home products",
    "view all",
    "[ close ]",
    "you don't have an account",
    "you don\u2019t have an account",
    "copyright",
    "\u00a9",
    "\u00e2",
]

NAVIGATION_PATTERNS = [
    r"^\s*search\s+home\s+products\s+",
    r"^\s*search\s+products\s+",
    r"^\s*ok\s+company\s+overview\s+",
    r"\bskip to main content\b",
    r"\bproducts solutions about us\b",
    r"\bcompany about / history\b",
    r"\bcompany life executive team board of directors\b",
    r"\bcareers investors sustainability news & events contact us\b",
    r"\bcareers company investors newsroom\b",
    r"\bfeatures and benefits applications\b",
    r"\brelated products\b",
    r"\bview all\b",
    r"\[ close \].*$",
    r"\blog in you do(?:n'|\u2019)t have an account.*$",
    r"\bregister email.*$",
    r"\blanguage english japanese.*?search\b",
    r"\bsearch products applications services support company\b",
    r"\btechnology back\b",
    r"\ball about chips back\b",
    r"\blithography principles back\b",
    r"\bhome products\b",
    r"\ball rights reserved\b",
    r"\bcopyright\s+\d{4}\b",
    r"\bcopyright\s+\u00a9?.*$",
    r"\bsource context:\s*",
    r"\bevidence context:\s*.*$",
]

PRODUCT_TERMS = {
    "accelerator",
    "adapter",
    "architecture",
    "array",
    "assembly",
    "chip",
    "chipset",
    "component",
    "connector",
    "controller",
    "device",
    "drive",
    "equipment",
    "fabric",
    "filter",
    "fpga",
    "gpu",
    "hardware",
    "inspection",
    "instrument",
    "laser",
    "memory",
    "module",
    "networking",
    "optical",
    "platform",
    "processor",
    "server",
    "sensor",
    "software",
    "solution",
    "storage",
    "switch",
    "system",
    "test",
    "tool",
    "wafer",
}


def build_frontend_standard_postprocess(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    """Build all standardized frontend outputs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    standardized_final_dir = output_dir / "standardized_final_all_data"
    standardized_final_dir.mkdir(parents=True, exist_ok=True)

    audit_rows = load_csv(OUTPUTS_DIR / "completed_subsectors_audit_all_data.csv")
    active_membership_rows = load_csv(OUTPUTS_DIR / "completed_subsectors_active_product_display_universe.csv")
    product_comparable_rows = load_csv(OUTPUTS_DIR / "completed_subsectors_product_comparable_layer.csv")
    entity_comparable_rows = load_csv(OUTPUTS_DIR / "completed_subsectors_product_entity_comparable_layer.csv")

    cleaned_product_comparable_rows = clean_rows(
        product_comparable_rows,
        PRODUCT_COMPARABLE_DESCRIPTION_FIELDS,
    )
    cleaned_entity_comparable_rows = clean_rows(
        entity_comparable_rows,
        ENTITY_COMPARABLE_DESCRIPTION_FIELDS,
    )

    membership_rows = annotate_membership_rows(
        clean_rows(active_membership_rows, DESCRIPTION_FIELDS)
    )
    primary_rows = select_primary_company_rows(membership_rows)
    primary_keys = {display_exact_key(row) for row in primary_rows}
    for row in membership_rows:
        apply_membership_display_scope(row, row_key=display_exact_key(row), primary_keys=primary_keys)

    policy_audit_rows = build_display_policy_audit_rows(audit_rows, membership_rows, primary_rows)
    description_audit_rows = []
    final_output_paths = []
    for config in completed_subsector_configs():
        source_path = config["dir"] / "outputs" / config["final_csv_name"]
        rows = load_csv(source_path)
        cleaned_rows = clean_rows(rows, DESCRIPTION_FIELDS)
        description_audit_rows.extend(build_description_audit_rows(config, rows, cleaned_rows))
        output_path = standardized_final_dir / config["standard_csv_name"]
        write_csv(output_path, cleaned_rows, extend_fields(list(rows[0].keys()) if rows else [], cleaned_rows))
        final_output_paths.append(str(output_path.relative_to(BASE_DIR)))

    write_csv(
        output_dir / "frontend_primary_company_display_universe.csv",
        primary_rows,
        extend_fields(list(active_membership_rows[0].keys()) if active_membership_rows else [], primary_rows),
    )
    write_csv(
        output_dir / "frontend_subsector_membership_display_universe.csv",
        membership_rows,
        extend_fields(list(active_membership_rows[0].keys()) if active_membership_rows else [], membership_rows),
    )
    write_csv(
        output_dir / "frontend_display_policy_audit.csv",
        policy_audit_rows,
        extend_fields(list(audit_rows[0].keys()) if audit_rows else [], policy_audit_rows),
    )
    write_csv(
        output_dir / "frontend_description_quality_audit.csv",
        description_audit_rows,
        DESCRIPTION_AUDIT_FIELDS,
    )
    write_csv(
        output_dir / "product_comparable_layer_cleaned.csv",
        cleaned_product_comparable_rows,
        extend_fields(list(product_comparable_rows[0].keys()) if product_comparable_rows else [], cleaned_product_comparable_rows),
    )
    write_csv(
        output_dir / "product_entity_comparable_layer_cleaned.csv",
        cleaned_entity_comparable_rows,
        extend_fields(list(entity_comparable_rows[0].keys()) if entity_comparable_rows else [], cleaned_entity_comparable_rows),
    )

    primary_payload, primary_preview_rows = build_company_hierarchy(
        primary_rows,
        cleaned_product_comparable_rows,
        cleaned_entity_comparable_rows,
    )
    primary_payload.update(
        {
            "schema_version": "frontend_company_hierarchy_v2_primary_company_display",
            "source": "frontend_primary_company_display_universe.csv",
            "scope": "one_primary_row_per_searchable_company",
            "display_policy_version": "frontend_display_policy_v2",
        }
    )
    membership_payload, membership_preview_rows = build_company_hierarchy(
        membership_rows,
        cleaned_product_comparable_rows,
        cleaned_entity_comparable_rows,
    )
    membership_payload.update(
        {
            "schema_version": "frontend_company_hierarchy_v2_subsector_membership_display",
            "source": "frontend_subsector_membership_display_universe.csv",
            "scope": "one_row_per_company_active_subsector_membership",
            "display_policy_version": "frontend_display_policy_v2",
        }
    )
    write_json(output_dir / "frontend_company_hierarchy_primary.json", primary_payload)
    write_csv(output_dir / "frontend_company_hierarchy_primary_preview.csv", primary_preview_rows, PREVIEW_FIELDS)
    write_json(output_dir / "frontend_company_hierarchy_membership.json", membership_payload)
    write_csv(output_dir / "frontend_company_hierarchy_membership_preview.csv", membership_preview_rows, PREVIEW_FIELDS)
    write_schema(output_dir / "frontend_company_hierarchy_schema.md")

    summary = build_summary(
        output_dir,
        audit_rows,
        active_membership_rows,
        membership_rows,
        primary_rows,
        policy_audit_rows,
        description_audit_rows,
        cleaned_product_comparable_rows,
        cleaned_entity_comparable_rows,
        final_output_paths,
    )
    write_json(output_dir / "frontend_standard_postprocess_summary.json", summary)
    write_readme(output_dir, summary)
    return summary


def completed_subsector_configs() -> list[dict[str, Any]]:
    """Discover completed subsector final CSVs from the contract audit summary."""
    summary_path = OUTPUTS_DIR / "completed_subsector_contract_audit_summary.csv"
    if not summary_path.exists():
        return FALLBACK_SUBSECTORS
    configs = []
    for row in load_csv(summary_path):
        output_path = row.get("output_path", "")
        if not output_path:
            continue
        contract_path = BASE_DIR / output_path
        outputs_dir = contract_path.parent
        final_candidates = sorted(outputs_dir.glob("*_final_all_data.csv"))
        if not final_candidates:
            continue
        final_path = final_candidates[0]
        slug = final_path.name.removesuffix("_final_all_data.csv")
        configs.append(
            {
                "code": row.get("subsector_code", ""),
                "label": row.get("subsector_label", ""),
                "slug": slug,
                "dir": outputs_dir.parent,
                "final_csv_name": final_path.name,
                "standard_csv_name": f"{row.get('subsector_code', '')}_{slug}_frontend_standardized_final_all_data.csv",
            }
        )
    return configs or FALLBACK_SUBSECTORS


def annotate_membership_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Annotate active membership rows with standardized display keys."""
    annotated = []
    for row in rows:
        output = dict(row)
        output.update(base_display_fields(output))
        output["frontend_subsector_membership_display"] = "true"
        output["frontend_display_selection_reason"] = (
            "Selected by manual-adjusted universe as active company/subsector membership."
        )
        annotated.append(output)
    return annotated


def select_primary_company_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return one canonical display row per company."""
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(company_display_key(row), []).append(row)
    primary_rows = []
    for items in grouped.values():
        selected = sorted(items, key=primary_display_sort_key)[0]
        primary = dict(selected)
        apply_membership_display_scope(primary, row_key=display_exact_key(primary), primary_keys={display_exact_key(primary)})
        primary["frontend_display_scope"] = "primary_company_display"
        primary["frontend_primary_company_display"] = "true"
        primary["frontend_display_selection_rank"] = "1"
        primary["frontend_display_selection_reason"] = primary_selection_reason(items, primary)
        primary_rows.append(primary)
    return sorted(primary_rows, key=lambda row: (row.get("active_subsector_code", ""), parse_int(row.get("rank")), row.get("ticker", "")))


def apply_membership_display_scope(row: dict[str, str], row_key: tuple[str, str, str, str], primary_keys: set[tuple[str, str, str, str]]) -> None:
    """Set primary/secondary display fields on a membership row."""
    is_primary = row_key in primary_keys
    row["frontend_display_scope"] = "primary_company_display" if is_primary else "secondary_subsector_membership"
    row["frontend_primary_company_display"] = str(is_primary).lower()
    row["frontend_subsector_membership_display"] = "true"
    row["frontend_display_selection_rank"] = "1" if is_primary else "2"
    row["frontend_display_policy_version"] = "frontend_display_policy_v2"
    row["frontend_display_company_key"] = company_display_key(row)
    row["frontend_display_membership_key"] = membership_display_key(row)
    if not is_primary and not row.get("frontend_display_selection_reason"):
        row["frontend_display_selection_reason"] = (
            "Kept for subsector page membership, but suppressed from one-row company search display."
        )


def build_display_policy_audit_rows(
    audit_rows: list[dict[str, str]],
    membership_rows: list[dict[str, str]],
    primary_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Explain frontend display treatment for every audit row."""
    membership_exact_keys = {display_exact_key(row) for row in membership_rows}
    membership_pairs = {(row.get("ticker", "").upper(), row.get("active_subsector_code", "")) for row in membership_rows}
    primary_exact_keys = {display_exact_key(row) for row in primary_rows}
    output_rows = []
    for row in audit_rows:
        output = dict(row)
        output.update(base_display_fields(output))
        exact_key = display_exact_key(output)
        pair_key = (output.get("ticker", "").upper(), output.get("active_subsector_code", ""))
        role = output.get("active_universe_role", "")
        if exact_key in primary_exact_keys:
            scope = "primary_company_display"
            primary = "true"
            membership = "true"
            rank = "1"
            reason = "Canonical frontend company row selected for search/company profile display."
        elif exact_key in membership_exact_keys:
            scope = "secondary_subsector_membership"
            primary = "false"
            membership = "true"
            rank = "2"
            reason = "Kept for a subsector membership page while another row is primary for company search."
        elif role in ACTIVE_CORE_ROLES and pair_key in membership_pairs:
            scope = "audit_duplicate_suppressed"
            primary = "false"
            membership = "false"
            rank = ""
            reason = "Suppressed because another source row represents the same ticker and active subsector."
        elif role == "active_adjacent_reference":
            scope = "active_reference_only"
            primary = "false"
            membership = "false"
            rank = ""
            reason = "Kept as adjacent/reference context, not a product-display company."
        elif role == "pending_future_subsector":
            scope = "pending_future_subsector"
            primary = "false"
            membership = "false"
            rank = ""
            reason = "Reviewed into a Technology Hardware subsector that is not completed yet."
        elif role in {"excluded_out_of_scope", "excluded_reclassified_outside_completed_subsectors"}:
            scope = "excluded_from_display"
            primary = "false"
            membership = "false"
            rank = ""
            reason = "Manual review excluded the row from the completed frontend display universe."
        else:
            scope = "display_policy_gap"
            primary = "false"
            membership = "false"
            rank = ""
            reason = "Display role could not be resolved; review before frontend use."
        output.update(
            {
                "frontend_display_scope": scope,
                "frontend_primary_company_display": primary,
                "frontend_subsector_membership_display": membership,
                "frontend_display_selection_rank": rank,
                "frontend_display_selection_reason": reason,
                "frontend_display_policy_version": "frontend_display_policy_v2",
            }
        )
        output_rows.append(output)
    return output_rows


def primary_display_sort_key(row: dict[str, str]) -> tuple[int, int, float, float, int, str, str]:
    """Sort candidate display rows for a company."""
    role_rank = {
        "active_core_manual_validated": 1,
        "active_core_reclassified": 2,
        "active_core_unreviewed": 3,
    }.get(row.get("active_universe_role", ""), 9)
    source_matches_active = 0 if row.get("source_subsector_code") == row.get("active_subsector_code") else 1
    quality = -parse_float(row.get("quality_score"))
    consistency = -parse_float(row.get("pipeline_consistency_score"))
    return (
        role_rank,
        source_matches_active,
        quality,
        consistency,
        parse_int(row.get("rank")),
        row.get("active_subsector_code", ""),
        row.get("ticker", ""),
    )


def primary_selection_reason(items: list[dict[str, str]], selected: dict[str, str]) -> str:
    """Explain why a primary display row was selected."""
    if len(items) == 1:
        return "Only active display membership for this company."
    return (
        "Primary selected from multiple active memberships by manual role, source-subsector match, "
        "quality score, consistency score and rank."
    )


def base_display_fields(row: dict[str, str]) -> dict[str, str]:
    """Return stable display key fields."""
    return {
        "frontend_display_company_key": company_display_key(row),
        "frontend_display_membership_key": membership_display_key(row),
        "frontend_display_policy_version": "frontend_display_policy_v2",
    }


def company_display_key(row: dict[str, str]) -> str:
    """Return the one-company display key."""
    ticker = row.get("ticker", "").upper().strip()
    if ticker:
        return ticker
    return normalize_key(row.get("company_name", ""))


def membership_display_key(row: dict[str, str]) -> str:
    """Return the company/subsector membership display key."""
    return "|".join(
        [
            company_display_key(row),
            row.get("active_subsector_code", "") or row.get("subsector_code", ""),
        ]
    )


def display_exact_key(row: dict[str, str]) -> tuple[str, str, str, str]:
    """Return the exact display-row key."""
    return (
        company_display_key(row),
        row.get("company_name", ""),
        row.get("active_subsector_code", ""),
        row.get("source_subsector_code", ""),
    )


def clean_rows(rows: list[dict[str, str]], fields: list[str]) -> list[dict[str, str]]:
    """Return rows with display-safe description fields and raw fields preserved."""
    output_rows = []
    for row in rows:
        output = dict(row)
        changed_fields = []
        remaining_artifact_fields = []
        for field in fields:
            if field not in output:
                continue
            original = output.get(field, "")
            cleaned = clean_description_field(original)
            output[f"raw_{field}"] = original
            output[field] = cleaned
            output[f"display_{field}"] = cleaned
            if normalize_whitespace(cleaned) != normalize_whitespace(original):
                changed_fields.append(field)
            if has_artifact_signal(cleaned):
                remaining_artifact_fields.append(field)
        output["frontend_description_changed_fields"] = " | ".join(changed_fields)
        output["frontend_description_remaining_artifact_fields"] = " | ".join(remaining_artifact_fields)
        output["frontend_description_quality_status"] = "needs_review" if remaining_artifact_fields else "display_ready"
        output_rows.append(output)
    return output_rows


def clean_description_field(value: str) -> str:
    """Clean a possibly pipe-delimited description field."""
    if not str(value or "").strip():
        return ""
    parts = split_pipe_preserve(value)
    if len(parts) > 1:
        cleaned_parts = [clean_description_segment(part) for part in parts]
        return " | ".join(dedupe_text(part for part in cleaned_parts if part))
    return clean_description_segment(value)


def clean_description_segment(value: str) -> str:
    """Clean one description segment into a compact display sentence."""
    original = normalize_raw_text(value)
    if not original:
        return ""
    prefix, body = split_name_prefix(original)
    prefix = clean_name_prefix(prefix)
    body = strip_artifacts(body if body else original)
    if not body or is_low_value_fragment(body):
        body = fallback_body_from_original(original, prefix)
    candidate = best_description_sentence(body)
    if not candidate and body:
        candidate = body
    candidate = strip_artifacts(candidate)
    candidate = trim_to_sentence(candidate, 230 if prefix else 260)
    if prefix:
        candidate = candidate or "Product or platform in the company's technology portfolio."
        return trim_to_sentence(f"{prefix}: {candidate}", 280)
    return candidate


def clean_name_prefix(value: str) -> str:
    """Return a product-like prefix or blank out webpage/title prefixes."""
    prefix = strip_artifacts(value)
    if not prefix:
        return ""
    lowered = prefix.lower()
    bad_prefix_terms = [
        "copyright",
        "all rights reserved",
        "home",
        "global",
        "company overview",
        "search",
        "products",
    ]
    if has_artifact_signal(prefix):
        return ""
    if sum(term in lowered for term in bad_prefix_terms) >= 2:
        return ""
    if is_navigation_sentence(prefix):
        return ""
    return prefix


def normalize_raw_text(value: str) -> str:
    """Normalize text and common mojibake without removing meaning."""
    text = str(value or "")
    for source, target in MOJIBAKE_REPLACEMENTS.items():
        text = text.replace(source, target)
    text = text.replace("\u200b", " ").replace("\xa0", " ")
    text = re.sub(r"\bnan\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" |;:-")
    return text


def split_name_prefix(value: str) -> tuple[str, str]:
    """Split compact 'Name: description' values without treating URLs as names."""
    text = normalize_raw_text(value)
    if ":" not in text:
        return "", text
    prefix, body = text.split(":", 1)
    prefix = prefix.strip(" |;:-")
    body = body.strip(" |;:-")
    if 0 < len(prefix) <= 90 and not re.search(r"https?//|www\.", prefix, flags=re.IGNORECASE):
        return prefix, body
    return "", text


def strip_artifacts(value: str) -> str:
    """Remove known webpage chrome and evidence-note noise."""
    text = normalize_raw_text(value)
    for pattern in NAVIGATION_PATTERNS:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsource context:\s*", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\bevidence context:\s*.*$", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\|\s+", ". ", text)
    text = re.sub(r"\s+", " ", text).strip(" |;:-")
    return text


def fallback_body_from_original(original: str, prefix: str) -> str:
    """Build a conservative fallback when source text is mostly page chrome."""
    text = strip_artifacts(original)
    if prefix and text.lower().startswith(prefix.lower()):
        text = text[len(prefix) :].strip(" |;:-")
    if text and not is_low_value_fragment(text):
        return text
    return "Product or platform in the company's technology portfolio."


def best_description_sentence(value: str) -> str:
    """Pick the most useful sentence-like candidate for frontend display."""
    text = strip_artifacts(value)
    if not text:
        return ""
    chunks = re.split(r"(?<=[.!?])\s+|;\s+|\s{2,}", text)
    candidates = []
    for chunk in chunks:
        candidate = strip_artifacts(chunk)
        if len(candidate) < 18:
            continue
        if is_navigation_sentence(candidate):
            continue
        candidates.append(candidate)
    if not candidates and len(text) >= 18 and not is_navigation_sentence(text):
        candidates.append(text)
    if not candidates:
        return ""
    return max(candidates, key=description_score)


def description_score(value: str) -> tuple[int, int, int]:
    """Score product-like sentences above webpage snippets."""
    lowered = value.lower()
    useful_terms = sum(1 for term in PRODUCT_TERMS if term in lowered)
    verb_terms = sum(1 for term in ["used", "enables", "provides", "supports", "targets", "integrates", "includes"] if term in lowered)
    artifact_penalty = 5 if has_artifact_signal(value) else 0
    length_score = -abs(min(len(value), 240) - 130)
    return (useful_terms + verb_terms - artifact_penalty, length_score, -len(value))


def is_navigation_sentence(value: str) -> bool:
    """Return whether a sentence is mostly site navigation."""
    lowered = value.lower()
    nav_terms = [
        "home",
        "about",
        "careers",
        "investors",
        "newsroom",
        "contact us",
        "login",
        "register",
        "search",
        "language",
    ]
    return sum(term in lowered for term in nav_terms) >= 3


def is_low_value_fragment(value: str) -> bool:
    """Return whether text is too generic or fragmentary for display."""
    text = normalize_raw_text(value)
    lowered = text.lower()
    if not text:
        return True
    if has_artifact_signal(text):
        return True
    words = re.findall(r"[A-Za-z0-9]+", text)
    if len(words) <= 4 and not any(char.isdigit() for char in text):
        return True
    if lowered in {"products", "services", "other", "others", "general review"}:
        return True
    return False


def trim_to_sentence(value: str, max_length: int) -> str:
    """Trim text to a readable sentence boundary."""
    text = normalize_whitespace(value).strip(" |;:-")
    if not text:
        return ""
    if len(text) > max_length:
        trimmed = text[: max_length - 1].rstrip(" ,;:-")
        stop = max(trimmed.rfind("."), trimmed.rfind("?"), trimmed.rfind("!"))
        text = trimmed[: stop + 1] if stop >= 80 else trimmed + "."
    if text and text[-1] not in ".!?":
        text += "."
    return text


def split_pipe_preserve(value: str) -> list[str]:
    """Split pipe-delimited text values while preserving order and uniqueness."""
    return dedupe_text(part.strip() for part in str(value or "").split("|") if part.strip())


def dedupe_text(values: Any) -> list[str]:
    """Return non-empty text values without case-insensitive duplicates."""
    output = []
    seen = set()
    for value in values:
        text = normalize_whitespace(value)
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        output.append(text)
    return output


def has_artifact_signal(value: str) -> bool:
    """Return whether text still contains frontend-unfriendly artifacts."""
    lowered = normalize_raw_text(value).lower()
    if re.search(r"\bnan\b", lowered):
        return True
    return any(signal.lower() in lowered for signal in ARTIFACT_SIGNALS)


def build_description_audit_rows(
    config: dict[str, str],
    raw_rows: list[dict[str, str]],
    cleaned_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Build row-level description QA output."""
    output = []
    for raw, cleaned in zip(raw_rows, cleaned_rows):
        changed = split_pipe_preserve(cleaned.get("frontend_description_changed_fields", ""))
        remaining = split_pipe_preserve(cleaned.get("frontend_description_remaining_artifact_fields", ""))
        before_hits = [
            field for field in DESCRIPTION_FIELDS if field in raw and has_artifact_signal(raw.get(field, ""))
        ]
        after_hits = [
            field for field in DESCRIPTION_FIELDS if field in cleaned and has_artifact_signal(cleaned.get(field, ""))
        ]
        status = "display_ready" if not after_hits else "needs_review"
        if after_hits:
            reason = "Cleaned descriptions still contain artifact-like text."
        elif changed:
            reason = "Descriptions cleaned for frontend display."
        else:
            reason = "Descriptions already passed display checks."
        output.append(
            {
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "ticker": raw.get("ticker", ""),
                "company_name": raw.get("company_name", ""),
                "description_field_count": str(sum(1 for field in DESCRIPTION_FIELDS if field in raw)),
                "changed_description_field_count": str(len(changed)),
                "artifact_hit_before": str(len(before_hits)),
                "artifact_hit_after": str(len(after_hits)),
                "remaining_artifact_fields": " | ".join(remaining),
                "description_quality_status": status,
                "description_review_reason": reason,
            }
        )
    return output


def build_summary(
    output_dir: Path,
    audit_rows: list[dict[str, str]],
    raw_membership_rows: list[dict[str, str]],
    membership_rows: list[dict[str, str]],
    primary_rows: list[dict[str, str]],
    policy_audit_rows: list[dict[str, str]],
    description_audit_rows: list[dict[str, str]],
    cleaned_product_comparable_rows: list[dict[str, str]],
    cleaned_entity_comparable_rows: list[dict[str, str]],
    final_output_paths: list[str],
) -> dict[str, Any]:
    """Build run summary and QA metrics."""
    policy_counts = Counter(row.get("frontend_display_scope", "") for row in policy_audit_rows)
    description_status_counts = Counter(row.get("description_quality_status", "") for row in description_audit_rows)
    remaining_description_rows = sum(1 for row in description_audit_rows if row.get("artifact_hit_after") not in {"", "0"})
    raw_artifact_rows = sum(1 for row in description_audit_rows if row.get("artifact_hit_before") not in {"", "0"})
    product_comp_remaining = sum(
        1
        for row in cleaned_product_comparable_rows
        if row.get("frontend_description_remaining_artifact_fields")
    )
    entity_comp_remaining = sum(
        1
        for row in cleaned_entity_comparable_rows
        if row.get("frontend_description_remaining_artifact_fields")
    )
    return {
        "run_date": date.today().isoformat(),
        "status": "generated",
        "postprocess_version": "frontend_display_policy_v2_description_cleaning_v1",
        "output_dir": str(output_dir),
        "display_policy": {
            "audit_row_count": len(audit_rows),
            "raw_active_membership_row_count": len(raw_membership_rows),
            "standard_membership_row_count": len(membership_rows),
            "primary_company_display_row_count": len(primary_rows),
            "primary_unique_company_count": len({company_display_key(row) for row in primary_rows}),
            "membership_unique_company_count": len({company_display_key(row) for row in membership_rows}),
            "policy_scope_counts": dict(sorted(policy_counts.items())),
            "display_policy_gap_count": policy_counts.get("display_policy_gap", 0),
        },
        "description_cleaning": {
            "company_rows_with_artifacts_before": raw_artifact_rows,
            "company_rows_with_artifacts_after": remaining_description_rows,
            "company_description_status_counts": dict(sorted(description_status_counts.items())),
            "product_comparable_rows_with_remaining_artifacts": product_comp_remaining,
            "entity_comparable_rows_with_remaining_artifacts": entity_comp_remaining,
        },
        "outputs": {
            "primary_company_display_csv": rel(output_dir / "frontend_primary_company_display_universe.csv"),
            "subsector_membership_display_csv": rel(output_dir / "frontend_subsector_membership_display_universe.csv"),
            "display_policy_audit_csv": rel(output_dir / "frontend_display_policy_audit.csv"),
            "description_quality_audit_csv": rel(output_dir / "frontend_description_quality_audit.csv"),
            "primary_hierarchy_json": rel(output_dir / "frontend_company_hierarchy_primary.json"),
            "membership_hierarchy_json": rel(output_dir / "frontend_company_hierarchy_membership.json"),
            "standardized_final_all_data": final_output_paths,
        },
    }


def write_readme(output_dir: Path, summary: dict[str, Any]) -> None:
    """Write a compact README for frontend teammates."""
    text = f"""# Frontend Standard Postprocess

Generated: {summary["run_date"]}

This folder is the standardized frontend handoff for the four completed
Technology Hardware subsectors.

## Display Policy

- `frontend_primary_company_display_universe.csv`: one row per searchable company.
- `frontend_subsector_membership_display_universe.csv`: one row per active company/subsector membership.
- `frontend_display_policy_audit.csv`: all audit rows with a clear display scope.

Use the primary company display file for search and company profile pages. Use
the membership file for subsector pages when a company can reasonably appear in
more than one completed subsector.

Current counts:

- Primary company display rows: {summary["display_policy"]["primary_company_display_row_count"]}
- Membership display rows: {summary["display_policy"]["standard_membership_row_count"]}
- Audit rows: {summary["display_policy"]["audit_row_count"]}
- Display policy gaps: {summary["display_policy"]["display_policy_gap_count"]}

## Description Cleaning

Cleaned files preserve raw fields as `raw_<field>` and expose display-safe text
in the original description field plus `display_<field>`.

Current company-level artifact rows:

- Before cleaning: {summary["description_cleaning"]["company_rows_with_artifacts_before"]}
- After cleaning: {summary["description_cleaning"]["company_rows_with_artifacts_after"]}

## Recommended Frontend Inputs

1. `frontend_company_hierarchy_primary.json` for company search/profile flows.
2. `frontend_company_hierarchy_membership.json` for subsector membership pages.
3. `standardized_final_all_data/` if the frontend wants flat CSV access with
   cleaned descriptions and raw evidence preserved.
"""
    (output_dir / "README_frontend_standard_postprocess.md").write_text(text, encoding="utf-8")


def normalize_key(value: str) -> str:
    """Normalize a string key."""
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def normalize_whitespace(value: Any) -> str:
    """Normalize whitespace in text values."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def parse_float(value: Any) -> float:
    """Parse a float value safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def parse_int(value: Any) -> int:
    """Parse an int value safely."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 999999


def extend_fields(base_fields: list[str], rows: list[dict[str, str]]) -> list[str]:
    """Return base fields plus generated fields in stable order."""
    fields = []
    seen = set()
    preferred_generated = (
        DISPLAY_POLICY_FIELDS
        + [
            "frontend_description_changed_fields",
            "frontend_description_remaining_artifact_fields",
            "frontend_description_quality_status",
        ]
    )
    for field in base_fields + preferred_generated:
        if field and field not in seen:
            seen.add(field)
            fields.append(field)
    for row in rows:
        for field in row:
            if field not in seen:
                seen.add(field)
                fields.append(field)
    return fields


def rel(path: Path) -> str:
    """Return a project-relative path where possible."""
    try:
        return str(path.relative_to(BASE_DIR))
    except ValueError:
        return str(path)


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows with stable fields."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON payload."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    summary = build_frontend_standard_postprocess(Path(args.output_dir))
    print("Frontend standard postprocess written.")
    print(f"primary company display rows: {summary['display_policy']['primary_company_display_row_count']}")
    print(f"membership display rows: {summary['display_policy']['standard_membership_row_count']}")
    print(f"description artifact rows before: {summary['description_cleaning']['company_rows_with_artifacts_before']}")
    print(f"description artifact rows after: {summary['description_cleaning']['company_rows_with_artifacts_after']}")
    print(f"output dir: {summary['output_dir']}")


if __name__ == "__main__":
    main()
