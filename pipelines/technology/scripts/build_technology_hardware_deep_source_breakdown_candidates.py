"""Extract deep source-level revenue candidates from cached SEC filing tables.

This script is intentionally conservative: it creates candidate rows with source
links and confidence scores, but does not overwrite the model panel. SEC/XBRL
companyfacts remains the primary source-level time-series layer; these candidates
help identify additional source/product revenue disclosures in filing tables.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR


SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
INPUT_AUDIT_CSV = SECTOR_DIR / "outputs" / "completed_subsectors_audit_all_data.csv"
OUTPUT_DIR = SECTOR_DIR / "outputs" / "quarterly_revenue_prediction_dataset"
SEC_FILINGS_DIR = BASE_DIR / "data" / "raw" / "sec" / "filings"

CANDIDATE_CSV = OUTPUT_DIR / "technology_hardware_deep_source_breakdown_candidates.csv"
HIGH_CONFIDENCE_CSV = OUTPUT_DIR / "technology_hardware_deep_source_breakdown_high_confidence.csv"
QA_CSV = OUTPUT_DIR / "technology_hardware_deep_source_breakdown_qa.csv"

STOPWORDS = {
    "and",
    "business",
    "company",
    "consumer",
    "corporate",
    "customer",
    "customers",
    "net",
    "other",
    "product",
    "products",
    "revenue",
    "revenues",
    "sales",
    "segment",
    "service",
    "services",
    "source",
    "total",
}

GENERIC_SOURCE_NAMES = {
    "products",
    "product revenue",
    "products revenue",
    "services",
    "service revenue",
    "services revenue",
    "other",
    "other revenue",
}

MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

CANDIDATE_FIELDS = [
    "universe_row_id",
    "source_row_number",
    "ticker",
    "company_name",
    "source_subsector_code",
    "source_subsector_label",
    "active_universe_role",
    "source_rank",
    "source_name",
    "match_type",
    "confidence",
    "period_scope",
    "period_end",
    "period_label",
    "value_raw",
    "value_scaled",
    "unit",
    "scale",
    "form_type",
    "filing_date",
    "accession",
    "source_url",
    "local_file",
    "table_index",
    "row_index",
    "column_index",
    "row_label",
    "column_label",
]

QA_FIELDS = [
    "ticker",
    "company_name",
    "candidate_count",
    "quarterly_candidate_count",
    "annual_candidate_count",
    "semiannual_candidate_count",
    "unknown_period_candidate_count",
    "source_count_requested",
    "source_count_with_candidates",
    "forms_seen",
    "files_scanned",
]


def build_deep_source_breakdown_candidates() -> dict[str, Any]:
    """Build deep source-level revenue candidate CSVs from cached filing tables."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    contexts = load_contexts()
    contexts_by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for context in contexts:
        contexts_by_ticker[context["ticker"]].append(context)
    filings_by_ticker = discover_filing_files(contexts)
    candidates = []
    for ticker, ticker_contexts in contexts_by_ticker.items():
        for filing_path in filings_by_ticker.get(ticker, []):
            parsed_tables = parse_filing_tables(filing_path)
            for context in ticker_contexts:
                candidates.extend(extract_candidates_from_parsed_filing(context, filing_path, parsed_tables))
    candidates = dedupe_candidates(candidates)
    write_csv(CANDIDATE_CSV, candidates, CANDIDATE_FIELDS)
    high_confidence = high_confidence_candidates(candidates)
    write_csv(HIGH_CONFIDENCE_CSV, high_confidence, CANDIDATE_FIELDS)
    qa_rows = build_qa_rows(contexts, candidates, filings_by_ticker)
    write_csv(QA_CSV, qa_rows, QA_FIELDS)
    return {
        "context_row_count": len(contexts),
        "ticker_count": len({context["ticker"] for context in contexts}),
        "filing_file_count": sum(len(files) for files in filings_by_ticker.values()),
        "candidate_count": len(candidates),
        "high_confidence_candidate_count": len(high_confidence),
        "quarterly_candidate_count": sum(1 for row in candidates if row["period_scope"] == "quarterly"),
        "output": str(CANDIDATE_CSV),
        "high_confidence_output": str(HIGH_CONFIDENCE_CSV),
        "qa_output": str(QA_CSV),
    }


