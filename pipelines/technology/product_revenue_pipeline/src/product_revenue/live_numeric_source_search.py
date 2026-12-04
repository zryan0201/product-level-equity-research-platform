from __future__ import annotations

import argparse
import re
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from .numeric_source_backfill import (
    BACKFILL_FIELDS,
    allocate_segment_value,
    apply_backfill_final_fields,
    build_catalog_scores,
    build_integrated_queue,
    completed_result,
    normalize_filing_amount,
    source_priority,
    target_key,
    text_similarity,
)
from .sec_client import SEC_HEADERS
from .utils import normalize_name, read_csv, safe_float, write_csv, write_json


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PREVIOUS_BACKFILL_DIR = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "output" / "numeric_source_backfill"
DEFAULT_INPUT = PREVIOUS_BACKFILL_DIR / "numeric_source_backfill_unresolved.csv"
PREVIOUS_INTEGRATED_QUEUE = PREVIOUS_BACKFILL_DIR / "manual_review_queue_with_numeric_backfill.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "output" / "live_numeric_source_search"
COMPANY_MASTER = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "input" / "company_master.csv"
PRODUCT_CATALOG = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "interim" / "product_catalog.csv"
RAW_DIR = PROJECT_ROOT / "product_revenue_pipeline" / "data" / "raw" / "live_sec_search"

ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
IR_FORMS = {"8-K", "8-K/A", "6-K", "6-K/A"}


def run_live_search(args: argparse.Namespace) -> dict[str, Any]:
    target_rows = read_csv(args.input_csv)
    previous_queue = read_csv(PREVIOUS_INTEGRATED_QUEUE)
    company_rows = read_csv(COMPANY_MASTER)
    catalog_rows = read_csv(PRODUCT_CATALOG)
    company_by_uid = {row.get("universe_row_id", ""): row for row in company_rows}
    catalog_scores = build_catalog_scores(catalog_rows)
    universe_product_counts = Counter(row.get("universe_row_id", "") for row in catalog_rows if row.get("universe_row_id", ""))

    rows_by_ticker = defaultdict(list)
    for row in target_rows:
        rows_by_ticker[row.get("ticker", "")].append(row)

    candidates = []
    errors = []
    for index, (ticker, rows) in enumerate(sorted(rows_by_ticker.items()), start=1):
        cik = first_cik(rows, company_by_uid)
        if not cik:
            errors.append({"ticker": ticker, "error": "missing_cik"})
            continue
        try:
            companyfacts_candidates = fetch_companyfacts_candidates(ticker, cik, rows)
            filing_candidates = fetch_filing_table_candidates(ticker, cik, rows, max_filings=int(args.max_filings_per_company))
            normalize_filing_candidate_units(filing_candidates, companyfacts_total_revenue(companyfacts_candidates))
            candidates.extend(companyfacts_candidates)
            candidates.extend(filing_candidates)
        except Exception as exc:
            errors.append({"ticker": ticker, "error": str(exc)[:500]})
        if index % 10 == 0:
            print(f"searched {index}/{len(rows_by_ticker)} tickers; candidates={len(candidates)}")

    completed = []
    unresolved = []
    for row in target_rows:
        result = live_backfill_row(row, candidates, catalog_scores, universe_product_counts)
        enriched = dict(row)
        enriched.update(result)
        apply_backfill_final_fields(enriched)
        if result["numeric_source_found"] == "true":
            completed.append(enriched)
        else:
            unresolved.append(enriched)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    original_fields = list(target_rows[0].keys()) if target_rows else []
    fields = original_fields + [field for field in BACKFILL_FIELDS if field not in original_fields]
    write_csv(output_dir / "live_numeric_source_search_completed.csv", completed, fields)
    write_csv(output_dir / "live_numeric_source_search_unresolved.csv", unresolved, fields)
    write_csv(output_dir / "live_numeric_source_search_all_target_rows.csv", completed + unresolved, fields)
    write_csv(output_dir / "live_numeric_candidates.csv", candidates, live_candidate_fields())
    write_csv(output_dir / "live_numeric_source_search_errors.csv", errors, ["ticker", "error"])

    integrated_rows = build_integrated_queue(previous_queue, completed + unresolved)
    write_csv(output_dir / "manual_review_queue_with_numeric_backfill_and_live_search.csv", integrated_rows, fields)
    summary = build_live_summary(target_rows, completed, unresolved, candidates, errors)
    write_json(output_dir / "live_numeric_source_search_summary.json", summary)
    return summary


