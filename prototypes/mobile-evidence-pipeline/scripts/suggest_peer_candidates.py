"""Suggest replacement peer companies from currently listed public-company data."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.company_profiles import resolve_profile
from scripts.config import PEER_CANDIDATE_SUGGESTIONS_PATH, PEER_SEED_REGISTRY_PATH
from scripts.public_company_filters import verify_public_company_listing
from scripts.sec_filing_loader import fetch_company_submissions, fetch_company_ticker_exchange_map
from scripts.utils_io import load_json, write_json


def suggest_peer_candidates(
    *,
    profile_name: str,
    limit: int = 20,
    refresh: bool = False,
) -> dict[str, Any]:
    """Suggest currently listed public-company peer candidates for a profile."""
    profile = resolve_profile(profile_name)
    discovery = profile.get("peer_candidate_discovery", {})
    name_keywords = {str(item).lower() for item in discovery.get("name_keywords", set())}
    seed_tickers = {str(item).upper() for item in discovery.get("seed_tickers", set())}
    target_sic_codes = {str(item) for item in discovery.get("target_sic_codes", set())}
    existing_registry = load_json(PEER_SEED_REGISTRY_PATH)
    existing_tickers = {
        str(item.get("ticker", "")).upper()
        for item in existing_registry
        if str(item.get("ticker", "")).strip()
    }

    ticker_exchange_payload = fetch_company_ticker_exchange_map(refresh=refresh)
    fields = ticker_exchange_payload.get("fields", [])
    rows = ticker_exchange_payload.get("data", [])

    candidates = []
    for row in rows:
        record = dict(zip(fields, row, strict=False))
        ticker = str(record.get("ticker", "")).strip().upper()
        name = str(record.get("name", "")).strip()
        exchange = str(record.get("exchange", "")).strip()
        if not ticker or ticker in existing_tickers:
            continue

        lowered_name = name.lower()
        keyword_hits = sorted(keyword for keyword in name_keywords if keyword in lowered_name)
        seeded = ticker in seed_tickers
        if not seeded and not keyword_hits:
            continue

        verification = verify_public_company_listing(
            {"ticker": ticker, "exchange": exchange, "company_status": "active"},
            refresh=refresh,
        )
        if not verification.get("is_current_public_company", False):
            continue

        submissions = fetch_company_submissions(verification["sec_cik"], refresh=refresh)
        sic = str(submissions.get("sic", "")).strip()
        sic_description = str(submissions.get("sicDescription", "")).strip()
        sic_match = sic in target_sic_codes if sic else False
        score = (
            5 * int(seeded)
            + 3 * int(sic_match)
            + min(len(keyword_hits), 3)
        )
        if not seeded and not sic_match and not keyword_hits:
            continue

        candidates.append(
            {
                "ticker": ticker,
                "company_name": name,
                "exchange": exchange,
                "cik": verification["sec_cik"],
                "sic_code": sic,
                "sic_description": sic_description,
                "profile_name": profile_name,
                "score": score,
                "selection_rationale": build_rationale(
                    seeded=seeded,
                    sic_match=sic_match,
                    keyword_hits=keyword_hits,
                    sic=sic,
                    sic_description=sic_description,
                ),
                "keyword_hits": keyword_hits,
                "verification": verification,
            }
        )

    candidates.sort(
        key=lambda item: (
            item["score"],
            int(bool(item["keyword_hits"])),
            item["company_name"],
        ),
        reverse=True,
    )

    output = {
        "profile_name": profile_name,
        "profile_label": profile.get("profile_label", profile_name),
        "candidate_count": min(len(candidates), limit),
        "existing_peer_tickers": sorted(existing_tickers),
        "suggestions": candidates[:limit],
    }
    write_json(PEER_CANDIDATE_SUGGESTIONS_PATH, output)
    return output


def build_rationale(
    *,
    seeded: bool,
    sic_match: bool,
    keyword_hits: list[str],
    sic: str,
    sic_description: str,
) -> list[str]:
    """Explain why a candidate was suggested."""
    rationale = []
    if seeded:
        rationale.append("Ticker was included in the profile's curated public-company seed set.")
    if sic_match:
        rationale.append(f"SEC SIC {sic} matches the profile target industries ({sic_description}).")
    if keyword_hits:
        rationale.append(
            "Company name matches profile keywords: " + ", ".join(keyword_hits) + "."
        )
    return rationale


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="Industry profile name.")
    parser.add_argument("--limit", type=int, default=20, help="Max suggestions to keep.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refresh SEC caches before generating suggestions.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output = suggest_peer_candidates(
        profile_name=args.profile,
        limit=args.limit,
        refresh=args.refresh,
    )
    print("Wrote peer candidate suggestions:")
    print("-", PEER_CANDIDATE_SUGGESTIONS_PATH)
    print("Suggestion count:", output["candidate_count"])


if __name__ == "__main__":
    main()