def load_contexts() -> list[dict[str, Any]]:
    """Load row/source context from the completed-subsector universe."""
    rows = load_csv(INPUT_AUDIT_CSV)
    contexts = []
    for index, row in enumerate(rows, start=1):
        sources = []
        for rank in range(1, 4):
            name = clean_source_name(row.get(f"source_{rank}_name"))
            if not name:
                continue
            tokens = semantic_tokens(name)
            if not tokens:
                continue
            sources.append({"rank": rank, "name": name, "tokens": tokens})
        if not sources:
            continue
        contexts.append(
            {
                "universe_row_id": f"{row.get('source_subsector_code', '')}:{clean(row.get('ticker')).upper()}:{index:04d}",
                "source_row_number": str(index),
                "ticker": clean(row.get("ticker")).upper(),
                "company_name": clean(row.get("company_name")),
                "source_subsector_code": clean(row.get("source_subsector_code")),
                "source_subsector_label": clean(row.get("source_subsector_label")),
                "active_universe_role": clean(row.get("active_universe_role")),
                "sec_cik": clean(row.get("sec_cik")),
                "sources": sources,
            }
        )
    return contexts


def discover_filing_files(contexts: list[dict[str, Any]]) -> dict[str, list[Path]]:
    """Find cached SEC filing HTML files for the tickers in scope."""
    output: dict[str, list[Path]] = {}
    for ticker in sorted({context["ticker"] for context in contexts}):
        folder = SEC_FILINGS_DIR / ticker
        if not folder.exists():
            output[ticker] = []
            continue
        files = sorted(folder.glob("*.htm"), key=lambda path: path.name, reverse=True)
        output[ticker] = files
    return output


def parse_filing_tables(filing_path: Path) -> list[dict[str, Any]]:
    """Parse one filing into reusable table matrices."""
    try:
        import pandas as pd

        tables = pd.read_html(str(filing_path))
    except Exception:
        return []
    parsed = []
    for table_index, table in enumerate(tables):
        table_text = normalize_space(table.to_string(index=False))
        table_text_lower = table_text.lower()
        if not any(marker in table_text_lower for marker in ["revenue", "revenues", "sales"]):
            continue
        matrix = dataframe_to_matrix(table)
        if not matrix:
            continue
        scale, unit = infer_scale_and_unit(table_text)
        parsed.append(
            {
                "table_index": table_index,
                "table_text_lower": table_text_lower,
                "matrix": matrix,
                "scale": scale,
                "unit": unit,
            }
        )
    return parsed