def first_cik(rows: list[dict[str, str]], company_by_uid: dict[str, dict[str, str]]) -> str:
    for row in rows:
        cik = company_by_uid.get(row.get("universe_row_id", ""), {}).get("cik", "")
        if cik:
            return re.sub(r"\D", "", cik)
    return ""


def fetch_companyfacts_candidates(ticker: str, cik: str, target_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik.zfill(10)}.json"
    payload = fetch_json(url, RAW_DIR / "companyfacts" / f"CIK{cik.zfill(10)}.json")
    if not payload:
        return []
    wanted_years = {row.get("fiscal_year", "") for row in target_rows}
    target_terms = row_terms(target_rows)
    candidates = []
    for taxonomy, concepts in payload.get("facts", {}).items():
        for concept, concept_payload in concepts.items():
            label = concept_payload.get("label") or concept
            description = concept_payload.get("description", "")
            label_text = f"{label} {description} {concept}"
            if not is_revenue_like_text(label_text):
                continue
            source_type = classify_live_source(label_text, concept)
            if source_type != "total_revenue" and not any(live_text_score(label_text, term) >= 0.58 for term in target_terms):
                continue
            for unit, facts in concept_payload.get("units", {}).items():
                if "USD" not in unit:
                    continue
                for fact in facts:
                    fy = str(fact.get("fy", ""))
                    if fy not in wanted_years:
                        continue
                    fact_end = str(fact.get("end", ""))
                    if fact_end[:4] and fact_end[:4] not in wanted_years:
                        continue
                    if fact.get("fp") not in {"FY", "CY"}:
                        continue
                    value = safe_float(fact.get("val"))
                    if value is None or value <= 0:
                        continue
                    form = fact.get("form", "")
                    accn = fact.get("accn", "")
                    candidates.append(
                        {
                            "source_origin": "live_sec_companyfacts",
                            "universe_row_id": "",
                            "ticker": ticker,
                            "fiscal_year": fy,
                            "name": clean_candidate_name(label),
                            "value": value,
                            "currency": "USD",
                            "numeric_source_type": source_type,
                            "source_url": sec_accession_url(cik, accn),
                            "table_label": f"{taxonomy}:{concept}; form={form}; filed={fact.get('filed', '')}; unit={unit}",
                            "source_name": "SEC CompanyFacts API",
                            "period_scope": "annual",
                            "fact_start": fact.get("start", ""),
                            "fact_end": fact_end,
                            "frame": fact.get("frame", ""),
                        }
                    )
    return dedupe_candidates(candidates)


def fetch_filing_table_candidates(
    ticker: str,
    cik: str,
    target_rows: list[dict[str, str]],
    max_filings: int,
) -> list[dict[str, Any]]:
    submissions = fetch_json(
        f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json",
        RAW_DIR / "submissions" / f"CIK{cik.zfill(10)}.json",
    )
    if not submissions:
        return []
    filings = select_filings(submissions, target_rows, max_filings)
    target_terms = row_terms(target_rows)
    candidates = []
    for filing in filings:
        html = fetch_text(filing["url"], RAW_DIR / "filings" / f"{ticker}_{filing['accession_no_dashes']}_{filing['primary_doc']}")
        if not html:
            continue
        candidates.extend(extract_table_candidates(ticker, cik, filing, html, target_terms))
    return dedupe_candidates(candidates)


