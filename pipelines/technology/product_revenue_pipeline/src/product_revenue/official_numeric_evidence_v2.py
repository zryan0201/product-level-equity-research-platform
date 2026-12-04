from __future__ import annotations

from difflib import SequenceMatcher
import math
from pathlib import Path
import re
from typing import Any

from bs4 import BeautifulSoup
import pandas as pd

from .product_truth_adapter import normalize_text


ANNUAL_FILE_PATTERN = re.compile(r"^(10-K|20-F|40-F)_(\d{4}-\d{2}-\d{2})_(\d{18})\.htm$", re.IGNORECASE)
NUMERIC_EXTRACTION_VERSION = "official_numeric_evidence_v2.1_period_guard"
TOTAL_CONCEPT_PRIORITY = {
    "revenuefromcontractwithcustomerexcludingassessedtax": 0,
    "revenues": 1,
    "revenue": 2,
    "salesrevenuenet": 3,
    "sales": 4,
    "turnover": 5,
}
BLOCKED_CONCEPT_TERMS = {
    "cost",
    "deferred",
    "liability",
    "remainingperformance",
    "percentage",
    "pershare",
    "recognizedfrom",
}
GENERIC_MEMBER_LABELS = {
    "product",
    "products",
    "service",
    "services",
    "other",
    "all other",
    "total",
    "corporate",
    "eliminations",
    "system",
    "systems",
    "platform",
    "platforms",
    "software",
    "hardware",
    "solution",
    "solutions",
    "license",
    "licenses",
    "maintenance",
    "subscription",
    "subscriptions",
    "professional services",
}

INTEGER_COLUMNS = {
    "source_file_size",
    "source_file_mtime_ns",
    "duration_days",
    "presentation_table_index",
    "source_backed_quarter_count",
    "third_party_quarter_count",
}
FLOAT_COLUMNS = {
    "total_revenue",
    "revenue_amount",
    "company_total_revenue",
    "partition_sum",
    "partition_to_total_ratio",
}


