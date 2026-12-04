"""Helpers for enforcing a current public-company comparable universe."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from scripts.sec_filing_loader import (
    SEC_TICKER_EXCHANGE_MAP_URL,
    fetch_company_ticker_exchange_map,
    resolve_exchange_listing_from_ticker,
)

INVALID_PLACEHOLDER_VALUES = {
    "",
    "n/a",
    "na",
    "none",
    "null",
    "private",
    "unknown",
    "tbd",
}

EXCHANGE_ALIASES = {
    "nasdaq": "nasdaq",
    "nasdaq global select market": "nasdaq",
    "nasdaq global market": "nasdaq",
    "nasdaq capital market": "nasdaq",
    "nyse": "nyse",
    "new york stock exchange": "nyse",
    "nyse american": "nyse american",
    "nyse arca": "nyse arca",
    "cboe": "cboe",
    "cboe bzx": "cboe",
}

INELIGIBLE_STATUS_TOKENS = {
    "acquired",
    "bankrupt",
    "delisted",
    "inactive",
    "legacy",
    "merged",
    "private",
    "subsidiary",
}


def is_current_public_company(company: Mapping[str, Any]) -> bool:
    """Return True only when the record looks like a currently listed public company."""
    return not explain_public_company_ineligibility(company)


def explain_public_company_ineligibility(company: Mapping[str, Any]) -> list[str]:
    """Explain why a company should be excluded from the comparable universe."""
    reasons: list[str] = []

    ticker = _normalize_value(company.get("ticker", ""))
    exchange = _normalize_value(company.get("exchange", ""))
    status = _normalize_value(company.get("company_status", "active"))

    if ticker in INVALID_PLACEHOLDER_VALUES:
        reasons.append("missing valid ticker")
    if exchange in INVALID_PLACEHOLDER_VALUES:
        reasons.append("missing valid exchange")

    if any(token in status for token in INELIGIBLE_STATUS_TOKENS):
        reasons.append(f"ineligible company_status='{status or 'unknown'}'")

    verification = company.get("public_company_verification")
    if verification and (
        not isinstance(verification, Mapping)
        or verification.get("is_current_public_company") is not True
    ):
        previous_count = len(reasons)
        if not isinstance(verification, Mapping):
            return reasons + ["Invalid SEC public-company verification record"]
        notes = verification.get("verification_notes", [])
        if isinstance(notes, Sequence) and not isinstance(notes, str):
            for note in notes:
                cleaned_note = str(note).strip()
                if cleaned_note and cleaned_note not in reasons:
                    reasons.append(cleaned_note)
        if len(reasons) == previous_count:
            reasons.append("SEC public-company verification failed")

    return reasons


def verify_public_company_listing(
    company: Mapping[str, Any],
    *,
    refresh: bool = False,
    ticker_exchange_map: dict[str, Any] | None = None,
    snapshot_error: str = "",
) -> dict[str, Any]:
    """Verify a ticker against the SEC current ticker-exchange dataset."""
    ticker = str(company.get("ticker", "")).strip().upper()
    input_exchange = str(company.get("exchange", "")).strip()
    verification = {
        "verification_source": SEC_TICKER_EXCHANGE_MAP_URL,
        "verification_source_type": "sec_company_tickers_exchange",
        "input_ticker": ticker,
        "input_exchange": input_exchange,
        "is_current_public_company": False,
        "sec_cik": "",
        "sec_company_name": "",
        "sec_ticker": "",
        "sec_exchange": "",
        "exchange_match": False,
        "verification_notes": [],
    }

    local_reasons = _local_ineligibility_reasons(company)
    if local_reasons:
        verification["verification_notes"].extend(local_reasons)
        return verification

    if snapshot_error:
        verification["verification_notes"].append(snapshot_error)
        return verification
    try:
        sec_record = resolve_exchange_listing_from_ticker(
            ticker, refresh=refresh, ticker_exchange_map=ticker_exchange_map,
        )
    except Exception as exc:
        verification["verification_notes"].append(f"SEC ticker-exchange lookup failed: {exc}")
        return verification

    exchange_match = _exchange_matches(input_exchange, sec_record["exchange"])
    verification.update(
        {
            "is_current_public_company": exchange_match,
            "sec_cik": sec_record["cik"],
            "sec_company_name": sec_record["name"],
            "sec_ticker": sec_record["ticker"],
            "sec_exchange": sec_record["exchange"],
            "exchange_match": exchange_match,
        }
    )
    if exchange_match:
        verification["verification_notes"].append(
            "Ticker and exchange confirmed in SEC company_tickers_exchange dataset."
        )
    else:
        verification["verification_notes"].append(
            f"SEC exchange mismatch: input '{input_exchange}' vs SEC '{sec_record['exchange']}'."
        )

    return verification


def split_public_company_records(
    records: Sequence[Mapping[str, Any]],
    *,
    verify_with_sec: bool = False,
    refresh: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split company-like records into eligible and excluded lists."""
    eligible: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    snapshot = None
    snapshot_error = ""
    if verify_with_sec and any(not _local_ineligibility_reasons(record) for record in records):
        try:
            snapshot = fetch_company_ticker_exchange_map(refresh=refresh)
        except Exception as exc:
            snapshot_error = f"SEC ticker-exchange lookup failed: {exc}"

    for record in records:
        cloned = dict(record)
        if verify_with_sec:
            cloned["public_company_verification"] = verify_public_company_listing(
                cloned,
                ticker_exchange_map=snapshot,
                snapshot_error=snapshot_error,
            )
        reasons = explain_public_company_ineligibility(cloned)
        if reasons:
            excluded.append(
                {
                    "company_id": cloned.get("company_id", ""),
                    "name": cloned.get("name", ""),
                    "ticker": cloned.get("ticker", ""),
                    "exchange": cloned.get("exchange", ""),
                    "company_status": cloned.get("company_status", ""),
                    "public_company_verification": cloned.get("public_company_verification", {}),
                    "exclusion_reasons": reasons,
                }
            )
        else:
            eligible.append(cloned)

    return eligible, excluded


def _local_ineligibility_reasons(company: Mapping[str, Any]) -> list[str]:
    reasons: list[str] = []
    ticker = _normalize_value(company.get("ticker", ""))
    exchange = _normalize_value(company.get("exchange", ""))
    status = _normalize_value(company.get("company_status", "active"))

    if ticker in INVALID_PLACEHOLDER_VALUES:
        reasons.append("missing valid ticker")
    if exchange in INVALID_PLACEHOLDER_VALUES:
        reasons.append("missing valid exchange")
    if any(token in status for token in INELIGIBLE_STATUS_TOKENS):
        reasons.append(f"ineligible company_status='{status or 'unknown'}'")
    return reasons


def _exchange_matches(input_exchange: str, sec_exchange: str) -> bool:
    return _normalize_exchange(input_exchange) == _normalize_exchange(sec_exchange)


def _normalize_exchange(value: str) -> str:
    normalized = _normalize_value(value).replace(".", "")
    return EXCHANGE_ALIASES.get(normalized, normalized)


def _normalize_value(value: Any) -> str:
    return " ".join(str(value).split()).strip().lower()


__all__ = [
    "explain_public_company_ineligibility",
    "is_current_public_company",
    "split_public_company_records",
    "verify_public_company_listing",
]