def select_filings(submissions: dict[str, Any], target_rows: list[dict[str, str]], max_filings: int) -> list[dict[str, str]]:
    recent = submissions.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    accessions = recent.get("accessionNumber", [])
    docs = recent.get("primaryDocument", [])
    filing_dates = recent.get("filingDate", [])
    target_years = {int(row.get("fiscal_year") or 0) for row in target_rows if str(row.get("fiscal_year", "")).isdigit()}
    selected = []
    for form, accession, doc, filing_date in zip(forms, accessions, docs, filing_dates, strict=False):
        if not doc or not accession:
            continue
        year = int((filing_date or "0000")[:4] or 0)
        form_clean = form.upper()
        doc_year = infer_document_year(doc)
        if form_clean in ANNUAL_FORMS and doc_year:
            matching_fiscal_years = [doc_year] if doc_year in target_years else []
        else:
            matching_fiscal_years = [fy for fy in target_years if year in {fy, fy + 1}]
        annual_window = bool(matching_fiscal_years)
        ir_window = bool(matching_fiscal_years)
        priority = 0
        if form_clean in ANNUAL_FORMS and annual_window:
            priority = 3
        elif form_clean in IR_FORMS and ir_window:
            priority = 2
        elif form_clean in {"10-Q", "10-Q/A"} and ir_window:
            priority = 1
        if priority == 0:
            continue
        accession_no_dashes = accession.replace("-", "")
        cik_raw = str(submissions.get("cik", "")).lstrip("0")
        selected.append(
            {
                "form": form_clean,
                "accession": accession,
                "accession_no_dashes": accession_no_dashes,
                "filing_date": filing_date,
                "primary_doc": doc,
                "url": f"https://www.sec.gov/Archives/edgar/data/{cik_raw}/{accession_no_dashes}/{doc}",
                "priority": priority,
                "fiscal_year": str(max(matching_fiscal_years)) if matching_fiscal_years else "",
            }
        )
    selected = sorted(selected, key=lambda item: (item["priority"], item["filing_date"]), reverse=True)
    return selected[:max_filings]