def extract_official_numeric_evidence(
    canonical_companies: pd.DataFrame,
    verified_products: pd.DataFrame,
    filing_root: Path,
    previous_totals: pd.DataFrame | None = None,
    previous_dimensional_facts: pd.DataFrame | None = None,
    previous_issues: pd.DataFrame | None = None,
    processed_shadow_status: pd.DataFrame | None = None,
    ticker_limit: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Extract annual total and dimensional revenue facts from cached Inline XBRL filings."""
    companies = canonical_companies.sort_values("ticker", kind="stable")
    if ticker_limit > 0:
        companies = companies.head(ticker_limit)

    prior_totals_by_path = _prior_rows_by_path(previous_totals)
    prior_facts_by_path = _prior_rows_by_path(previous_dimensional_facts)
    prior_issues_by_path = _prior_rows_by_path(previous_issues)
    total_rows: list[dict[str, Any]] = []
    fact_rows: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    parsed_count = 0
    cached_count = 0
    shadow_selected_count = 0
    shadow_sources = _shadow_sources_by_ticker(processed_shadow_status, {"10-K", "20-F", "40-F"})

    for index, company in enumerate(companies.to_dict("records"), start=1):
        ticker = str(company.get("ticker", ""))
        source = _select_latest_annual_source(filing_root / ticker, shadow_sources.get(ticker, []))
        if source is None:
            issues.append({"ticker": ticker, "issue_type": "no_cached_annual_inline_xbrl", "source_local_path": ""})
            continue
        filing = Path(source["path"])
        shadow_selected_count += int(source.get("source_origin") == "live_shadow_refresh")
        stat = filing.stat()
        path_key = str(filing.resolve())
        cached_total_rows = prior_totals_by_path.get(path_key, [])
        cached_fact_rows = prior_facts_by_path.get(path_key, [])
        cached_issue_rows = prior_issues_by_path.get(path_key, [])
        cached_rows = cached_total_rows + cached_fact_rows + cached_issue_rows
        cache_is_current = (
            bool(cached_rows)
            and all(_same_source_file(row, stat.st_size, stat.st_mtime_ns) for row in cached_rows)
            and all(str(row.get("numeric_extraction_version", "")) == NUMERIC_EXTRACTION_VERSION for row in cached_rows)
            and all(
                str(row.get("source_url", "")).startswith("https://www.sec.gov/Archives/")
                for row in cached_rows
            )
        )
        if cache_is_current:
            total_rows.extend(cached_total_rows)
            fact_rows.extend(cached_fact_rows)
            issues.extend(cached_issue_rows)
            cached_count += 1
            continue

        try:
            totals, facts, parse_issues = parse_inline_xbrl_annual_filing(filing, company, source)
            total_rows.extend(totals)
            fact_rows.extend(facts)
            issues.extend(parse_issues)
            parsed_count += 1
        except Exception as exc:
            issues.append(
                {
                    "ticker": ticker,
                    "issue_type": "inline_xbrl_parse_error",
                    "source_local_path": path_key,
                    "detail": str(exc)[:500],
                }
            )
        if index % 50 == 0:
            print(
                f"official numeric evidence {index}/{len(companies)}; "
                f"parsed={parsed_count}; cached={cached_count}; totals={len(total_rows)}; facts={len(fact_rows)}"
            )

    totals = _canonicalize_extraction_frame(pd.DataFrame(total_rows), "totals")
    dimensional_facts = _canonicalize_extraction_frame(pd.DataFrame(fact_rows), "facts")
    direct_matches = match_direct_product_revenue(verified_products, dimensional_facts)
    issue_frame = _canonicalize_extraction_frame(pd.DataFrame(issues), "issues")
    summary = {
        "company_count": len(companies),
        "parsed_filing_count": parsed_count,
        "cached_filing_count": cached_count,
        "live_shadow_annual_filing_selected_count": shadow_selected_count,
        "annual_total_anchor_count": len(totals),
        "annual_total_company_count": int(totals["ticker"].nunique()) if not totals.empty else 0,
        "dimensional_revenue_fact_count": len(dimensional_facts),
        "dimensional_revenue_company_count": int(dimensional_facts["ticker"].nunique()) if not dimensional_facts.empty else 0,
        "direct_product_revenue_match_count": len(direct_matches),
        "direct_product_revenue_company_count": int(direct_matches["ticker"].nunique()) if not direct_matches.empty else 0,
        "issue_count": len(issue_frame),
        "important_rule": "Only no-dimension annual totals and exact official ProductOrService member matches can enter core numeric processing.",
        "numeric_extraction_version": NUMERIC_EXTRACTION_VERSION,
    }
    return totals, dimensional_facts, direct_matches, issue_frame, summary


def extract_official_quarterly_numeric_evidence(
    canonical_companies: pd.DataFrame,
    verified_products: pd.DataFrame,
    processed_shadow_status: pd.DataFrame | None,
    previous_totals: pd.DataFrame | None = None,
    previous_dimensional_facts: pd.DataFrame | None = None,
    previous_issues: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Extract current-quarter facts from newly downloaded official 10-Q Inline XBRL filings."""
    company_by_ticker = {
        str(row.get("ticker", "")): row for row in canonical_companies.to_dict("records")
    }
    sources_by_ticker = _shadow_sources_by_ticker(processed_shadow_status, {"10-Q"})
    sources = [source for group in sources_by_ticker.values() for source in group]
    prior_totals_by_path = _prior_rows_by_path(previous_totals)
    prior_facts_by_path = _prior_rows_by_path(previous_dimensional_facts)
    prior_issues_by_path = _prior_rows_by_path(previous_issues)
    total_rows: list[dict[str, Any]] = []
    fact_rows: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    parsed_count = 0
    cached_count = 0
    for source in sources:
        ticker = str(source.get("ticker", ""))
        company = company_by_ticker.get(ticker)
        path = Path(source["path"])
        if company is None or not path.exists():
            continue
        stat = path.stat()
        path_key = str(path.resolve())
        cached_total_rows = prior_totals_by_path.get(path_key, [])
        cached_fact_rows = prior_facts_by_path.get(path_key, [])
        cached_issue_rows = prior_issues_by_path.get(path_key, [])
        cached_rows = cached_total_rows + cached_fact_rows + cached_issue_rows
        cache_is_current = (
            bool(cached_rows)
            and all(_same_source_file(row, stat.st_size, stat.st_mtime_ns) for row in cached_rows)
            and all(str(row.get("numeric_extraction_version", "")) == NUMERIC_EXTRACTION_VERSION for row in cached_rows)
            and all(str(row.get("source_url", "")).startswith("https://www.sec.gov/Archives/") for row in cached_rows)
        )
        if cache_is_current:
            total_rows.extend(cached_total_rows)
            fact_rows.extend(cached_fact_rows)
            issues.extend(cached_issue_rows)
            cached_count += 1
            continue
        try:
            totals, facts, parse_issues = parse_inline_xbrl_quarterly_filing(path, company, source)
            total_rows.extend(totals)
            fact_rows.extend(facts)
            issues.extend(parse_issues)
            parsed_count += 1
        except Exception as exc:
            issues.append(
                {
                    "ticker": ticker,
                    "issue_type": "quarterly_inline_xbrl_parse_error",
                    "source_local_path": path_key,
                    "detail": str(exc)[:500],
                }
            )

    totals = _canonicalize_extraction_frame(_latest_unique_period_rows(pd.DataFrame(total_rows)), "totals")
    dimensional_facts = _canonicalize_extraction_frame(pd.DataFrame(fact_rows), "facts")
    if not totals.empty and not dimensional_facts.empty:
        selected_paths = set(totals["source_local_path"].astype(str))
        dimensional_facts = dimensional_facts[
            dimensional_facts["source_local_path"].astype(str).isin(selected_paths)
        ].reset_index(drop=True)
    direct_matches = match_direct_product_revenue(verified_products, dimensional_facts)
    dimensional_facts = _canonicalize_extraction_frame(dimensional_facts, "facts")
    issue_frame = _canonicalize_extraction_frame(pd.DataFrame(issues), "issues")
    summary = {
        "downloaded_quarterly_filing_count": len(sources),
        "parsed_filing_count": parsed_count,
        "cached_filing_count": cached_count,
        "quarterly_total_anchor_count": len(totals),
        "quarterly_total_company_count": int(totals["ticker"].nunique()) if not totals.empty else 0,
        "quarterly_dimensional_revenue_fact_count": len(dimensional_facts),
        "quarterly_dimensional_revenue_company_count": int(dimensional_facts["ticker"].nunique()) if not dimensional_facts.empty else 0,
        "quarterly_direct_product_revenue_match_count": len(direct_matches),
        "issue_count": len(issue_frame),
        "important_rule": "Quarterly facts stay period-specific and never become annual or TTM anchors by themselves.",
        "numeric_extraction_version": NUMERIC_EXTRACTION_VERSION,
    }
    return totals, dimensional_facts, direct_matches, issue_frame, summary


def _shadow_sources_by_ticker(
    processed_shadow_status: pd.DataFrame | None,
    forms: set[str],
) -> dict[str, list[dict[str, Any]]]:
    if processed_shadow_status is None or processed_shadow_status.empty:
        return {}
    required = {"ticker", "form_type", "filed_date", "source_url", "local_html_path", "status"}
    if not required.issubset(processed_shadow_status.columns):
        return {}
    eligible = processed_shadow_status[
        processed_shadow_status["status"].eq("extracted_shadow")
        & processed_shadow_status["form_type"].isin(forms)
        & processed_shadow_status["source_url"].fillna("").astype(str).str.startswith("https://www.sec.gov/Archives/")
    ].copy()
    sources: dict[str, list[dict[str, Any]]] = {}
    for row in eligible.to_dict("records"):
        path = Path(str(row.get("local_html_path", "")))
        if not path.exists():
            continue
        source = {
            "ticker": str(row.get("ticker", "")),
            "path": str(path.resolve()),
            "form_type": str(row.get("form_type", "")).upper(),
            "filed_date": str(row.get("filed_date", "")),
            "source_url": str(row.get("source_url", "")),
            "source_document_id": str(row.get("source_document_id", "")),
            "accession": _accession_from_url(str(row.get("source_url", ""))),
            "source_origin": "live_shadow_refresh",
        }
        sources.setdefault(source["ticker"], []).append(source)
    for ticker in sources:
        sources[ticker].sort(
            key=lambda row: (row.get("filed_date", ""), _form_rank(row.get("form_type", ""))),
            reverse=True,
        )
    return sources


def _select_latest_annual_source(ticker_dir: Path, shadow_sources: list[dict[str, Any]]) -> dict[str, Any] | None:
    candidates = list(shadow_sources)
    legacy_path = latest_annual_filing(ticker_dir)
    if legacy_path is not None:
        match = ANNUAL_FILE_PATTERN.match(legacy_path.name)
        if match:
            form, filed_date, accession = match.groups()
            candidates.append(
                {
                    "path": str(legacy_path.resolve()),
                    "form_type": form.upper(),
                    "filed_date": filed_date,
                    "accession": accession,
                    "source_url": "",
                    "source_document_id": "",
                    "source_origin": "legacy_official_filing_cache",
                }
            )
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda row: (
            str(row.get("filed_date", "")),
            _form_rank(str(row.get("form_type", ""))),
            row.get("source_origin") == "live_shadow_refresh",
        ),
    )


