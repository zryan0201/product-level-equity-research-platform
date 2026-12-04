from __future__ import annotations

import itertools
import math
import re
from typing import Any

import numpy as np
import pandas as pd

from .product_truth_adapter import normalize_text


SOURCE_RANK_ORDER = {
    "A_sec_reported_quarter": 0,
    "A_sec_derived_q4_from_annual": 1,
    "B_company_8k_earnings_release": 2,
    "C_company_ir_supplement": 3,
    "D_third_party_fallback": 4,
    "": 5,
}


def _numeric(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _percent(value: Any) -> float | None:
    match = re.search(r"[-+]?\d+(?:\.\d+)?", str(value or ""))
    return float(match.group(0)) if match else None


def parse_money_strict(
    value: Any,
    total_revenue: float | None = None,
    reported_percent: float | None = None,
) -> tuple[float | None, str, str]:
    """Parse an amount in USD units; ambiguous unitless values require a total anchor."""
    raw = str(value or "").strip()
    lowered = raw.lower()
    if not raw or any(term in lowered for term in ("not applicable", "not disclosed", "not separately")):
        return None, "", "missing_or_not_disclosed"
    match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", raw)
    if not match:
        return None, "", "no_numeric_token"
    number = float(match.group(0).replace(",", ""))
    if "billion" in lowered:
        return number * 1_000_000_000, "USD", "explicit_billion"
    if "million" in lowered:
        return number * 1_000_000, "USD", "explicit_million"
    if "thousand" in lowered:
        return number * 1_000, "USD", "explicit_thousand"

    if total_revenue is None or total_revenue <= 0:
        return None, "", "ambiguous_unit_without_total_anchor"

    candidates = []
    for scale, label in ((1.0, "units"), (1_000.0, "thousands"), (1_000_000.0, "millions"), (1_000_000_000.0, "billions")):
        amount = number * scale
        ratio = amount / total_revenue
        if 0.0001 <= ratio <= 1.05:
            target = reported_percent / 100.0 if reported_percent is not None else None
            distance = abs(ratio - target) if target is not None else -ratio
            candidates.append((distance, -scale, amount, label))
    if not candidates:
        return None, "", "no_scale_reconciles_to_total"
    _, _, amount, label = min(candidates)
    return amount, "USD", f"scale_inferred_from_total:{label}"


def deduplicate_company_quarter_panel(quarterly_total: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = quarterly_total.copy()
    frame["ticker"] = frame["ticker"].fillna("").astype(str)
    frame["period_end"] = pd.to_datetime(frame["period_end"], errors="coerce")
    frame["total_value"] = pd.to_numeric(
        frame.get("panel_revenue_total", frame.get("revenue_total")), errors="coerce"
    )
    frame["_status_rank"] = frame.get("panel_value_status", "").map(
        {"source_backed": 0, "imputed": 1, "missing": 3}
    ).fillna(2)
    frame["_source_rank"] = frame.get("strict_source_rank", "").fillna("").map(SOURCE_RANK_ORDER).fillna(5)
    frame = frame.sort_values(
        ["ticker", "period_end", "_status_rank", "_source_rank", "filed_date"],
        ascending=[True, True, True, True, False],
        kind="stable",
    )

    dedup_rows: list[dict[str, Any]] = []
    conflict_rows: list[dict[str, Any]] = []
    for (ticker, period_end), group in frame.groupby(["ticker", "period_end"], dropna=False, sort=True):
        numeric = group["total_value"].dropna()
        conflict = False
        relative_spread = 0.0
        if len(numeric) > 1 and numeric.max() > 0:
            relative_spread = float((numeric.max() - numeric.min()) / numeric.max())
            conflict = relative_spread > 0.01
        chosen = group.iloc[0].to_dict()
        chosen["duplicate_source_row_count"] = len(group)
        chosen["duplicate_value_conflict"] = "yes" if conflict else "no"
        chosen["duplicate_relative_spread"] = relative_spread
        dedup_rows.append(chosen)
        if conflict:
            conflict_rows.append(
                {
                    "ticker": ticker,
                    "period_end": period_end.date().isoformat() if pd.notna(period_end) else "",
                    "duplicate_source_row_count": len(group),
                    "min_value": float(numeric.min()),
                    "max_value": float(numeric.max()),
                    "relative_spread": relative_spread,
                    "audit_status": "fail_duplicate_value_conflict",
                }
            )

    return pd.DataFrame(dedup_rows), pd.DataFrame(conflict_rows)


def build_company_total_rolling_ttm_anchors(quarterly_total: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    dedup, conflict_frame = deduplicate_company_quarter_panel(quarterly_total)
    conflict_rows = conflict_frame.to_dict("records")
    anchors: list[dict[str, Any]] = []
    for ticker, group in dedup.groupby("ticker", sort=True):
        usable = group[group["total_value"].notna() & group["period_end"].notna()].sort_values("period_end")
        if len(usable) < 4:
            continue
        for end_index in range(3, len(usable)):
            window = usable.iloc[end_index - 3 : end_index + 1].copy()
            dates = window["period_end"].tolist()
            gaps = [(dates[index] - dates[index - 1]).days for index in range(1, len(dates))]
            contiguous = all(65 <= gap <= 125 for gap in gaps) and 250 <= (dates[-1] - dates[0]).days <= 390
            if not contiguous or window["duplicate_value_conflict"].eq("yes").any():
                continue
            source_backed = int(window.get("panel_value_status", "").eq("source_backed").sum())
            third_party = int(window.get("strict_source_rank", "").eq("D_third_party_fallback").sum())
            total = float(window["total_value"].sum())
            if total <= 0:
                continue
            if source_backed == 4 and third_party == 0:
                quality = "high"
                source_rank = "A_sec_four_quarter_sum"
            elif source_backed >= 3 and third_party <= 1:
                quality = "medium"
                source_rank = "B_mostly_official_four_quarter_sum"
            else:
                quality = "low"
                source_rank = "D_contains_fallback_or_imputation"
            urls = [str(value).strip() for value in window.get("source_url", pd.Series(dtype=str)).fillna("") if str(value).strip()]
            anchors.append(
                {
                    "ticker": ticker,
                    "company_name": window.iloc[-1].get("company_name", ""),
                    "period_type": "TTM",
                    "period_start": dates[0].date().isoformat(),
                    "period_end": dates[-1].date().isoformat(),
                    "currency": "USD",
                    "total_revenue": total,
                    "source_rank": source_rank,
                    "source_quality": quality,
                    "source_backed_quarter_count": source_backed,
                    "third_party_quarter_count": third_party,
                    "source_urls": " | ".join(dict.fromkeys(urls)),
                    "construction_method": "sum_four_contiguous_quarters_after_ticker_period_dedup",
                }
            )
    return pd.DataFrame(anchors), pd.DataFrame(conflict_rows)


def build_company_total_ttm_anchors(quarterly_total: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rolling, conflicts = build_company_total_rolling_ttm_anchors(quarterly_total)
    if rolling.empty:
        return rolling, conflicts
    latest = rolling.sort_values(["ticker", "period_end"], kind="stable").drop_duplicates("ticker", keep="last")
    latest = latest.copy()
    latest["construction_method"] = "latest_" + latest["construction_method"].astype(str)
    return latest.reset_index(drop=True), conflicts


def _sec_source_url(row: dict[str, Any]) -> str:
    cik = re.sub(r"\D", "", str(row.get("sec_cik", "")))
    source_id = str(row.get("annual_filing_source_id", ""))
    accession_match = re.search(r"(\d{18})$", source_id)
    if cik and accession_match:
        return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_match.group(1)}/"
    urls = re.findall(r"https?://[^|\s]+", str(row.get("manual_source_urls", "")))
    return urls[0] if urls else ""


def build_strict_revenue_lane_anchors(
    revenue_lanes: pd.DataFrame,
    company_totals: pd.DataFrame,
    company_total_history: pd.DataFrame | None = None,
) -> pd.DataFrame:
    totals = company_totals.set_index("ticker").to_dict("index") if not company_totals.empty else {}
    history_by_ticker: dict[str, pd.DataFrame] = {}
    if company_total_history is not None and not company_total_history.empty:
        history = company_total_history.copy()
        history["_period_end"] = pd.to_datetime(history["period_end"], errors="coerce")
        history_by_ticker = {ticker: group.sort_values("_period_end") for ticker, group in history.groupby("ticker")}
    rows: list[dict[str, Any]] = []
    for lane in revenue_lanes.to_dict("records"):
        ticker = str(lane.get("ticker", ""))
        total_row: dict[str, Any] = {}
        total_alignment_method = "no_period_aligned_company_total"
        filing_date = pd.to_datetime(lane.get("annual_filing_date", ""), errors="coerce")
        history_rows = history_by_ticker.get(ticker)
        if history_rows is not None and not history_rows.empty and pd.notna(filing_date):
            eligible_history = history_rows[history_rows["_period_end"].le(filing_date)]
            if not eligible_history.empty:
                candidate = eligible_history.iloc[-1]
                distance_days = int((filing_date - candidate["_period_end"]).days)
                if 0 <= distance_days <= 180:
                    total_row = candidate.to_dict()
                    total_alignment_method = f"rolling_ttm_aligned_to_annual_filing_date:{distance_days}d"
        total = _numeric(total_row.get("total_revenue"))
        reported_pct = _percent(lane.get("lane_percent_raw"))
        amount, currency, parse_method = parse_money_strict(lane.get("lane_revenue_raw"), total, reported_pct)
        calculated_pct = amount / total * 100.0 if amount is not None and total else None
        mismatch = (
            reported_pct is not None
            and calculated_pct is not None
            and abs(reported_pct - calculated_pct) > 5.0
        )
        evidence_path = str(lane.get("lane_evidence_paths", ""))
        source_url = _sec_source_url(lane)
        if "data/raw/sec/filings" in evidence_path or source_url.startswith("https://www.sec.gov/Archives/"):
            source_rank = "A_company_filing_revenue_lane"
        elif source_url:
            source_rank = "B_company_ir_revenue_lane"
        else:
            source_rank = "C_manual_source_without_direct_url"
        rows.append(
            {
                **lane,
                "period_type": total_row.get("period_type", "latest_reported_annual_context"),
                "period_start": total_row.get("period_start", ""),
                "period_end": total_row.get("period_end", lane.get("annual_filing_date", "")),
                "currency": currency or "USD",
                "company_total_revenue": total if total is not None else "",
                "company_total_alignment_method": total_alignment_method,
                "lane_revenue_amount": amount if amount is not None else "",
                "reported_lane_percent": reported_pct if reported_pct is not None else "",
                "calculated_lane_percent": calculated_pct if calculated_pct is not None else "",
                "amount_parse_method": parse_method,
                "percent_reconciliation_status": "fail_percent_mismatch" if mismatch else "pass_or_not_testable",
                "numeric_source_rank": source_rank,
                "numeric_source_url": source_url,
                "anchor_selected_for_allocation": "no",
                "anchor_selection_reason": "not_evaluated",
            }
        )
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame

    for ticker, indexes in frame.groupby("ticker").groups.items():
        group = frame.loc[indexes]
        numeric = group[
            pd.to_numeric(group["lane_revenue_amount"], errors="coerce").notna()
            & group["numeric_source_url"].fillna("").astype(str).str.startswith("https://")
        ].copy()
        if numeric.empty:
            frame.loc[indexes, "anchor_selection_reason"] = "no_strict_numeric_lane_anchor"
            continue
        total = _numeric(numeric.iloc[0].get("company_total_revenue"))
        selected_indexes: set[int] = set()
        selection_reason = ""
        if total and total > 0:
            candidates: list[tuple[float, int, tuple[int, ...]]] = []
            for size in range(1, min(3, len(numeric)) + 1):
                for subset in itertools.combinations(numeric.index.tolist(), size):
                    amount = sum(float(frame.at[index, "lane_revenue_amount"]) for index in subset)
                    coverage = amount / total
                    if 0 < coverage <= 1.05:
                        candidates.append((coverage, size, subset))
            if candidates:
                coverage, _, subset = max(candidates, key=lambda item: (item[0], item[1]))
                selected_indexes = set(subset)
                selection_reason = f"coherent_subset_maximizes_non_overlapping_total_coverage:{coverage:.4f}"
        else:
            reported = pd.to_numeric(numeric["reported_lane_percent"], errors="coerce")
            if reported.notna().all() and 0 < reported.sum() <= 105:
                selected_indexes = set(numeric.index.tolist())
                selection_reason = "no_total_anchor_reported_percent_partition_within_105pct"
            elif len(numeric) == 1:
                selected_indexes = {int(numeric.index[0])}
                selection_reason = "single_strict_numeric_lane_anchor"

        if selected_indexes:
            frame.loc[list(selected_indexes), "anchor_selected_for_allocation"] = "yes"
            frame.loc[list(selected_indexes), "anchor_selection_reason"] = selection_reason
            excluded = set(indexes) - selected_indexes
            if excluded:
                frame.loc[list(excluded), "anchor_selection_reason"] = "excluded_as_overlapping_or_weaker_partition"
        else:
            frame.loc[indexes, "anchor_selection_reason"] = "no_coherent_non_overlapping_partition"
    return frame


def apply_allocation_coverage_policy(mappings: pd.DataFrame, policy: pd.DataFrame) -> pd.DataFrame:
    """Keep directional scenario assumptions independent of catalog discovery counts."""
    result = mappings.copy()
    if policy.empty:
        lookup = {}
    else:
        if policy["ticker"].duplicated().any():
            raise ValueError("Allocation coverage policy must contain one row per ticker")
        lookup = policy.set_index("ticker").to_dict("index")
    result["allocation_coverage_status"] = [lookup.get(str(ticker), {}).get("allocation_coverage_status", "unassessed") for ticker in result["ticker"]]
    result["allocation_policy_origin"] = [lookup.get(str(ticker), {}).get("assumption_origin", "no_explicit_allocation_assumption") for ticker in result["ticker"]]
    return result


def _coverage_fractions(status: str, mapped_product_count: int) -> tuple[float, float, float]:
    if status == "saturated_baseline":
        return 0.70, 0.90, 1.00
    if status == "partial_specific_product_coverage":
        mid = min(0.65, 0.25 + 0.05 * mapped_product_count)
        return max(0.10, mid * 0.50), mid, min(0.85, mid + 0.25)
    return 0.0, 0.0, 0.0


def _confidence(score: float) -> str:
    if score >= 0.80:
        return "high"
    if score >= 0.60:
        return "medium"
    if score >= 0.40:
        return "low"
    return "needs_more_research"


def build_constrained_product_revenue_estimates(
    product_mappings: pd.DataFrame,
    lane_anchors: pd.DataFrame,
    company_totals: pd.DataFrame,
    external_market_data: pd.DataFrame | None = None,
    direct_product_evidence: pd.DataFrame | None = None,
) -> pd.DataFrame:
    anchor_lookup = {
        (str(row["ticker"]), int(row["lane_rank"])): row
        for row in lane_anchors.to_dict("records")
        if str(row.get("anchor_selected_for_allocation", "")) == "yes"
        and _numeric(row.get("lane_revenue_amount")) is not None
    }
    total_lookup = company_totals.set_index("ticker").to_dict("index") if not company_totals.empty else {}
    external_by_ticker = (
        {ticker: group.to_dict("records") for ticker, group in external_market_data.groupby("ticker")}
        if external_market_data is not None and not external_market_data.empty
        else {}
    )
    direct_by_product = (
        direct_product_evidence.sort_values(["verified_product_id", "period_end"], kind="stable")
        .drop_duplicates("verified_product_id", keep="last")
        .set_index("verified_product_id")
        .to_dict("index")
        if direct_product_evidence is not None and not direct_product_evidence.empty
        else {}
    )
    accepted = product_mappings[product_mappings["automation_decision"].isin(
        [
            "auto_accepted_direct",
            "auto_accepted_high_confidence",
            "auto_accepted_constrained",
            "auto_accepted_llm_guarded",
            "auto_accepted_llm_dual_pass_guarded",
        ]
    )].copy()
    accepted["_lane_rank"] = pd.to_numeric(accepted["mapped_revenue_lane_rank"], errors="coerce")
    accepted_groups = {
        (ticker, int(rank)): group
        for (ticker, rank), group in accepted.dropna(subset=["_lane_rank"]).groupby(["ticker", "_lane_rank"])
    }
    rows: list[dict[str, Any]] = []

    for product in product_mappings.to_dict("records"):
        rank = _numeric(product.get("mapped_revenue_lane_rank"))
        anchor = anchor_lookup.get((str(product.get("ticker", "")), int(rank))) if rank is not None else None
        accepted_decision = str(product.get("automation_decision", "")).startswith("auto_accepted")
        amount = _numeric(anchor.get("lane_revenue_amount")) if anchor else None
        direct_evidence = direct_by_product.get(str(product.get("verified_product_id", "")))
        direct_amount = _numeric(direct_evidence.get("direct_product_revenue")) if direct_evidence else None
        external_match = None
        product_names = {
            normalize_text(product.get("product_name")),
            normalize_text(product.get("product_family")),
            normalize_text(product.get("mapped_revenue_lane_name")),
        }
        for candidate in external_by_ticker.get(str(product.get("ticker", "")), []):
            candidate_name = normalize_text(
                candidate.get("product_name")
                or candidate.get("product_family")
                or candidate.get("product_category")
            )
            source_url = str(candidate.get("evidence_url") or candidate.get("source_url") or "")
            if candidate_name and candidate_name in product_names and source_url.startswith("https://"):
                external_match = candidate
                break

        market_size = _numeric(external_match.get("market_size")) if external_match else None
        market_share = _numeric(external_match.get("market_share")) if external_match else None
        shipment_units = _numeric(external_match.get("shipment_units")) if external_match else None
        asp = _numeric(external_match.get("asp")) if external_match else None
        if market_size is not None and market_share is not None:
            share = market_share / 100.0 if market_share > 1.0 else market_share
            external_mid = market_size * share
            external_method = "market_share_x_market_size"
            external_low = external_mid * 0.85
            external_high = external_mid * 1.15
        elif shipment_units is not None and asp is not None:
            external_mid = shipment_units * asp
            external_method = "unit_x_asp"
            external_low = external_mid * 0.80
            external_high = external_mid * 1.20
        else:
            external_mid = external_low = external_high = None
            external_method = ""
        external_conflict = amount is not None and external_mid is not None and external_mid > amount * 1.05

        if direct_evidence and direct_amount is not None:
            low = mid = high = direct_amount
            method = "direct_reported_product_revenue"
            direct_or_estimated = "direct"
            confidence_score = 0.98
            allocation_assumption = "Official Inline XBRL ProductOrServiceAxis member exactly matches the verified product."
            numeric_role = "reported_product_revenue"
            precision_tier = "direct_reported_inline_xbrl"
            safe_for_core = "yes"
            disclosure_status = "directly_reported_product_revenue"
            numeric_source_url_override = str(direct_evidence.get("numeric_source_url", ""))
            numeric_source_rank_override = str(direct_evidence.get("numeric_source_rank", ""))
            numeric_source_evidence_path_override = str(direct_evidence.get("numeric_source_evidence_path", ""))
            reconciliation_scope = "independent_product_anchor"
        elif external_mid is not None and not external_conflict:
            low, mid, high = external_low, external_mid, external_high
            if amount is not None:
                low, mid, high = min(low, amount), min(mid, amount), min(high, amount)
            method = external_method
            direct_or_estimated = "estimated"
            confidence_score = 0.68
            allocation_assumption = "Estimate uses an independently sourced numeric market or volume anchor and is capped by any available revenue lane."
            numeric_role = "modelled_product_revenue"
            precision_tier = "modelled_numeric_anchor"
            safe_for_core = "yes"
            disclosure_status = "estimated_from_external_numeric_evidence"
            numeric_source_url_override = str(external_match.get("evidence_url") or external_match.get("source_url") or "")
            numeric_source_rank_override = "B_external_numeric_evidence"
            numeric_source_evidence_path_override = ""
            reconciliation_scope = "independent_product_anchor"
        elif anchor and accepted_decision and amount is not None:
            group = accepted_groups.get((str(product["ticker"]), int(rank)), pd.DataFrame([product]))
            mapped_count = max(1, len(group))
            coverage_status = str(product.get("allocation_coverage_status", "unassessed"))
            low_fraction, mid_fraction, high_fraction = _coverage_fractions(coverage_status, mapped_count)
            exact_product_anchor = normalize_text(product.get("product_name")) == normalize_text(anchor.get("lane_name"))
            if exact_product_anchor:
                low = mid = high = amount
                method = "direct_reported_product_revenue"
                direct_or_estimated = "direct"
                confidence_score = 0.95
                allocation_assumption = "Official revenue lane exactly matches the verified product name."
                numeric_role = "reported_product_revenue"
                precision_tier = "direct_reported"
                safe_for_core = "yes"
                disclosure_status = "directly_reported_product_revenue"
            elif mid_fraction > 0:
                mid_weight = 1.0 / mapped_count
                low_weight = 0.50 / mapped_count
                high_weight = min(1.0, 2.0 / mapped_count)
                low = amount * low_fraction * low_weight
                mid = amount * mid_fraction * mid_weight
                high = min(amount, amount * high_fraction * high_weight)
                method = "official_lane_constrained_equal_weight_with_residual"
                direct_or_estimated = "estimated"
                confidence_score = 0.42 if coverage_status == "saturated_baseline" else 0.32
                allocation_assumption = (
                    "No product-level revenue share is disclosed. Equal weights are used only for the mid-case among "
                    "verified mapped products; wide bounds and an unallocated residual preserve uncertainty. "
                    "The coverage budget is an explicit scenario assumption, not an inferred revenue share from catalog size."
                )
                numeric_role = "constrained_allocation_scenario"
                precision_tier = "directional_scenario_only"
                safe_for_core = "no"
                disclosure_status = "product_share_not_disclosed"
            else:
                low = mid = high = None
                method = "official_product_text_without_catalog_coverage"
                direct_or_estimated = "not_estimated"
                confidence_score = 0.25
                allocation_assumption = "No explicit coverage-budget assumption exists for a numeric allocation scenario."
                numeric_role = "not_numeric"
                precision_tier = "no_product_revenue_estimate"
                safe_for_core = "no"
                disclosure_status = "product_share_not_disclosed"
            numeric_source_url_override = ""
            numeric_source_rank_override = ""
            numeric_source_evidence_path_override = ""
            reconciliation_scope = "selected_revenue_lane" if mid is not None else "none"
        else:
            low = mid = high = None
            method = (
                "official_product_text_with_unresolved_lane_mapping"
                if product.get("human_review_required") == "yes"
                else "official_product_text_without_strict_numeric_anchor"
            )
            direct_or_estimated = "not_estimated"
            confidence_score = 0.25
            allocation_assumption = "Text evidence is retained, but no numeric estimate is created without a strict anchor."
            numeric_role = "not_numeric"
            precision_tier = "no_product_revenue_estimate"
            safe_for_core = "no"
            disclosure_status = "product_share_not_disclosed_or_no_strict_anchor"
            numeric_source_url_override = ""
            numeric_source_rank_override = ""
            numeric_source_evidence_path_override = ""
            reconciliation_scope = "none"

        total = _numeric(direct_evidence.get("company_total_revenue")) if direct_evidence else None
        if total is None:
            total = (
                _numeric(anchor.get("company_total_revenue"))
                if anchor
                else _numeric(total_lookup.get(str(product.get("ticker", "")), {}).get("total_revenue"))
            )
        period_type = direct_evidence.get("period_type", "") if direct_evidence else ""
        period_end = direct_evidence.get("period_end", "") if direct_evidence else ""
        if not period_type:
            period_type = anchor.get("period_type", "") if anchor else "TTM"
        if not period_end:
            period_end = anchor.get("period_end", "") if anchor else total_lookup.get(str(product.get("ticker", "")), {}).get("period_end", "")
        rows.append(
            {
                "estimate_id": f"{product.get('verified_product_id', '')}:TTM",
                **{key: product.get(key, "") for key in [
                    "verified_product_id", "ticker", "company_name", "canonical_company_id",
                    "canonical_subsector_code", "canonical_subsector_label", "product_name", "product_family",
                    "entity_type", "product_description", "product_source_url", "product_verification_status",
                    "product_coverage_status", "mapped_revenue_lane_rank", "mapped_revenue_lane_name",
                    "allocation_coverage_status", "allocation_policy_origin",
                    "mapping_score", "mapping_method", "mapping_confidence_label", "automation_decision",
                    "human_review_required", "review_priority_score",
                ]},
                "period_type": period_type,
                "period_end": period_end,
                "currency": "USD",
                "company_total_revenue": total if total is not None else "",
                "reported_lane_revenue": amount if amount is not None else "",
                "estimated_product_revenue_low": low if low is not None else "",
                "estimated_product_revenue_mid": mid if mid is not None else "",
                "estimated_product_revenue_high": high if high is not None else "",
                "estimated_product_revenue_percent_mid": mid / total * 100.0 if mid is not None and total else "",
                "method": method,
                "direct_or_estimated": direct_or_estimated,
                "numeric_source_rank": numeric_source_rank_override or (anchor.get("numeric_source_rank", "") if anchor else ""),
                "numeric_source_url": numeric_source_url_override or (anchor.get("numeric_source_url", "") if anchor else ""),
                "numeric_source_evidence_path": numeric_source_evidence_path_override or (anchor.get("lane_evidence_paths", "") if anchor else ""),
                "allocation_assumption": allocation_assumption,
                "confidence_score": round(min(1.0, confidence_score), 4),
                "confidence_label": _confidence(confidence_score),
                "numeric_role": numeric_role,
                "estimate_precision_tier": precision_tier,
                "safe_for_core_product_revenue_display": safe_for_core,
                "revenue_disclosure_status": disclosure_status,
                "reconciliation_scope": reconciliation_scope,
                "direct_product_match_score": direct_evidence.get("direct_product_match_score", "") if direct_evidence else "",
                "direct_product_xbrl_axis": direct_evidence.get("xbrl_axis", "") if direct_evidence else "",
                "direct_product_xbrl_member": direct_evidence.get("xbrl_member", "") if direct_evidence else "",
                "validation_status": "pending",
                "validation_notes": "",
                "row_type": "verified_specific_product",
            }
        )

    estimate_frame = pd.DataFrame(rows)
    residual_rows: list[dict[str, Any]] = []
    for (ticker, rank), anchor in anchor_lookup.items():
        amount = float(anchor["lane_revenue_amount"])
        matched = estimate_frame[
            estimate_frame["ticker"].eq(ticker)
            & pd.to_numeric(estimate_frame["mapped_revenue_lane_rank"], errors="coerce").eq(rank)
            & estimate_frame["reconciliation_scope"].eq("selected_revenue_lane")
        ]
        numeric_mid = pd.to_numeric(matched["estimated_product_revenue_mid"], errors="coerce").fillna(0.0)
        numeric_low = pd.to_numeric(matched["estimated_product_revenue_low"], errors="coerce").fillna(0.0)
        numeric_high = pd.to_numeric(matched["estimated_product_revenue_high"], errors="coerce").fillna(0.0)
        residual_mid = max(0.0, amount - float(numeric_mid.sum()))
        residual_low = max(0.0, amount - float(numeric_high.sum()))
        residual_high = max(0.0, amount - float(numeric_low.sum()))
        total = _numeric(anchor.get("company_total_revenue"))
        residual_rows.append(
            {
                "estimate_id": f"{ticker}:lane:{rank}:unallocated:TTM",
                "verified_product_id": "",
                "ticker": ticker,
                "company_name": anchor.get("company_name", ""),
                "canonical_company_id": anchor.get("canonical_company_id", ""),
                "canonical_subsector_code": anchor.get("canonical_subsector_code", ""),
                "canonical_subsector_label": anchor.get("canonical_subsector_label", ""),
                "product_name": "Unallocated verified-product residual",
                "product_family": "Unallocated / products not yet verified",
                "entity_type": "reconciliation_residual",
                "product_description": "Revenue retained at the official lane because verified product coverage or product revenue weights are incomplete.",
                "product_source_url": "",
                "product_verification_status": "mathematical_residual_not_a_product_claim",
                "product_coverage_status": "",
                "mapped_revenue_lane_rank": rank,
                "mapped_revenue_lane_name": anchor.get("lane_name", ""),
                "mapping_score": "",
                "mapping_method": "reconciliation_residual",
                "mapping_confidence_label": "high",
                "automation_decision": "auto_generated_reconciliation_residual",
                "human_review_required": "no",
                "review_priority_score": "",
                "period_type": anchor.get("period_type", ""),
                "period_end": anchor.get("period_end", ""),
                "currency": "USD",
                "company_total_revenue": total if total is not None else "",
                "reported_lane_revenue": amount,
                "estimated_product_revenue_low": residual_low,
                "estimated_product_revenue_mid": residual_mid,
                "estimated_product_revenue_high": residual_high,
                "estimated_product_revenue_percent_mid": residual_mid / total * 100.0 if total else "",
                "method": "unallocated_revenue_residual",
                "direct_or_estimated": "reconciliation",
                "numeric_source_rank": anchor.get("numeric_source_rank", ""),
                "numeric_source_url": anchor.get("numeric_source_url", ""),
                "numeric_source_evidence_path": anchor.get("lane_evidence_paths", ""),
                "allocation_assumption": "Residual makes the lane mid-case reconcile exactly without inventing product shares.",
                "confidence_score": 0.80,
                "confidence_label": "high",
                "numeric_role": "reconciliation_residual",
                "estimate_precision_tier": "mathematical_reconciliation",
                "safe_for_core_product_revenue_display": "no",
                "revenue_disclosure_status": "unallocated_official_lane_revenue",
                "reconciliation_scope": "selected_revenue_lane",
                "direct_product_match_score": "",
                "direct_product_xbrl_axis": "",
                "direct_product_xbrl_member": "",
                "validation_status": "pending",
                "validation_notes": "",
                "row_type": "unallocated_revenue_residual",
            }
        )
    if residual_rows:
        estimate_frame = pd.concat([estimate_frame, pd.DataFrame(residual_rows)], ignore_index=True, sort=False)
    return estimate_frame.sort_values(
        ["ticker", "mapped_revenue_lane_rank", "row_type", "product_name"], kind="stable"
    ).reset_index(drop=True)
