"""Keep source-backed segments separate from a verified company revenue mix."""

from collections import defaultdict
from datetime import date
from math import isfinite


_METHODS = {"disclosed", "reported", "derived"}
_USD_TOTAL_SOURCES = {
    "reported_quarter",
    "reported_sec_companyconcept_agent_USD",
    "corrected_sec_companyconcept",
    "derived_q4_from_annual_less_q1_q3",
}


def _displayable(name: str) -> bool:
    return not any(marker in name.casefold() for marker in ("elimin", "intersegment", "reconcil"))


def market_periods(db, ticker: str) -> tuple[list[dict], list[dict]]:
    """Return usable quarters and explicit reasons for holding other quarters."""
    totals = {
        row["period_end"]: row["revenue"] / 1e6
        for row in db.execute(
            "SELECT period_end, revenue, source_status FROM revenue_quarterly WHERE ticker = ?",
            (ticker,),
        )
        if row["source_status"] in _USD_TOTAL_SOURCES
        and row["revenue"] is not None and isfinite(row["revenue"]) and row["revenue"] > 0
    }
    groups = defaultdict(list)
    excluded = []
    for record in db.execute(
        """SELECT segment_name, period_end, revenue_usd_m, method, source_accession, currency,
                  revenue_native_m, fx_rate
           FROM segment_market_revenue WHERE ticker = ?""",
        (ticker,),
    ):
        row = dict(record)
        groups[row["period_end"] or ""].append(row)

    periods = []
    for end, rows in sorted(groups.items(), reverse=True):
        reason = None
        try:
            end_date = date.fromisoformat(end)
            if end_date.isoformat() != end:
                raise ValueError("expected calendar date")
        except ValueError:
            excluded.append({"period_end": end or None, "reason": "invalid_period"})
            continue
        currencies = {r["currency"] for r in rows}
        if len(currencies) != 1 or not next(iter(currencies)):
            reason = "mixed_or_missing_currency"
        elif any(
            not r["segment_name"] or not r["source_accession"] or r["method"] not in _METHODS
            or r["revenue_usd_m"] is None or not isfinite(r["revenue_usd_m"])
            for r in rows
        ):
            reason = "incomplete_segment_evidence"
        if reason:
            excluded.append({"period_end": end, "reason": reason})
            continue

        currency = next(iter(currencies))
        total = totals.get(end) if currency == "USD" else None
        reported_sum = sum(r["revenue_usd_m"] for r in rows)
        if total is not None and abs(reported_sum - total) / total > 0.02:
            excluded.append({"period_end": end, "reason": "does_not_reconcile_to_company_total"})
            continue

        display_rows = [r for r in rows if _displayable(r["segment_name"])]
        if not display_rows or any(r["revenue_usd_m"] < 0 for r in display_rows):
            excluded.append({"period_end": end, "reason": "unusable_display_segments"})
            continue
        display_sum = sum(r["revenue_usd_m"] for r in display_rows)
        # Even a reconciled filing may include adjustments not shown as segments.
        company_total = total if total is not None and abs(display_sum - total) / total <= 0.02 else None
        periods.append({
            "end": end_date, "rows": display_rows, "currency": currency, "company_total": company_total,
        })
    return periods, excluded


def market_breakdown(periods: list[dict]) -> tuple[list[dict], dict]:
    """Combine four comparable consecutive quarters, or show a single usable period."""
    candidates = [p for p in periods if len(p["rows"]) >= 2]
    if not candidates:
        return [], {}
    selected = candidates[:4]
    latest = selected[0]
    names = {row["segment_name"] for row in latest["rows"]}
    if (
        len(selected) != 4
        or any(not 70 <= (a["end"] - b["end"]).days <= 110 for a, b in zip(selected, selected[1:]))
        or any(
            p["currency"] != latest["currency"] or {row["segment_name"] for row in p["rows"]} != names
            for p in selected
        )
    ):
        selected = [latest]

    amounts = defaultdict(float)
    for period in selected:
        for row in period["rows"]:
            amounts[row["segment_name"]] += row["revenue_usd_m"]
    listed_total = sum(amounts.values())
    if listed_total <= 0:
        return [], {}
    totals = [period["company_total"] for period in selected]
    denominator = sum(totals) if all(total is not None for total in totals) else None
    metadata = {
        "basis": "ttm" if len(selected) == 4 else "latest_quarter",
        "currency": latest["currency"],
        "period_end": latest["end"].isoformat(),
        "share_basis": "company_total" if denominator is not None else "listed_segments_only",
    }
    return [
        {
            "id": -i, "listing_id": None, "name": name, "revenue_text": None,
            "revenue_usd_millions": round(amount, 1), "products": None,
            "confidence": (
                "sec_reconciled" if denominator is not None else "sec_segment_scope_only"
            ),
            "percent": round(100 * amount / denominator, 1) if denominator is not None else None,
            "share_of_disclosed_pct": round(100 * amount / listed_total, 1),
        }
        for i, (name, amount) in enumerate(sorted(amounts.items(), key=lambda row: (-row[1], row[0])), 1)
    ], metadata