def extract_table_candidates(
    ticker: str,
    cik: str,
    filing: dict[str, str],
    html: str,
    target_terms: list[str],
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    candidates = []
    tables = soup.find_all("table")
    for table_index, table in enumerate(tables[:300]):
        table_text = collapse_ws(table.get_text(" "))
        if not is_revenue_like_text(table_text):
            continue
        for tr in table.find_all("tr")[:120]:
            cells = [collapse_ws(cell.get_text(" ")) for cell in tr.find_all(["th", "td"])]
            if len(cells) < 2:
                continue
            row_text = " ".join(cells)
            if not row_text or not is_safe_revenue_row(row_text, table_text):
                continue
            label = row_label(cells)
            if not label or not any(live_text_score(label, term) >= 0.55 for term in target_terms):
                continue
            if is_non_revenue_unit_label(label):
                continue
            amount = extract_current_amount(cells, table_text)
            if amount is None or amount <= 0:
                continue
            candidates.append(
                {
                    "source_origin": "live_sec_filing_table",
                    "universe_row_id": "",
                    "ticker": ticker,
                    "fiscal_year": str(filing_fiscal_year_guess(filing)),
                    "name": clean_candidate_name(label),
                    "value": amount,
                    "currency": "USD",
                    "numeric_source_type": classify_live_source(f"{label} {table_text}"),
                    "source_url": filing["url"],
                    "table_label": collapse_ws(table_text[:700]),
                    "source_name": f"SEC {filing['form']} filing table",
                    "period_scope": "annual" if filing["form"] in ANNUAL_FORMS else "filing_table",
                    "filing_form": filing["form"],
                    "filing_date": filing["filing_date"],
                    "table_index": str(table_index),
                    "unit_scale": str(table_scale(table_text)),
                }
            )
    return candidates


def infer_document_year(doc: str) -> int | None:
    years = [int(year) for year in re.findall(r"(20\d{2})", doc or "")]
    for compact_date in re.findall(r"(?<!\d)(\d{6})(?!\d)", doc or ""):
        month = int(compact_date[:2])
        day = int(compact_date[2:4])
        year = int(compact_date[4:])
        if 1 <= month <= 12 and 1 <= day <= 31:
            years.append(2000 + year)
    years = [year for year in years if 2000 <= year <= 2035]
    if not years:
        return None
    return max(years)


def live_backfill_row(
    row: dict[str, str],
    candidates: list[dict[str, Any]],
    catalog_scores: dict[tuple[str, str, str], tuple[float, float]],
    universe_product_counts: Counter,
) -> dict[str, str]:
    if is_removed_row(row):
        return unresolved_result("Manual review marked this row as remove/reject; live search will not auto-fill it.")
    direct = choose_live_candidate(row, candidates, require_product_match=True)
    if direct and direct["match_score"] >= 0.90:
        return completed_result(
            row,
            direct,
            "direct_reported",
            direct["value"],
            direct["value"],
            direct["value"],
            "high",
            "Live SEC/IR numeric source directly matched product/service label.",
        )
    segment = choose_live_candidate(row, candidates, require_product_match=False)
    if segment and segment["match_score"] >= 0.74 and segment["numeric_source_type"] != "total_revenue":
        low, mid, high, allocation_note = allocate_segment_value(row, segment["value"], catalog_scores)
        source_type = segment.get("numeric_source_type", "")
        confidence = "medium" if segment["match_score"] >= 0.84 else "low"
        if source_type.startswith(("customer", "geographic")):
            confidence = "low"
            allocation_note += " Source is contextual, not direct product revenue."
        return completed_result(
            row,
            segment,
            "segment_allocated",
            low,
            mid,
            high,
            confidence,
            f"Live SEC/IR numeric source matched segment/category; {allocation_note}",
        )
    total = choose_live_total_candidate(row, candidates, universe_product_counts)
    if total:
        return completed_result(
            row,
            total,
            "segment_allocated",
            total["value"] * 0.75,
            total["value"],
            total["value"] * 1.25,
            "medium",
            "Live SEC total revenue found and universe row has a single product evidence row; conservative single-line allocation.",
        )
    return {
        "numeric_source_found": "false",
        "numeric_source_type": "",
        "numeric_source_name": "",
        "numeric_source_url": "",
        "numeric_source_table_label": "",
        "numeric_source_value": "",
        "numeric_source_currency": "",
        "source_match_confidence": "0.0000",
        "backfill_method": "needs_more_research",
        "backfilled_revenue_low": "",
        "backfilled_revenue_mid": "",
        "backfilled_revenue_high": "",
        "backfill_confidence_label": "needs_more_research",
        "backfill_note": "Live SEC/IR search did not find a sufficiently matched numeric source; unresolved rows remain needs_more_research.",
    }


def unresolved_result(note: str) -> dict[str, str]:
    return {
        "numeric_source_found": "false",
        "numeric_source_type": "",
        "numeric_source_name": "",
        "numeric_source_url": "",
        "numeric_source_table_label": "",
        "numeric_source_value": "",
        "numeric_source_currency": "",
        "source_match_confidence": "0.0000",
        "backfill_method": "needs_more_research",
        "backfilled_revenue_low": "",
        "backfilled_revenue_mid": "",
        "backfilled_revenue_high": "",
        "backfill_confidence_label": "needs_more_research",
        "backfill_note": note,
    }


def is_removed_row(row: dict[str, str]) -> bool:
    values = [row.get("reported_segment", ""), row.get("product_category", ""), row.get("product_family", ""), row.get("product_name", "")]
    return any(normalize_name(value) in {"remove", "reject", "rejected", "do not use"} for value in values)


def choose_live_candidate(row: dict[str, str], candidates: list[dict[str, Any]], require_product_match: bool) -> dict[str, Any] | None:
    scored = []
    for candidate in candidates:
        if candidate.get("ticker") != row.get("ticker"):
            continue
        if candidate.get("fiscal_year") and row.get("fiscal_year") and candidate.get("fiscal_year") != row.get("fiscal_year"):
            continue
        if require_product_match and candidate.get("numeric_source_type") not in {"product_revenue", "product_or_service_revenue"}:
            continue
        score = max_match_score(row, candidate, require_product_match)
        if score <= 0:
            continue
        item = dict(candidate)
        item["match_score"] = round(score, 4)
        scored.append(item)
    if not scored:
        return None
    return sorted(scored, key=lambda item: (item["match_score"], source_priority(item), item["value"]), reverse=True)[0]


def max_match_score(row: dict[str, str], candidate: dict[str, Any], require_product_match: bool) -> float:
    name = str(candidate.get("name", ""))
    if require_product_match:
        fields = [row.get("product_family", ""), row.get("product_name", "")]
    else:
        fields = [row.get("reported_segment", ""), row.get("product_category", "")]
        if not any(normalize_name(field) for field in fields):
            fields = [row.get("product_family", ""), row.get("product_name", "")]
    scorer = live_text_score if require_product_match else segment_equivalence_score
    scores = [scorer(name, field) for field in fields if field]
    return max(scores) if scores else 0.0


def choose_live_total_candidate(row: dict[str, str], candidates: list[dict[str, Any]], universe_product_counts: Counter) -> dict[str, Any] | None:
    if universe_product_counts.get(row.get("universe_row_id", ""), 0) != 1:
        return None
    for candidate in candidates:
        if candidate.get("ticker") == row.get("ticker") and candidate.get("fiscal_year") == row.get("fiscal_year") and candidate.get("numeric_source_type") == "total_revenue":
            item = dict(candidate)
            item["match_score"] = 0.70
            return item
    return None


def companyfacts_total_revenue(candidates: list[dict[str, Any]]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for candidate in candidates:
        if candidate.get("numeric_source_type") != "total_revenue":
            continue
        year = str(candidate.get("fiscal_year", ""))
        value = safe_float(candidate.get("value"))
        if not year or value is None or value <= 0:
            continue
        current = totals.get(year)
        if current is None or value > current:
            totals[year] = value
    return totals


def normalize_filing_candidate_units(candidates: list[dict[str, Any]], total_revenue_by_year: dict[str, float]) -> None:
    for candidate in candidates:
        if candidate.get("source_origin") != "live_sec_filing_table":
            continue
        value = safe_float(candidate.get("value"))
        if value is None or value <= 0:
            continue
        scale = safe_float(candidate.get("unit_scale"))
        if scale and scale > 1:
            continue
        total = total_revenue_by_year.get(str(candidate.get("fiscal_year", "")))
        if total:
            for factor in (1_000, 1_000_000):
                scaled = value * factor
                if 100_000 <= scaled <= total * 1.25:
                    candidate["value"] = scaled
                    candidate["table_label"] = f"{candidate.get('table_label', '')} [unit inferred by SEC total revenue cross-check: x{factor}]"
                    break


def row_terms(rows: list[dict[str, str]]) -> list[str]:
    terms = []
    for row in rows:
        for field in ["reported_segment", "product_category", "product_family", "product_name"]:
            value = row.get(field, "")
            if value and len(normalize_name(value)) >= 3:
                terms.append(value)
    return sorted(set(terms), key=len, reverse=True)


def is_revenue_like_text(text: str) -> bool:
    normalized = normalize_name(text)
    if any(block in normalized for block in ["cost of", "expense", "operating income", "gross profit", "ebitda", "assets", "liabilities"]):
        return False
    return any(term in normalized for term in ["revenue", "revenues", "net sales", "sales"])


def is_safe_revenue_row(row_text: str, table_text: str) -> bool:
    normalized = normalize_name(row_text)
    if any(block in normalized for block in ["cost of", "expense", "operating income", "gross profit", "ebitda", "margin", "assets", "liabilities"]):
        return False
    if not any(term in normalize_name(table_text) for term in ["revenue", "revenues", "net sales", "sales"]):
        return False
    return True


def is_non_revenue_unit_label(label: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", " ", (label or "").lower()).strip()
    normalized = re.sub(r"\s+", " ", normalized)
    unit_terms = {
        "mt",
        "metric ton",
        "metric tons",
        "tons",
        "tonnes",
        "kg",
        "kilograms",
        "units",
        "shipments",
        "volume",
        "wafers",
        "mw",
        "mwh",
        "gwh",
    }
    if any(term in normalized.split() for term in unit_terms):
        return not any(term in normalized for term in ["revenue", "revenues", "sales", "net sales"])
    return False


def classify_live_source(text: str, concept: str = "") -> str:
    normalized = normalize_name(text)
    if is_total_revenue_label(text, concept):
        return "total_revenue"
    if "customer" in normalized:
        return "customer_revenue"
    if any(term in normalized for term in ["geographic", "country", "region"]):
        return "geographic_revenue"
    if any(term in normalized for term in ["product", "service", "license", "licensing", "net sales", "sales"]):
        return "product_revenue"
    return "segment_revenue"


def is_total_revenue_label(text: str, concept: str = "") -> bool:
    normalized = normalize_name(text)
    concept_norm = normalize_name(concept)
    total_concepts = {
        "revenues",
        "salesrevenuenet",
        "revenuefromcontractwithcustomerexcludingassessedtax",
    }
    if concept_norm.replace(" ", "") in total_concepts:
        return True
    return normalized in {"revenue", "revenues", "sales", "net sales", "total revenue", "total revenues"} or "total revenue" in normalized


def live_text_score(left: str, right: str) -> float:
    score = text_similarity(left, right)
    left_acronym = acronym(left)
    right_acronym = acronym(right)
    left_norm = normalize_name(left)
    right_norm = normalize_name(right)
    if left_acronym and left_acronym == right_norm.replace(" ", ""):
        return max(score, 0.90)
    if right_acronym and right_acronym == left_norm.replace(" ", ""):
        return max(score, 0.90)
    return score


def segment_equivalence_score(left: str, right: str) -> float:
    left_norm = normalize_name(left)
    right_norm = normalize_name(right)
    if not left_norm or not right_norm:
        return 0.0
    if left_norm == right_norm:
        return 1.0
    left_acronym = acronym(left)
    right_acronym = acronym(right)
    if left_acronym and left_acronym == right_norm.replace(" ", ""):
        return 0.90
    if right_acronym and right_acronym == left_norm.replace(" ", ""):
        return 0.90
    left_tokens = set(left_norm.replace(" revenue", "").split())
    right_tokens = set(right_norm.replace(" revenue", "").split())
    if not left_tokens or not right_tokens:
        return 0.0
    overlap = len(left_tokens & right_tokens)
    coverage = overlap / min(len(left_tokens), len(right_tokens))
    jaccard = overlap / len(left_tokens | right_tokens)
    if coverage >= 0.85 and jaccard >= 0.50:
        return 0.82
    if jaccard >= 0.65:
        return 0.78
    return 0.0


def acronym(value: str) -> str:
    stopwords = {"and", "or", "of", "the", "a", "an", "to", "for", "with"}
    tokens = [token for token in normalize_name(value).split() if token not in stopwords]
    if len(tokens) < 2:
        return ""
    return "".join(token[0] for token in tokens)


def row_label(cells: list[str]) -> str:
    label_parts = []
    for cell in cells:
        if looks_numeric(cell):
            break
        cleaned = collapse_ws(cell)
        if cleaned:
            label_parts.append(cleaned)
    return clean_candidate_name(" ".join(label_parts[:4]))


def extract_current_amount(cells: list[str], table_text: str) -> float | None:
    for cell in cells:
        if not looks_numeric(cell):
            continue
        if "%" in cell:
            continue
        value = parse_number(cell)
        if value is None:
            continue
        if 1900 <= abs(value) <= 2035 and "." not in cell and "," not in cell:
            continue
        scale = table_scale(table_text)
        value *= scale
        if scale > 1 and value < 100_000:
            return None
        if scale == 1 and value < 1_000:
            continue
        return value
    return None


def table_scale(text: str) -> int:
    lowered = (text or "").lower()
    header = lowered[:500]
    if re.search(r"(in|amounts? in|dollars in|usd in|expressed in)[^.;:]{0,80}millions?\b", header):
        return 1_000_000
    if re.search(r"(in|amounts? in|dollars in|usd in|expressed in)[^.;:]{0,80}thousands?\b", header):
        return 1_000
    return 1


def looks_numeric(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    return bool(re.search(r"[$(]?\s*-?\d[\d,]*(?:\.\d+)?", text))


def parse_number(value: str) -> float | None:
    text = value.replace("$", "").replace(",", "").strip()
    negative = "(" in text and ")" in text
    text = text.replace("(", "").replace(")", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    number = float(match.group(0))
    return -number if negative else number


def filing_fiscal_year_guess(filing: dict[str, str]) -> int:
    if str(filing.get("fiscal_year", "")).isdigit():
        return int(filing["fiscal_year"])
    year = int((filing.get("filing_date") or "0000")[:4] or 0)
    if filing.get("form") in ANNUAL_FORMS and year:
        return year - 1
    return year


def fetch_json(url: str, cache_path: Path) -> dict[str, Any]:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists():
        try:
            import json

            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    response = requests.get(url, headers=SEC_HEADERS, timeout=30)
    time.sleep(0.12)
    if response.status_code != 200:
        return {}
    cache_path.write_text(response.text, encoding="utf-8")
    return response.json()


def fetch_text(url: str, cache_path: Path) -> str:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8", errors="ignore")
    response = requests.get(url, headers=SEC_HEADERS, timeout=45)
    time.sleep(0.12)
    if response.status_code != 200:
        return ""
    cache_path.write_text(response.text, encoding="utf-8")
    return response.text


def sec_accession_url(cik: str, accn: str) -> str:
    if not cik or not accn:
        return ""
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn.replace('-', '')}/"


def clean_candidate_name(value: str) -> str:
    text = re.sub(r"\s+", " ", value or "").strip(" -:\u200b")
    text = re.sub(r"^(table|note)\s+\d+[\s:.-]+", "", text, flags=re.I)
    text = re.sub(r"\s+\$$", "", text)
    return text[:220]


def collapse_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def dedupe_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best = {}
    for candidate in candidates:
        key = (
            candidate.get("ticker", ""),
            candidate.get("fiscal_year", ""),
            normalize_name(candidate.get("name", "")),
            round(float(candidate.get("value") or 0), 2),
            candidate.get("source_url", ""),
        )
        current = best.get(key)
        if current is None or source_priority(candidate) > source_priority(current):
            best[key] = candidate
    return list(best.values())


def live_candidate_fields() -> list[str]:
    return [
        "source_origin",
        "universe_row_id",
        "ticker",
        "fiscal_year",
        "name",
        "value",
        "currency",
        "numeric_source_type",
        "source_url",
        "table_label",
        "source_name",
        "period_scope",
        "filing_form",
        "filing_date",
        "table_index",
        "unit_scale",
        "fact_start",
        "fact_end",
        "frame",
    ]


def build_live_summary(
    targets: list[dict[str, str]],
    completed: list[dict[str, str]],
    unresolved: list[dict[str, str]],
    candidates: list[dict[str, Any]],
    errors: list[dict[str, str]],
) -> dict[str, Any]:
    return {
        "run_date": date.today().isoformat(),
        "input_rows": len(targets),
        "input_universe_rows": len({row.get("universe_row_id", "") for row in targets}),
        "input_tickers": len({row.get("ticker", "") for row in targets}),
        "live_candidates_loaded": len(candidates),
        "completed_rows": len(completed),
        "unresolved_rows": len(unresolved),
        "completed_rate": round(len(completed) / len(targets), 4) if targets else 0.0,
        "completed_by_method": dict(Counter(row.get("backfill_method", "") for row in completed)),
        "completed_by_confidence": dict(Counter(row.get("backfill_confidence_label", "") for row in completed)),
        "completed_by_numeric_source_type": dict(Counter(row.get("numeric_source_type", "") for row in completed)),
        "source_origin_counts": dict(Counter(candidate.get("source_origin", "") for candidate in candidates)),
        "errors": len(errors),
        "important_rule": "Live search keeps rows unresolved unless a matched numeric source is found. Text-only evidence never creates a number.",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run live SEC/IR numeric source search for unresolved product revenue rows.")
    parser.add_argument("--input-csv", default=str(DEFAULT_INPUT))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--max-filings-per-company", default="3")
    return parser


def main() -> None:
    summary = run_live_search(build_parser().parse_args())
    print("Live numeric source search complete.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
