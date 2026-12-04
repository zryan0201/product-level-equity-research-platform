from __future__ import annotations

from typing import Any


def extract_revenue_facts(companyfacts: dict[str, Any], revenue_concepts: list[str]) -> list[dict[str, Any]]:
    """Extract configured revenue concepts from SEC companyfacts JSON.

    This is a first-pass helper for future expansion. The current MVP builds
    anchors from existing manual/source-backed revenue tables.
    """
    facts = companyfacts.get("facts", {}).get("us-gaap", {})
    rows = []
    for concept in revenue_concepts:
        concept_payload = facts.get(concept, {})
        for unit, items in concept_payload.get("units", {}).items():
            for item in items:
                rows.append(
                    {
                        "xbrl_concept": concept,
                        "unit": unit,
                        "period_end": item.get("end", ""),
                        "fiscal_year": item.get("fy", ""),
                        "fiscal_period": item.get("fp", ""),
                        "value": item.get("val", ""),
                        "form": item.get("form", ""),
                        "filed_date": item.get("filed", ""),
                    }
                )
    return rows