def extract_candidates_from_parsed_filing(
    context: dict[str, Any],
    filing_path: Path,
    parsed_tables: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Extract source revenue candidates from pre-parsed filing tables."""
    filing_meta = parse_filing_filename(context, filing_path)
    output = []
    for parsed in parsed_tables:
        for source in context["sources"]:
            if not source_tokens_present(source["tokens"], parsed["table_text_lower"]):
                continue
            output.extend(
                row_label_candidates(
                    context=context,
                    source=source,
                    filing_meta=filing_meta,
                    matrix=parsed["matrix"],
                    table_index=parsed["table_index"],
                    scale=parsed["scale"],
                    unit=parsed["unit"],
                )
            )
            output.extend(
                header_label_candidates(
                    context=context,
                    source=source,
                    filing_meta=filing_meta,
                    matrix=parsed["matrix"],
                    table_index=parsed["table_index"],
                    scale=parsed["scale"],
                    unit=parsed["unit"],
                )
            )
    return output


def row_label_candidates(
    *,
    context: dict[str, Any],
    source: dict[str, Any],
    filing_meta: dict[str, str],
    matrix: list[list[str]],
    table_index: int,
    scale: str,
    unit: str,
) -> list[dict[str, str]]:
    """Extract candidates where the source appears as a row label."""
    output = []
    for row_index, row in enumerate(matrix):
        row_label = normalize_space(" ".join(row[:4]))
        if not strong_token_match(source["tokens"], semantic_tokens(row_label)):
            continue
        for column_index, cell in enumerate(row[1:], start=1):
            value = parse_number(cell)
            if value is None:
                continue
            column_label = column_context(matrix, column_index, row_index)
            period_end = infer_period_end(column_label)
            period_scope = infer_period_scope(column_label, matrix)
            output.append(
                candidate_row(
                    context=context,
                    source=source,
                    filing_meta=filing_meta,
                    match_type="row_label_match",
                    confidence=confidence_for(period_scope, column_label, row_label),
                    period_scope=period_scope,
                    period_end=period_end,
                    period_label=column_label,
                    value_raw=cell,
                    value_scaled=scale_value(value, scale),
                    unit=unit,
                    scale=scale,
                    table_index=table_index,
                    row_index=row_index,
                    column_index=column_index,
                    row_label=row_label,
                    column_label=column_label,
                )
            )
    return output


def header_label_candidates(
    *,
    context: dict[str, Any],
    source: dict[str, Any],
    filing_meta: dict[str, str],
    matrix: list[list[str]],
    table_index: int,
    scale: str,
    unit: str,
) -> list[dict[str, str]]:
    """Extract candidates where the source appears as a column/header label."""
    output = []
    for column_index in range(1, max((len(row) for row in matrix), default=0)):
        column_label = column_context(matrix, column_index, min(8, len(matrix)))
        if not strong_token_match(source["tokens"], semantic_tokens(column_label)):
            continue
        for row_index, row in enumerate(matrix):
            row_label = normalize_space(" ".join(row[:4]))
            if not re.search(r"\b(revenue|revenues|net sales|sales)\b", row_label, flags=re.IGNORECASE):
                continue
            if column_index >= len(row):
                continue
            value = parse_number(row[column_index])
            if value is None:
                continue
            period_end = infer_period_end(column_label)
            period_scope = infer_period_scope(column_label, matrix)
            output.append(
                candidate_row(
                    context=context,
                    source=source,
                    filing_meta=filing_meta,
                    match_type="header_label_match",
                    confidence=confidence_for(period_scope, column_label, row_label),
                    period_scope=period_scope,
                    period_end=period_end,
                    period_label=column_label,
                    value_raw=row[column_index],
                    value_scaled=scale_value(value, scale),
                    unit=unit,
                    scale=scale,
                    table_index=table_index,
                    row_index=row_index,
                    column_index=column_index,
                    row_label=row_label,
                    column_label=column_label,
                )
            )
    return output


def candidate_row(**kwargs: Any) -> dict[str, str]:
    """Build one candidate row."""
    context = kwargs["context"]
    source = kwargs["source"]
    filing_meta = kwargs["filing_meta"]
    return {field: "" for field in CANDIDATE_FIELDS} | {
        "universe_row_id": context["universe_row_id"],
        "source_row_number": context["source_row_number"],
        "ticker": context["ticker"],
        "company_name": context["company_name"],
        "source_subsector_code": context["source_subsector_code"],
        "source_subsector_label": context["source_subsector_label"],
        "active_universe_role": context["active_universe_role"],
        "source_rank": str(source["rank"]),
        "source_name": source["name"],
        "match_type": kwargs["match_type"],
        "confidence": f"{kwargs['confidence']:.3f}",
        "period_scope": kwargs["period_scope"],
        "period_end": kwargs["period_end"],
        "period_label": kwargs["period_label"],
        "value_raw": kwargs["value_raw"],
        "value_scaled": value_text(kwargs["value_scaled"]),
        "unit": kwargs["unit"],
        "scale": kwargs["scale"],
        "form_type": filing_meta["form_type"],
        "filing_date": filing_meta["filing_date"],
        "accession": filing_meta["accession"],
        "source_url": filing_meta["source_url"],
        "local_file": filing_meta["local_file"],
        "table_index": str(kwargs["table_index"]),
        "row_index": str(kwargs["row_index"]),
        "column_index": str(kwargs["column_index"]),
        "row_label": kwargs["row_label"],
        "column_label": kwargs["column_label"],
    }


def build_qa_rows(
    contexts: list[dict[str, Any]],
    candidates: list[dict[str, str]],
    filings_by_ticker: dict[str, list[Path]],
) -> list[dict[str, str]]:
    """Build ticker-level QA for deep source candidates."""
    by_ticker: dict[str, list[dict[str, str]]] = defaultdict(list)
    context_by_ticker: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidates:
        by_ticker[row["ticker"]].append(row)
    for context in contexts:
        context_by_ticker[context["ticker"]].append(context)
    output = []
    for ticker, ticker_contexts in sorted(context_by_ticker.items()):
        rows = by_ticker.get(ticker, [])
        source_keys = {(row["source_row_number"], row["source_rank"]) for row in rows}
        source_count_requested = sum(len(context["sources"]) for context in ticker_contexts)
        forms_seen = sorted({parse_filing_filename(ticker_contexts[0], path)["form_type"] for path in filings_by_ticker.get(ticker, [])})
        scope_counts = Counter(row["period_scope"] for row in rows)
        output.append(
            {
                "ticker": ticker,
                "company_name": ticker_contexts[0]["company_name"],
                "candidate_count": str(len(rows)),
                "quarterly_candidate_count": str(scope_counts["quarterly"]),
                "annual_candidate_count": str(scope_counts["annual"]),
                "semiannual_candidate_count": str(scope_counts["semiannual"]),
                "unknown_period_candidate_count": str(scope_counts["unknown"]),
                "source_count_requested": str(source_count_requested),
                "source_count_with_candidates": str(len(source_keys)),
                "forms_seen": "; ".join(forms_seen),
                "files_scanned": str(len(filings_by_ticker.get(ticker, []))),
            }
        )
    return output


def dedupe_candidates(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Dedupe identical candidate rows."""
    seen = set()
    output = []
    for row in sorted(rows, key=candidate_sort_key):
        key = (
            row["universe_row_id"],
            row["source_rank"],
            row["period_scope"],
            row["period_end"],
            row["value_scaled"],
            row["accession"],
            row["table_index"],
            row["row_index"],
            row["column_index"],
        )
        if key in seen:
            continue
        seen.add(key)
        output.append(row)
    return output


def high_confidence_candidates(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return a conservative subset suitable for priority review."""
    output = []
    for row in rows:
        confidence = float(row.get("confidence") or 0)
        if confidence < 0.74:
            continue
        if row.get("period_scope") not in {"quarterly", "annual", "semiannual"}:
            continue
        if not row.get("period_end"):
            continue
        label_text = f"{row.get('row_label', '')} {row.get('column_label', '')}".lower()
        if any(marker in label_text for marker in ["%*", "%", "change", "margin", "growth", "units"]):
            continue
        if parse_number(row.get("value_raw")) is None:
            continue
        output.append(row)
    return output


def candidate_sort_key(row: dict[str, str]) -> tuple[str, str, str, str, str]:
    """Sort candidates stably."""
    return (
        row.get("ticker", ""),
        row.get("source_row_number", ""),
        row.get("source_rank", ""),
        row.get("period_end", ""),
        row.get("accession", ""),
    )


def dataframe_to_matrix(table: Any) -> list[list[str]]:
    """Convert a pandas dataframe with possible multi-index columns to a string matrix."""
    matrix = []
    columns = table.columns
    if any(isinstance(column, tuple) for column in columns):
        header_depth = max(len(column) if isinstance(column, tuple) else 1 for column in columns)
        for depth in range(header_depth):
            matrix.append([
                normalize_space(column[depth] if isinstance(column, tuple) and depth < len(column) else column)
                for column in columns
            ])
    else:
        matrix.append([normalize_space(column) for column in columns])
    for _, row in table.iterrows():
        matrix.append([normalize_space(cell) for cell in row.tolist()])
    return matrix


def column_context(matrix: list[list[str]], column_index: int, row_limit: int) -> str:
    """Build a compact context string for a table column."""
    values = []
    for row in matrix[: max(row_limit, 1)]:
        if column_index < len(row):
            value = normalize_space(row[column_index])
            if value and value.lower() != "nan":
                values.append(value)
    return " ".join(dict.fromkeys(values))


def infer_period_scope(label: str, matrix: list[list[str]]) -> str:
    """Infer whether a candidate is quarterly, annual, semiannual, YTD, or unknown."""
    text = f"{label} {' '.join(' '.join(row[:4]) for row in matrix[:8])}".lower()
    if "three months" in text or re.search(r"\bq[1-4]\b", text):
        return "quarterly"
    if "nine months" in text or "year to date" in text or "ytd" in text:
        return "ytd"
    if "six months" in text or re.search(r"\bh[12]\b", text):
        return "semiannual"
    if "year ended" in text or "fiscal year" in text:
        return "annual"
    return "unknown"


def infer_period_end(label: str) -> str:
    """Infer a period-end date from text."""
    text = normalize_space(label)
    date_match = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),\s+(\d{4})\b", text)
    if date_match:
        month, day, year = date_match.groups()
        try:
            return datetime.strptime(f"{month[:3]} {int(day)} {year}", "%b %d %Y").date().isoformat()
        except ValueError:
            return ""
    compact_match = re.search(r"\b([A-Za-z]{3,9})\.?\s+'(\d{2})\b", text)
    if compact_match:
        month, year = compact_match.groups()
        month_num = MONTHS.get(month[:3].lower())
        if month_num:
            full_year = 2000 + int(year)
            day = 30 if month_num in {4, 6, 9, 11} else 31
            if month_num == 2:
                day = 29 if full_year % 4 == 0 else 28
            return f"{full_year:04d}-{month_num:02d}-{day:02d}"
    return ""


def infer_scale_and_unit(table_text: str) -> tuple[str, str]:
    """Infer numeric scale and unit from table text."""
    text = table_text.lower()
    if "in billions" in text:
        scale = "billions"
    elif "in thousands" in text:
        scale = "thousands"
    elif "in millions" in text or "$ in millions" in text:
        scale = "millions"
    else:
        scale = "as_reported"
    unit = ""
    if "nt$" in text or "twd" in text:
        unit = "TWD"
    elif "€" in table_text or "eur" in text:
        unit = "EUR"
    elif "¥" in table_text or "jpy" in text:
        unit = "JPY"
    elif "sek" in text:
        unit = "SEK"
    elif "$" in table_text or "usd" in text:
        unit = "USD"
    return scale, unit


def scale_value(value: float, scale: str) -> float:
    """Scale numeric table values."""
    multiplier = {
        "billions": 1_000_000_000,
        "millions": 1_000_000,
        "thousands": 1_000,
    }.get(scale, 1)
    return value * multiplier


def confidence_for(period_scope: str, column_label: str, row_label: str) -> float:
    """Assign a conservative confidence score for a candidate extraction."""
    confidence = 0.55
    if period_scope == "quarterly":
        confidence += 0.25
    elif period_scope in {"annual", "semiannual"}:
        confidence += 0.12
    if infer_period_end(column_label):
        confidence += 0.08
    if re.search(r"\b(revenue|revenues|net sales|sales)\b", row_label, flags=re.IGNORECASE):
        confidence += 0.07
    return min(confidence, 0.95)


def source_tokens_present(source_tokens: set[str], table_text_lower: str) -> bool:
    """Return whether enough source tokens appear in the table text."""
    return len(source_tokens & semantic_tokens(table_text_lower)) >= max(1, min(2, len(source_tokens)))


def strong_token_match(source_tokens: set[str], candidate_tokens: set[str]) -> bool:
    """Return whether candidate text strongly matches a source name."""
    if not source_tokens or not candidate_tokens:
        return False
    overlap = len(source_tokens & candidate_tokens)
    return overlap >= max(1, min(2, len(source_tokens)))


def semantic_tokens(value: Any) -> set[str]:
    """Tokenize and normalize semantic words."""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", normalize_space(value))
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9]+", text.lower())
    return {singularize(token) for token in tokens if token not in STOPWORDS and len(token) >= 3}


def singularize(token: str) -> str:
    """Light singularization."""
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("s") and len(token) > 3:
        return token[:-1]
    return token


def parse_number(value: Any) -> float | None:
    """Parse table numeric values."""
    text = normalize_space(value)
    if not text or text.lower() in {"nan", "-", "—", "nm", "n/m"}:
        return None
    if "%" in text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace(",", "").replace("$", "").replace("€", "").replace("¥", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    value_float = float(match.group(0))
    return -value_float if negative else value_float


def parse_filing_filename(context: dict[str, Any], path: Path) -> dict[str, str]:
    """Parse local SEC filing filename metadata."""
    name = path.name
    match = re.match(r"(?P<form>[^_]+)_(?P<date>\d{4}-\d{2}-\d{2})_(?P<accession>\d+)", name)
    form_type = match.group("form") if match else ""
    filing_date = match.group("date") if match else ""
    accession = match.group("accession") if match else ""
    cik = str(context.get("sec_cik", "")).lstrip("0")
    source_url = ""
    if cik and accession:
        source_url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/"
    return {
        "form_type": form_type,
        "filing_date": filing_date,
        "accession": accession,
        "source_url": source_url,
        "local_file": str(path.relative_to(BASE_DIR)),
    }


def clean_source_name(value: Any) -> str:
    """Clean source names and remove generic placeholders."""
    text = clean(value)
    if not text or re.fullmatch(r"Source\s+\d+", text, flags=re.IGNORECASE):
        return ""
    text = re.sub(r"\([^)]*(?:USD|US\$|EUR|CNY|JPY|GBP|millions?|thousands?|%)[^)]*\)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:USD|US\$|EUR|CNY|JPY|GBP)\s*[-+]?\d[\d,]*(?:\.\d+)?\s*(?:millions?|thousands?|billion|bn|m)?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[-+]?\d[\d,]*(?:\.\d+)?\s*%\s*(?:of revenue)?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" -:;")
    if normalize_space(text).lower() in GENERIC_SOURCE_NAMES:
        return ""
    return text


def value_text(value: Any) -> str:
    """Format numeric value."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def normalize_space(value: Any) -> str:
    """Normalize whitespace."""
    return " ".join(str(value or "").replace("\ufeff", "").replace("_", " ").split())


def clean(value: Any) -> str:
    """Clean text."""
    return normalize_space(value).strip()


def load_csv(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """CLI entrypoint."""
    summary = build_deep_source_breakdown_candidates()
    print("Technology Hardware deep source-breakdown candidates written.")
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
