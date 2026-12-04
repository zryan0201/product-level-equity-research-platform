from __future__ import annotations

from pathlib import Path


def extract_candidate_revenue_tables(filing_text_path: str | Path) -> list[dict[str, str]]:
    """Placeholder for SEC filing text/table extraction.

    The MVP does not scrape fresh filing text. It consumes our existing
    source-backed revenue sources, then leaves future text extraction behind
    this interface.
    """
    return []