def _form_rank(form: str) -> int:
    return {"10-K": 4, "20-F": 3, "40-F": 2, "10-Q": 1}.get(str(form).upper(), 0)


def _accession_from_url(source_url: str) -> str:
    match = re.search(r"/Archives/edgar/data/\d+/(\d{18})/", str(source_url))
    return match.group(1) if match else ""


def _latest_unique_period_rows(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    output = frame.copy()
    output["_filed_date"] = pd.to_datetime(output["filing_date"], errors="coerce")
    output = output.sort_values(["ticker", "period_end", "_filed_date"], kind="stable")
    return output.drop_duplicates(["ticker", "period_end"], keep="last").drop(columns="_filed_date").reset_index(drop=True)


def _canonicalize_extraction_frame(frame: pd.DataFrame, frame_kind: str) -> pd.DataFrame:
    """Make cold parsing and cached CSV replay byte-stable without losing identifiers."""
    if frame.empty:
        return frame
    output = frame.copy()
    for column in output.columns:
        if column in INTEGER_COLUMNS:
            output[column] = pd.to_numeric(output[column], errors="coerce").astype("Int64")
        elif column in FLOAT_COLUMNS:
            output[column] = pd.to_numeric(output[column], errors="coerce").astype("Float64")
        else:
            output[column] = output[column].fillna("").astype(str).replace({"nan": "", "None": ""})
    if "sec_cik" in output:
        output["sec_cik"] = output["sec_cik"].map(lambda value: str(value).zfill(10) if str(value).isdigit() else str(value))
    if "accession" in output:
        output["accession"] = output["accession"].map(lambda value: str(value).zfill(18) if str(value).isdigit() else str(value))

    sort_columns = {
        "totals": ["ticker", "period_end", "filing_date", "source_local_path"],
        "facts": ["ticker", "period_end", "axis_name", "member_name", "presentation_table_index", "xbrl_concept", "context_id"],
        "issues": ["ticker", "source_local_path", "issue_type", "detail"],
    }.get(frame_kind, [])
    available = [column for column in sort_columns if column in output]
    if available:
        output = output.sort_values(available, kind="stable", na_position="last")
    return output.reset_index(drop=True)


def latest_annual_filing(ticker_dir: Path) -> Path | None:
    candidates: list[tuple[str, int, Path]] = []
    if not ticker_dir.exists():
        return None
    form_rank = {"10-K": 3, "20-F": 2, "40-F": 1}
    for path in ticker_dir.glob("*.htm"):
        match = ANNUAL_FILE_PATTERN.match(path.name)
        if not match:
            continue
        form = match.group(1).upper()
        candidates.append((match.group(2), form_rank.get(form, 0), path))
    return max(candidates, key=lambda item: (item[0], item[1], item[2].name))[2] if candidates else None


def parse_inline_xbrl_annual_filing(
    path: Path,
    company: dict[str, Any],
    filing_metadata: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    return _parse_inline_xbrl_revenue_filing(
        path,
        company,
        filing_metadata=filing_metadata,
        period_type="FY",
        minimum_duration_days=250,
        maximum_duration_days=450,
        expected_duration_days=365,
    )


def parse_inline_xbrl_quarterly_filing(
    path: Path,
    company: dict[str, Any],
    filing_metadata: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    return _parse_inline_xbrl_revenue_filing(
        path,
        company,
        filing_metadata=filing_metadata,
        period_type="Q",
        minimum_duration_days=60,
        maximum_duration_days=130,
        expected_duration_days=91,
    )


def _parse_inline_xbrl_revenue_filing(
    path: Path,
    company: dict[str, Any],
    *,
    filing_metadata: dict[str, Any] | None,
    period_type: str,
    minimum_duration_days: int,
    maximum_duration_days: int,
    expected_duration_days: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    metadata = dict(filing_metadata or {})
    match = ANNUAL_FILE_PATTERN.match(path.name)
    if match:
        default_form, default_filing_date, default_accession = match.groups()
    else:
        default_form = "10-Q" if period_type == "Q" else ""
        default_filing_date = ""
        default_accession = ""
    form = str(metadata.get("form_type") or metadata.get("filing_form") or default_form).upper()
    filing_date = str(metadata.get("filed_date") or metadata.get("filing_date") or default_filing_date)
    accession = str(metadata.get("accession") or default_accession or _accession_from_url(str(metadata.get("source_url", ""))))
    if not form or not filing_date:
        return [], [], []
    ticker = str(company.get("ticker", ""))
    cik_digits = re.sub(r"\D", "", str(company.get("sec_cik", "")))
    source_url = str(metadata.get("source_url") or "") or (
        f"https://www.sec.gov/Archives/edgar/data/{int(cik_digits)}/{accession}/"
        if cik_digits and accession
        else ""
    )
    stat = path.stat()
    source_common = {
        "ticker": ticker,
        "company_name": company.get("company_name", ""),
        "canonical_subsector_code": company.get("canonical_subsector_code", company.get("subsector_code", "")),
        "sec_cik": cik_digits.zfill(10) if cik_digits else "",
        "filing_form": form.upper(),
        "filing_date": filing_date,
        "accession": accession,
        "source_url": source_url,
        "source_document_id": metadata.get("source_document_id", ""),
        "source_origin": metadata.get("source_origin", "legacy_official_filing_cache"),
        "numeric_extraction_version": NUMERIC_EXTRACTION_VERSION,
        "source_local_path": str(path.resolve()),
        "source_file_size": stat.st_size,
        "source_file_mtime_ns": stat.st_mtime_ns,
    }

    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    if not cik_digits:
        cik_identifier = soup.find(
            lambda tag: _local_tag_name(tag.name) == "identifier"
            and "cik" in str(tag.get("scheme", "")).lower()
        )
        if cik_identifier:
            cik_digits = re.sub(r"\D", "", cik_identifier.get_text(" ", strip=True))
            if cik_digits:
                source_common["sec_cik"] = cik_digits.zfill(10)
                if not source_common["source_url"] and accession:
                    source_common["source_url"] = f"https://www.sec.gov/Archives/edgar/data/{int(cik_digits)}/{accession}/"
                source_url = source_common["source_url"]
    contexts = _parse_contexts(soup)
    unit_currency = _parse_units(soup)
    table_indexes = {id(table): index for index, table in enumerate(soup.find_all("table"))}
    candidates: list[dict[str, Any]] = []
    for fact in soup.find_all(lambda tag: _local_tag_name(tag.name) == "nonfraction"):
        context = contexts.get(str(fact.get("contextref", "")))
        if not context or context.get("duration_days") is None:
            continue
        if not minimum_duration_days <= int(context["duration_days"]) <= maximum_duration_days:
            continue
        concept = _qname_local(str(fact.get("name", "")))
        if not _is_revenue_concept(concept):
            continue
        currency = unit_currency.get(str(fact.get("unitref", "")), _currency_from_unit_ref(str(fact.get("unitref", ""))))
        if currency != "USD":
            continue
        amount = _inline_number(fact)
        if amount is None or amount <= 0:
            continue
        presentation_table = fact.find_parent("table")
        presentation_table_index = table_indexes.get(id(presentation_table), -1) if presentation_table else -1
        candidates.append(
            {
                **source_common,
                "context_id": fact.get("contextref", ""),
                "xbrl_concept": concept,
                "period_start": context.get("period_start", ""),
                "period_end": context.get("period_end", ""),
                "duration_days": context.get("duration_days", ""),
                "currency": currency,
                "revenue_amount": amount,
                "presentation_table_index": presentation_table_index,
                "source_table_context": _table_context(presentation_table),
                "dimensions": context.get("dimensions", []),
            }
        )

    issues: list[dict[str, Any]] = []
    totals = [row for row in candidates if not row["dimensions"] and _total_concept_priority(row["xbrl_concept"]) < 99]
    if not totals:
        issue_period = "annual" if period_type == "FY" else "quarterly"
        issues.append({**source_common, "issue_type": f"no_usd_{issue_period}_total_revenue_fact"})
        return [], [], issues
    latest_end = max(str(row["period_end"]) for row in totals)
    latest_totals = [row for row in totals if str(row["period_end"]) == latest_end]
    latest_totals.sort(
        key=lambda row: (
            _total_concept_priority(str(row["xbrl_concept"])),
            abs(int(row["duration_days"]) - expected_duration_days),
            -float(row["revenue_amount"]),
        )
    )
    chosen_total = latest_totals[0]
    same_priority = [
        row for row in latest_totals
        if _total_concept_priority(str(row["xbrl_concept"]))
        == _total_concept_priority(str(chosen_total["xbrl_concept"]))
        and str(row["period_start"]) == str(chosen_total["period_start"])
    ]
    values = {round(float(row["revenue_amount"]), 2) for row in same_priority}
    if len(values) > 1 and max(values) > 0 and (max(values) - min(values)) / max(values) > 0.02:
        issue_period = "annual" if period_type == "FY" else "quarterly"
        issues.append({**source_common, "issue_type": f"conflicting_same_priority_{issue_period}_total_facts", "detail": str(sorted(values))})
        return [], [], issues

    reported_total = {
        **source_common,
        "period_type": period_type,
        "period_start": chosen_total["period_start"],
        "period_end": chosen_total["period_end"],
        "duration_days": chosen_total["duration_days"],
        "currency": "USD",
        "total_revenue": chosen_total["revenue_amount"],
        "source_rank": f"A_sec_inline_xbrl_reported_{'annual' if period_type == 'FY' else 'quarter'}",
        "source_quality": "high" if period_type == "Q" or 330 <= int(chosen_total["duration_days"]) <= 400 else "medium_nonstandard_duration",
        "period_normalization_status": (
            "standard_quarter"
            if period_type == "Q"
            else "standard_annual_330_400_days"
            if 330 <= int(chosen_total["duration_days"]) <= 400
            else "nonstandard_annual_period_not_ttm_eligible"
        ),
        "source_backed_quarter_count": 4 if period_type == "FY" else 1,
        "third_party_quarter_count": 0,
        "source_urls": source_url,
        "construction_method": f"direct_{'annual' if period_type == 'FY' else 'quarter'}_inline_xbrl_no_dimension",
        "xbrl_concept": chosen_total["xbrl_concept"],
    }

    dimensional = []
    for row in candidates:
        if (
            row["period_end"] != chosen_total["period_end"]
            or row["period_start"] != chosen_total["period_start"]
            or not row["dimensions"]
        ):
            continue
        commercial_dimensions = [dimension for dimension in row["dimensions"] if dimension["dimension_type"] in {"product_or_service", "segment"}]
        blocked_dimensions = [dimension for dimension in row["dimensions"] if dimension["dimension_type"] in {"geography", "customer"}]
        if len(commercial_dimensions) != 1 or blocked_dimensions:
            continue
        dimension = commercial_dimensions[0]
        if float(row["revenue_amount"]) > float(chosen_total["revenue_amount"]) * 1.02:
            continue
        dimensional.append(
            {
                **{key: value for key, value in row.items() if key != "dimensions"},
                "axis_name": dimension["axis_name"],
                "member_name": dimension["member_name"],
                "member_label": dimension["member_label"],
                "dimension_type": dimension["dimension_type"],
                "period_type": period_type,
                "period_normalization_status": (
                    "standard_quarter"
                    if period_type == "Q"
                    else "standard_annual_330_400_days"
                    if 330 <= int(chosen_total["duration_days"]) <= 400
                    else "nonstandard_annual_period_not_ttm_eligible"
                ),
                "company_total_revenue": chosen_total["revenue_amount"],
            }
        )
    dimensional = _dedupe_dimensional_facts(dimensional)
    _add_partition_reconciliation(dimensional, float(chosen_total["revenue_amount"]))
    return [reported_total], dimensional, issues


def match_direct_product_revenue(
    verified_products: pd.DataFrame,
    dimensional_facts: pd.DataFrame,
) -> pd.DataFrame:
    if verified_products.empty or dimensional_facts.empty:
        return pd.DataFrame()
    period_status = dimensional_facts.get(
        "period_normalization_status",
        pd.Series("standard_annual_330_400_days", index=dimensional_facts.index),
    )
    product_facts = dimensional_facts[
        dimensional_facts["dimension_type"].eq("product_or_service")
        & period_status.isin(["standard_annual_330_400_days", "standard_quarter"])
        & dimensional_facts["partition_reconciliation_status"].isin(
            ["high_reconciles_98_102pct", "usable_reconciles_90_110pct"]
        )
    ].copy()
    facts_by_ticker = {ticker: group.to_dict("records") for ticker, group in product_facts.groupby("ticker")}
    matches: list[dict[str, Any]] = []
    for product in verified_products.to_dict("records"):
        scored: list[tuple[float, dict[str, Any]]] = []
        for fact in facts_by_ticker.get(str(product.get("ticker", "")), []):
            score = direct_product_name_match_score(str(product.get("product_name", "")), str(fact.get("member_label", "")))
            if score >= 0.92:
                scored.append((score, fact))
        if not scored:
            continue
        score, fact = max(scored, key=lambda item: (item[0], item[1].get("period_end", ""), float(item[1].get("revenue_amount", 0))))
        amount = float(fact["revenue_amount"])
        total = float(fact["company_total_revenue"])
        if amount <= 0 or total <= 0 or amount > total * 1.02:
            continue
        matches.append(
            {
                "verified_product_id": product.get("verified_product_id", ""),
                "ticker": product.get("ticker", ""),
                "company_name": product.get("company_name", ""),
                "product_name": product.get("product_name", ""),
                "matched_member_label": fact.get("member_label", ""),
                "direct_product_match_score": round(score, 4),
                "period_type": fact.get("period_type", "FY"),
                "period_start": fact.get("period_start", ""),
                "period_end": fact.get("period_end", ""),
                "currency": fact.get("currency", "USD"),
                "direct_product_revenue": amount,
                "company_total_revenue": total,
                "xbrl_concept": fact.get("xbrl_concept", ""),
                "xbrl_axis": fact.get("axis_name", ""),
                "xbrl_member": fact.get("member_name", ""),
                "partition_reconciliation_status": fact.get("partition_reconciliation_status", ""),
                "numeric_source_rank": f"A_sec_inline_xbrl_{str(fact.get('period_type', 'FY')).lower()}_product_or_service_member",
                "numeric_source_url": fact.get("source_url", ""),
                "numeric_source_evidence_path": fact.get("source_local_path", ""),
                "filing_form": fact.get("filing_form", ""),
                "filing_date": fact.get("filing_date", ""),
                "accession": fact.get("accession", ""),
                "validation_status": "pass",
                "validation_note": "Exact high-confidence verified-product match to a reconciled official ProductOrServiceAxis partition.",
            }
        )
    if not matches:
        return pd.DataFrame()
    return pd.DataFrame(matches).sort_values(["ticker", "product_name"], kind="stable").drop_duplicates(
        "verified_product_id", keep="first"
    ).reset_index(drop=True)


def backfill_revenue_lanes_from_official_dimensions(
    revenue_lanes: pd.DataFrame,
    dimensional_facts: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if revenue_lanes.empty or dimensional_facts.empty:
        return revenue_lanes.copy(), pd.DataFrame()
    period_status = dimensional_facts.get(
        "period_normalization_status",
        pd.Series("standard_annual_330_400_days", index=dimensional_facts.index),
    )
    eligible = dimensional_facts[
        dimensional_facts["dimension_type"].isin(["product_or_service", "segment"])
        & period_status.eq("standard_annual_330_400_days")
        & dimensional_facts["partition_reconciliation_status"].isin(
            ["high_reconciles_98_102pct", "usable_reconciles_90_110pct"]
        )
    ].copy()
    facts_by_ticker = {ticker: group.to_dict("records") for ticker, group in eligible.groupby("ticker")}
    enriched_rows: list[dict[str, Any]] = []
    audit_rows: list[dict[str, Any]] = []
    for lane in revenue_lanes.to_dict("records"):
        candidates: list[tuple[float, dict[str, Any]]] = []
        for fact in facts_by_ticker.get(str(lane.get("ticker", "")), []):
            score = revenue_lane_name_match_score(str(lane.get("lane_name", "")), str(fact.get("member_label", "")))
            if score >= 0.88:
                candidates.append((score, fact))
        if not candidates:
            enriched_rows.append(lane)
            continue
        score, fact = max(
            candidates,
            key=lambda item: (
                item[0],
                item[1].get("partition_reconciliation_status") == "high_reconciles_98_102pct",
                item[1].get("period_end", ""),
                float(item[1].get("revenue_amount", 0)),
            ),
        )
        amount = float(fact["revenue_amount"])
        total = float(fact["company_total_revenue"])
        percent = amount / total * 100.0 if total else math.nan
        enriched = {
            **lane,
            "lane_revenue_raw": f"USD {amount:.2f} as_reported_units",
            "lane_percent_raw": f"{percent:.6f}",
            "lane_percent_source": "official_inline_xbrl_dimension_reconciled",
            "lane_evidence_paths": fact.get("source_local_path", ""),
            "lane_extraction_method": "inline_xbrl_dimension_member_high_confidence_match",
            "lane_source_confidence": "high",
            "annual_filing_form_type": fact.get("filing_form", ""),
            "annual_filing_date": fact.get("filing_date", ""),
            "annual_filing_source_id": f"src_sec_{str(lane.get('ticker', '')).lower()}_{fact.get('accession', '')}",
            "manual_source_urls": fact.get("source_url", ""),
            "official_xbrl_lane_match_score": round(score, 4),
            "official_xbrl_axis": fact.get("axis_name", ""),
            "official_xbrl_member": fact.get("member_name", ""),
            "official_xbrl_member_label": fact.get("member_label", ""),
            "official_xbrl_partition_status": fact.get("partition_reconciliation_status", ""),
            "official_xbrl_source_url": fact.get("source_url", ""),
        }
        enriched_rows.append(enriched)
        audit_rows.append(
            {
                "ticker": lane.get("ticker", ""),
                "company_name": lane.get("company_name", ""),
                "lane_rank": lane.get("lane_rank", ""),
                "lane_name": lane.get("lane_name", ""),
                "matched_member_label": fact.get("member_label", ""),
                "lane_match_score": round(score, 4),
                "revenue_amount": amount,
                "company_total_revenue": total,
                "revenue_percent": percent,
                "dimension_type": fact.get("dimension_type", ""),
                "partition_reconciliation_status": fact.get("partition_reconciliation_status", ""),
                "source_url": fact.get("source_url", ""),
                "source_local_path": fact.get("source_local_path", ""),
                "backfill_status": "accepted_official_dimension_match",
            }
        )
    return pd.DataFrame(enriched_rows), pd.DataFrame(audit_rows)


def revenue_lane_name_match_score(lane_name: str, member_label: str) -> float:
    lane = normalize_text(lane_name)
    member = normalize_text(member_label)
    if not lane or not member:
        return 0.0
    if lane == member:
        return 1.0
    lane_tokens = set(lane.split())
    member_tokens = set(member.split())
    overlap = len(lane_tokens & member_tokens)
    union = len(lane_tokens | member_tokens)
    coverage = overlap / min(len(lane_tokens), len(member_tokens)) if lane_tokens and member_tokens else 0.0
    jaccard = overlap / union if union else 0.0
    sequence = SequenceMatcher(None, lane, member).ratio()
    if lane in member or member in lane:
        length_ratio = min(len(lane), len(member)) / max(len(lane), len(member))
        return 0.88 + 0.10 * length_ratio
    if coverage >= 0.90 and jaccard >= 0.60:
        return max(0.90, sequence)
    if coverage >= 0.80 and jaccard >= 0.50 and sequence >= 0.82:
        return 0.88
    return sequence * 0.85


def direct_product_name_match_score(product_name: str, member_label: str) -> float:
    product = normalize_text(product_name)
    member = normalize_text(member_label)
    if not product or not member or member in GENERIC_MEMBER_LABELS:
        return 0.0
    if product == member:
        return 1.0
    product_tokens = set(product.split())
    member_tokens = set(member.split())
    distinctive_member = any(any(character.isdigit() for character in token) and len(token) >= 3 for token in member_tokens)
    official_named_token = len(member_tokens) == 1 and member_label.strip().isupper() and len(member) >= 3
    if member in product and (distinctive_member or official_named_token or len(member_tokens) >= 2):
        return 0.97
    product_has_model_token = any(any(character.isdigit() for character in token) and len(token) >= 3 for token in product_tokens)
    if product in member and (product_has_model_token or len(product_tokens) >= 2):
        return 0.96
    overlap = len(product_tokens & member_tokens)
    coverage = overlap / len(member_tokens) if member_tokens else 0.0
    sequence = SequenceMatcher(None, product, member).ratio()
    if coverage == 1.0 and overlap >= 2 and sequence >= 0.80:
        return 0.94
    return sequence * 0.90


def merge_company_total_histories(
    quarterly_history: pd.DataFrame,
    annual_totals: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    standard_columns = [
        "ticker", "company_name", "period_type", "period_start", "period_end", "currency",
        "total_revenue", "source_rank", "source_quality", "source_backed_quarter_count",
        "third_party_quarter_count", "source_urls", "construction_method",
    ]
    frames = []
    if not quarterly_history.empty:
        frames.append(quarterly_history.reindex(columns=standard_columns))
    if not annual_totals.empty:
        annual_period_status = annual_totals.get(
            "period_normalization_status",
            pd.Series("standard_annual_330_400_days", index=annual_totals.index),
        )
        eligible_annual = annual_totals[
            annual_period_status.eq("standard_annual_330_400_days")
        ]
        frames.append(eligible_annual.reindex(columns=standard_columns))
    if not frames:
        return pd.DataFrame(columns=standard_columns), pd.DataFrame(columns=standard_columns)
    combined = pd.concat(frames, ignore_index=True, sort=False)
    combined["_period_end"] = pd.to_datetime(combined["period_end"], errors="coerce")
    combined["_source_preference"] = combined["construction_method"].eq("direct_annual_inline_xbrl_no_dimension").map({True: 0, False: 1})
    combined = combined.sort_values(
        ["ticker", "_period_end", "_source_preference"], kind="stable"
    ).drop_duplicates(["ticker", "period_end"], keep="first")
    combined = combined.drop(columns=["_source_preference"]).sort_values(["ticker", "_period_end"], kind="stable")
    latest = combined.drop_duplicates("ticker", keep="last").drop(columns=["_period_end"]).reset_index(drop=True)
    history = combined.drop(columns=["_period_end"]).reset_index(drop=True)
    return history, latest


def build_annual_total_cross_source_validation(
    annual_totals: pd.DataFrame,
    quarterly_history: pd.DataFrame,
) -> pd.DataFrame:
    if annual_totals.empty or quarterly_history.empty:
        return pd.DataFrame()
    annual = annual_totals.copy()
    annual["_period_end"] = pd.to_datetime(annual["period_end"], errors="coerce")
    quarterly = quarterly_history.copy()
    quarterly["_period_end"] = pd.to_datetime(quarterly["period_end"], errors="coerce")
    quarterly_by_ticker = {ticker: group for ticker, group in quarterly.groupby("ticker")}
    rows: list[dict[str, Any]] = []
    for row in annual.to_dict("records"):
        candidates = quarterly_by_ticker.get(str(row.get("ticker", "")))
        if candidates is None or candidates.empty or pd.isna(row.get("_period_end")):
            continue
        candidates = candidates.copy()
        candidates["_gap_days"] = (candidates["_period_end"] - row["_period_end"]).abs().dt.days
        nearest = candidates.sort_values(["_gap_days", "_period_end"], kind="stable").iloc[0]
        if int(nearest["_gap_days"]) > 45:
            continue
        annual_value = float(row["total_revenue"])
        quarterly_value = float(nearest["total_revenue"])
        ratio = annual_value / quarterly_value if quarterly_value else math.nan
        relative_difference = abs(ratio - 1.0) if math.isfinite(ratio) else math.nan
        fallback_quarters = int(float(nearest.get("third_party_quarter_count", 0) or 0))
        if relative_difference <= 0.02:
            status = "pass_within_2pct"
            action = "no_action"
        elif fallback_quarters > 0 or str(nearest.get("source_quality", "")) == "low":
            status = "conflict_official_annual_preferred_over_fallback_quarters"
            action = "repair_legacy_quarterly_currency_or_scale"
        else:
            status = "conflict_official_annual_preferred_review_quarterly_scale_or_reporting_basis"
            action = "review_quarterly_scale_or_continuing_operations_basis"
        rows.append(
            {
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "annual_period_end": row.get("period_end", ""),
                "quarterly_ttm_period_end": nearest.get("period_end", ""),
                "period_gap_days": int(nearest["_gap_days"]),
                "annual_total_revenue": annual_value,
                "quarterly_ttm_revenue": quarterly_value,
                "annual_to_quarterly_ratio": ratio,
                "relative_difference": relative_difference,
                "quarterly_source_quality": nearest.get("source_quality", ""),
                "quarterly_third_party_count": fallback_quarters,
                "validation_status": status,
                "recommended_action": action,
                "annual_source_url": row.get("source_url", row.get("source_urls", "")),
                "quarterly_source_urls": nearest.get("source_urls", ""),
            }
        )
    return pd.DataFrame(rows).sort_values(["relative_difference", "ticker"], ascending=[False, True], kind="stable").reset_index(drop=True)


def _parse_contexts(soup: BeautifulSoup) -> dict[str, dict[str, Any]]:
    contexts: dict[str, dict[str, Any]] = {}
    for context in soup.find_all(lambda tag: _local_tag_name(tag.name) == "context"):
        context_id = str(context.get("id", ""))
        start = _child_text(context, "startdate")
        end = _child_text(context, "enddate")
        if not start or not end:
            continue
        try:
            duration_days = (pd.Timestamp(end) - pd.Timestamp(start)).days + 1
        except Exception:
            continue
        dimensions = []
        for member in context.find_all(lambda tag: _local_tag_name(tag.name) == "explicitmember"):
            axis = str(member.get("dimension", ""))
            member_name = member.get_text(" ", strip=True)
            dimensions.append(
                {
                    "axis_name": axis,
                    "member_name": member_name,
                    "member_label": _member_label(member_name),
                    "dimension_type": _dimension_type(axis),
                }
            )
        contexts[context_id] = {
            "period_start": start,
            "period_end": end,
            "duration_days": duration_days,
            "dimensions": dimensions,
        }
    return contexts


def _parse_units(soup: BeautifulSoup) -> dict[str, str]:
    units: dict[str, str] = {}
    for unit in soup.find_all(lambda tag: _local_tag_name(tag.name) == "unit"):
        unit_id = str(unit.get("id", ""))
        measure = " ".join(
            child.get_text(" ", strip=True)
            for child in unit.find_all(lambda tag: _local_tag_name(tag.name) == "measure")
        ).upper()
        currency_match = re.search(r"ISO4217:([A-Z]{3})", measure)
        if currency_match:
            units[unit_id] = currency_match.group(1)
    return units


def _prior_rows_by_path(frame: pd.DataFrame | None) -> dict[str, list[dict[str, Any]]]:
    if frame is None or frame.empty or "source_local_path" not in frame.columns:
        return {}
    return {path: group.to_dict("records") for path, group in frame.groupby("source_local_path")}


def _same_source_file(row: dict[str, Any], size: int, mtime_ns: int) -> bool:
    try:
        cached_size = _integer_from_cached_value(row.get("source_file_size", ""))
        cached_mtime = _integer_from_cached_value(row.get("source_file_mtime_ns", ""))
    except (TypeError, ValueError):
        return False
    return cached_size == size and abs(cached_mtime - mtime_ns) <= 512


def _integer_from_cached_value(value: Any) -> int:
    text = str(value or "").strip()
    try:
        return int(text)
    except ValueError:
        return int(float(text))


def _dedupe_dimensional_facts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[tuple[str, str, str, str, int], dict[str, Any]] = {}
    for row in rows:
        key = (
            str(row["ticker"]),
            str(row["period_end"]),
            str(row["axis_name"]),
            str(row["member_name"]),
            int(row.get("presentation_table_index", -1)),
        )
        current = best.get(key)
        if current is None or _total_concept_priority(str(row["xbrl_concept"])) < _total_concept_priority(str(current["xbrl_concept"])):
            best[key] = row
    return list(best.values())


def _add_partition_reconciliation(rows: list[dict[str, Any]], total: float) -> None:
    sums: dict[tuple[str, str, int], float] = {}
    for row in rows:
        key = (str(row["period_end"]), str(row["axis_name"]), int(row.get("presentation_table_index", -1)))
        sums[key] = sums.get(key, 0.0) + float(row["revenue_amount"])
    for row in rows:
        partition_sum = sums[
            (str(row["period_end"]), str(row["axis_name"]), int(row.get("presentation_table_index", -1)))
        ]
        ratio = partition_sum / total if total else math.nan
        if 0.98 <= ratio <= 1.02:
            status = "high_reconciles_98_102pct"
        elif 0.90 <= ratio <= 1.10:
            status = "usable_reconciles_90_110pct"
        else:
            status = "partial_or_overlapping_partition"
        row["partition_sum"] = partition_sum
        row["partition_to_total_ratio"] = ratio
        row["partition_reconciliation_status"] = status


def _is_revenue_concept(concept: str) -> bool:
    normalized = normalize_text(concept).replace(" ", "")
    if not normalized or any(term in normalized for term in BLOCKED_CONCEPT_TERMS):
        return False
    return normalized in TOTAL_CONCEPT_PRIORITY or any(
        term in normalized
        for term in ("productrevenue", "servicerevenue", "subscriptionrevenue", "licenserevenue", "netsales")
    )


def _total_concept_priority(concept: str) -> int:
    normalized = normalize_text(concept).replace(" ", "")
    return TOTAL_CONCEPT_PRIORITY.get(normalized, 99)


def _dimension_type(axis: str) -> str:
    normalized = normalize_text(_qname_local(axis)).replace(" ", "")
    if "productorservice" in normalized or ("product" in normalized and "service" in normalized):
        return "product_or_service"
    if "segment" in normalized or "business" in normalized or "division" in normalized:
        return "segment"
    if any(term in normalized for term in ("geograph", "country", "region")):
        return "geography"
    if "customer" in normalized:
        return "customer"
    return "other"


def _inline_number(fact: Any) -> float | None:
    raw = fact.get_text(" ", strip=True).replace("\u2212", "-")
    if not raw or raw in {"-", "--", "\u2014"}:
        return None
    negative = raw.startswith("(") and raw.endswith(")")
    cleaned = re.sub(r"[^0-9.\-]", "", raw)
    if cleaned.count(".") > 1 or cleaned in {"", "-", "."}:
        return None
    try:
        value = float(cleaned)
        scale = int(str(fact.get("scale", "0") or "0"))
    except (TypeError, ValueError):
        return None
    if negative or str(fact.get("sign", "")) == "-":
        value = -abs(value)
    return value * (10 ** scale)


def _member_label(value: str) -> str:
    local = _qname_local(value)
    local = re.sub(r"Member$", "", local)
    local = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", local)
    local = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", local)
    local = re.sub(r"[_\-]+", " ", local)
    return re.sub(r"\s+", " ", local).strip()


def _currency_from_unit_ref(unit_ref: str) -> str:
    normalized = unit_ref.upper()
    return "USD" if normalized == "USD" or "USD" in normalized else ""


def _table_context(table: Any) -> str:
    if table is None:
        return ""
    text = re.sub(r"\s+", " ", table.get_text(" ", strip=True)).strip()
    return text[:500]


def _child_text(parent: Any, local_name: str) -> str:
    child = parent.find(lambda tag: _local_tag_name(tag.name) == local_name)
    return child.get_text(" ", strip=True) if child else ""


def _local_tag_name(name: Any) -> str:
    return str(name or "").split(":")[-1].lower()


def _qname_local(value: str) -> str:
    return str(value or "").split(":")[-1]
