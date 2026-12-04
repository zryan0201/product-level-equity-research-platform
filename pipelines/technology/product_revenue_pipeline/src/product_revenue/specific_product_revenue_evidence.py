"""Official product revenue observations with explicit grain, period and sales scope.

This ledger is additive. A reported family or regional amount is never copied to a
child SKU or relabeled as worldwide revenue. Source discovery and name aliases are
configuration; numbers are always parsed from the underlying source.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .official_numeric_evidence_v2 import _inline_number, _local_tag_name, _parse_contexts, _parse_units, _qname_local, _is_revenue_concept
from .utils import read_csv


ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = ROOT / "product_revenue_pipeline/configs"
REVENUE_DIR = ROOT / "technology/outputs/product_revenue_intelligence_v2_shadow"
STRICT_PATH = ROOT / "technology/outputs/continuous_intelligence_v2_shadow/verified_specific_product_registry_llm_guarded.csv"
QUARTER_PANEL = ROOT / "technology/forecasting/technology_hardware_revenue_tables_for_teammates_20260521/tables/continuous_quarterly/technology_hardware_5y_quarterly_total_revenue_continuous.csv"
VERSION = "specific_revenue_evidence_v1"
MONEY = r"(?P<qual>approximately\s+|about\s+|more than\s+|over\s+|at least\s+|~\s*)?\$\s*(?P<amount>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>billion|million|thousand)"
BAD_CLAIM = re.compile(r"\b(?:expect(?:ed|s)?|forecast|outlook|guidance|would|could|projected|target(?:ing)?|anticipated|opportunity|potential|annual recurring|ARR|bookings|backlog|remaining performance|inventory charge|inventory reserve|gross profit)\b", re.I)
AMBIGUOUS_PERIOD = re.compile(r"\b(?:to date|under those licenses|since inception|lifetime|cumulatively)\b", re.I)
OBS_FIELDS = ["observation_id", "scope_id", "ticker", "company_name", "product_name", "granularity", "parent_scope_id",
              "linked_verified_product_ids", "period_type", "fiscal_year", "fiscal_period", "period_start", "period_end", "currency",
              "revenue_amount", "reported_lower_bound", "reported_upper_bound", "value_qualifier", "geography", "customer_scope",
              "sales_scope", "is_global_product_total", "method", "source_id", "source_type", "source_url", "source_path", "source_sha256",
              "source_filed_date", "source_page", "source_quote", "source_period_evidence", "matched_numeric_text", "xbrl_concept",
              "xbrl_axis", "xbrl_member", "xbrl_context", "company_period_total", "company_total_source", "reconciliation_status",
              "partition_status", "corroborating_source_count", "corroborating_source_urls", "confidence_label", "confidence_basis", "validation_status", "validation_notes",
              "display_policy", "forecast_eligible", "additivity_policy", "extractor_version"]


def compact(value):
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", value.lower())


def clean(value):
    return re.sub(r"\s+", " ", str(value)).strip()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def write_csv(path, rows, fields):
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def valid_period(start, end, kind):
    try:
        days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    except (ValueError, TypeError):
        return False
    return (60 <= days <= 130) if kind == "Q" else (330 <= days <= 400) if kind == "FY" else False


def filing_display_date(value):
    value = re.sub(r"\s+,", ",", clean(value))
    for fmt in ["%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%B %d %Y"]:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError("unrecognized filing display date")


def filing_fiscal_label(soup, period_end):
    focus = soup.find(lambda tag: str(tag.get("name", "")).lower() == "dei:documentfiscalyearfocus")
    document_end = soup.find(lambda tag: str(tag.get("name", "")).lower() == "dei:documentperiodenddate")
    if not focus or not document_end:
        return "", "No verified fiscal-year label; use actual period start/end."
    try:
        end = filing_display_date(document_end.get_text(" ", strip=True))
        focus_year = int(focus.get_text(strip=True))
        gap = end.year - date.fromisoformat(period_end).year
        if not 0 <= gap <= 2:
            raise ValueError("comparative year outside extraction window")
        highlights = set(re.findall(r"Highlights from Fiscal (20\d{2})\b", clean(soup.get_text(" ", strip=True)), re.I))
        if highlights == {str(end.year)}:
            return str(end.year - gap), f"Fiscal-year label from explicit current-year Highlights from Fiscal {end.year} heading; raw DEI focus={focus_year}. Comparatives retain actual context dates."
        if focus_year != end.year:
            return "", f"DEI fiscal-year focus {focus_year} differs from year-ended {end.year}; label left unresolved, use actual context dates."
        return str(focus_year - gap), "Fiscal label aligned from filing DEI focus and comparative annual context; actual dates are authoritative."
    except ValueError:
        return "", "Unrecognized fiscal-year metadata; use actual period start/end."


def source_document(path):
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        import fitz
        blocks = []
        with fitz.open(path) as document:
            for page in document:
                for block in page.get_text("blocks", sort=True):
                    if len(block) >= 5 and isinstance(block[4], str):
                        text = clean(block[4])
                        if text:
                            blocks.append({"text": text, "page": page.number + 1})
        return blocks, " ".join(r["text"] for r in blocks), None
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
    for tag in soup.find_all(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    blocks = []
    seen = set()
    for tag in soup.find_all(["p", "li", "div"]):
        if tag.name == "div" and tag.find(["p", "li", "div"]):
            continue
        value = clean(tag.get_text(" ", strip=True))
        if 20 <= len(value) <= 5000 and value not in seen:
            blocks.append({"text": value, "page": ""})
            seen.add(value)
    return blocks, clean(soup.get_text(" ", strip=True)), soup


def narrative_claims(text, scope):
    """Match the revenue noun and amount together, not the nearest dollar value."""
    aliases = sorted(scope.get("narrative_aliases", []), key=len, reverse=True)
    if not aliases:
        return []
    name = r"(?<![\w-])(?P<product>" + "|".join(re.escape(a).replace(r"\ ", r"\s+") for a in aliases) + r")(?![\w-])"
    patterns = [
        name + r"\s+(?:GPU\s+product\s+)?revenue(?:\s+to\s+(?P<geo>China))?\s+(?:(?P<verb>was|were|of|reached|totaled|exceeded|crosses)\s+)?" + MONEY,
        MONEY + r"\s+(?:of|in)\s+(?:unrestricted\s+)?" + name + r"\s+(?:revenue|sales)",
        r"(?:sale|sales)\s+of\s+" + MONEY + r"\s+of\s+" + name,
        name + r"\s+(?P<verb>surpassed|exceeded)\s+" + MONEY + r"\s+in\s+(?:annual\s+)?revenue",
    ]
    result, seen = [], set()
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.I):
            boundary = text.rfind(". ", 0, match.start())
            sentence_start = boundary + 2 if boundary >= 0 else 0
            sentence_end = text.find(". ", match.end())
            sentence_end = len(text) if sentence_end < 0 else sentence_end + 1
            sentence = text[sentence_start:sentence_end].strip()
            # Inventory charges may coexist with a later actual sales clause, so
            # assess the matched revenue phrase and forward-looking sentence scope.
            if BAD_CLAIM.search(sentence[:max(0, match.start() - sentence_start)]) and re.search(r"expect|forecast|outlook|guidance|would|could|projected|anticipated|annual recurring|ARR|bookings|backlog", sentence, re.I):
                continue
            if BAD_CLAIM.search(match.group(0)) or AMBIGUOUS_PERIOD.search(sentence):
                continue
            if re.search(r"\b(?:will|would|could|expected|forecast|projected|guidance|targeted|did not|not recognized|not recorded|not revenue|not actual)\b", sentence, re.I):
                continue
            amount = Decimal(match["amount"].replace(",", "")) * {"billion": Decimal(10**9), "million": Decimal(10**6), "thousand": Decimal(10**3)}[match["scale"].lower()]
            if amount < 0:
                continue
            qual = clean(match.groupdict().get("qual") or "").lower()
            if (match.groupdict().get("verb") or "").lower() in {"exceeded", "surpassed", "crosses"}:
                qual = "more than"
            lower = qual in {"more than", "over", "at least"}
            geography = match.groupdict().get("geo") or "worldwide_as_reported"
            customer = "all_customers_as_reported"
            if re.search(r"(?:outside of|outside) China", sentence, re.I):
                geography = "outside_China"
            elif re.search(r"\b(?:to|in) China\b|China-based", sentence, re.I):
                geography = "China"
            elif re.search(r"\b(?:sales|revenue)\s+(?:in|outside|from|to)\s+(?:the\s+)?[A-Z][a-z]", sentence):
                geography = "restricted_geography_needs_label_verification"
            if re.search(r"\ba[n]? (?:unrestricted )?customer\b", sentence, re.I):
                customer = "one_customer_only"
            elif re.search(r"\b(?:selected|certain|two|three|four|five|[0-9]+) customers\b", sentence, re.I):
                customer = "specified_customer_subset"
            key = str(amount), lower, geography, customer
            if key in seen:
                continue
            seen.add(key)
            result.append({"revenue_amount": "" if lower else float(amount),
                           "reported_lower_bound": float(amount) if lower else "", "reported_upper_bound": "",
                           "value_qualifier": "at_least" if qual == "at least" else "strict_lower_bound" if lower
                           else "approximately_reported" if qual else "reported_rounded",
                           "geography": geography, "customer_scope": customer,
                           "source_quote": sentence, "matched_numeric_text": match.group(0),
                           "sales_scope": "regional_or_customer_subset" if geography != "worldwide_as_reported" or customer != "all_customers_as_reported" else "entire_named_scope_as_reported",
                           "is_global_product_total": "yes" if geography == "worldwide_as_reported" and customer == "all_customers_as_reported" else "no"})
    return result


def claim_period_verified(source, block, claim):
    if re.search(r"last year|prior quarter|prior year|year.to.date|six months", claim["source_quote"], re.I):
        return False
    terms = [term for term in source.get("claim_period_terms", []) if term]
    if terms:
        return all(compact(term) in compact(block) for term in terms)
    # Only a single-quarter results paragraph can inherit the release period.
    # A document title alone is insufficient for a prior-year or outlook claim.
    return bool(source.get("single_quarter_results_context") and
                re.search(r"\bsecond quarter\b|\bQ2\b", block, re.I) and
                not re.search(r"last year|prior quarter|prior year|year.to.date|six months|first quarter|third quarter|outlook", claim["source_quote"], re.I))


def official_results_section(soup, heading):
    """Use only the list immediately after an explicit results heading, not outlook."""
    if soup is None or not heading:
        return []
    result = []
    for tag in soup.find_all(["p", "h2", "h3", "h4"]):
        title = clean(tag.get_text(" ", strip=True))
        if compact(heading) not in compact(title) or len(title) > len(heading) + 30:
            continue
        sibling = tag.find_next_sibling()
        if sibling is not None and sibling.name == "ul":
            body = clean(sibling.get_text(" ", strip=True))
            if len(body) <= 8000:
                result.append({"text": title + " " + body, "page": ""})
    return result


def validate_unit_asp_pair(units, asp):
    """Inputs must be independently source-validated before this arithmetic gate."""
    keys = ["scope_id", "period_start", "period_end", "geography"]
    if any(not units.get(k) or units.get(k) != asp.get(k) for k in keys):
        raise ValueError("unit/ASP product, period or geography mismatch")
    if units.get("metric") != "units_sold" or asp.get("metric") != "realized_net_asp":
        raise ValueError("capacity, shipment guidance and list prices are not realized units/ASP")
    if units.get("measurement_basis") != "realized_units_sold" or asp.get("measurement_basis") != "realized_net_selling_price":
        raise ValueError("measurement basis is not realized sales")
    if asp.get("currency") != "USD" or not all(row.get("source_validated") is True for row in (units, asp)):
        raise ValueError("independent source validation and USD ASP are required")
    u, a = Decimal(str(units["value"])), Decimal(str(asp["value"]))
    if not u.is_finite() or not a.is_finite() or min(u, a) < 0:
        raise ValueError("invalid or negative numeric inputs")
    result = {"method": "unit_x_realized_net_asp", "estimated_revenue_mid": float(u * a),
              "estimated_revenue_low": "", "estimated_revenue_high": "", "uncertainty_status": "not_quantified",
              "safe_for_core_numeric_display": "no"}
    if all(row.get(k) not in {None, ""} for row in (units, asp) for k in ("value_low", "value_high")):
        ul, uh, al, ah = [Decimal(str(v)) for v in (units["value_low"], units["value_high"], asp["value_low"], asp["value_high"])]
        if not all(v.is_finite() for v in (ul, uh, al, ah)) or not (0 <= ul <= u <= uh and 0 <= al <= a <= ah):
            raise ValueError("invalid sourced uncertainty bounds")
        result.update(estimated_revenue_low=float(ul * al), estimated_revenue_high=float(uh * ah),
                      uncertainty_status="sourced_input_bounds_propagated", safe_for_core_numeric_display="yes_as_estimate")
    return result


def replay_xbrl_fact(fact, soup, parsed=None):
    """Recheck the original context, issuer, unit, concept and scaled number."""
    if parsed is None:
        parsed = {}
    if not parsed:
        parsed.update(contexts=_parse_contexts(soup), units=_parse_units(soup), nodes=defaultdict(list))
        for node in soup.find_all(lambda tag: _local_tag_name(tag.name) == "nonfraction"):
            parsed["nodes"][node.get("contextref"), _qname_local(str(node.get("name", "")))].append(node)
    contexts, units = parsed["contexts"], parsed["units"]
    context = contexts.get(fact["context_id"], {})
    if context.get("period_start") != fact["period_start"] or context.get("period_end") != fact["period_end"]:
        raise ValueError("XBRL period mismatch")
    dims = context.get("dimensions", [])
    if len(dims) != 1 or dims[0].get("axis_name") != fact["axis_name"] or dims[0].get("member_name") != fact["member_name"]:
        raise ValueError("XBRL member or dimension scope mismatch")
    if not valid_period(fact["period_start"], fact["period_end"], fact["period_type"]):
        raise ValueError("nonstandard or unrecognized period")
    candidates = []
    for node in parsed["nodes"].get((fact["context_id"], fact["xbrl_concept"]), []):
        concept = _qname_local(str(node.get("name", "")))
        if (node.get("contextref") == fact["context_id"] and concept == fact["xbrl_concept"]
                and _is_revenue_concept(concept) and units.get(node.get("unitref", "")) == "USD"):
            candidates.append(node)
    values = {_inline_number(node) for node in candidates}
    value = float(fact["revenue_amount"])
    if values != {value} or value < 0 or value > float(fact["company_total_revenue"]) * 1.02:
        raise ValueError("XBRL value conflict or company-total ceiling violation")
    node = candidates[0]
    context_tag = soup.find(attrs={"id": fact["context_id"]})
    if context_tag and context_tag.find(lambda tag: _local_tag_name(tag.name) == "typedmember"):
        raise ValueError("unrecognized typed dimension must not be omitted from product scope")
    issuer = context_tag.find(lambda tag: _local_tag_name(tag.name) == "identifier") if context_tag else None
    if not issuer or compact(issuer.get_text()).lstrip("0") != compact(fact.get("sec_cik", "")).lstrip("0"):
        raise ValueError("XBRL issuer CIK mismatch")
    row = node.find_parent("tr") or node.parent
    return {"source_quote": clean(row.get_text(" ", strip=True)), "matched_numeric_text": node.get_text(" ", strip=True),
            "source_period_evidence": clean(str(context_tag))[:3000]}


def expand_comparative_facts(facts, lookup, *, include_quarters=False):
    """Read up to three annual reporting periods from the same cached filing.

    Only named, one-dimensional USD sales facts with an unambiguous undimensioned
    company total are eligible. Comparative facts retain their actual context dates.
    """
    by_path = defaultdict(list)
    for fact in facts:
        if (fact.get("ticker"), compact(fact.get("member_label", ""))) in lookup and fact.get("dimension_type") == "product_or_service":
            by_path[fact["source_local_path"]].append(fact)
    expanded, soups = [], {}
    total_concepts = {"RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"}
    existing = {(r["source_local_path"], r["context_id"], r["xbrl_concept"]) for r in facts}
    for path_text, source_facts in by_path.items():
        path = Path(path_text)
        if not path.is_file():
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
        soups[path] = soup
        contexts, units = _parse_contexts(soup), _parse_units(soup)
        latest_year = max(date.fromisoformat(r["period_end"]).year for r in source_facts)
        nodes = soup.find_all(lambda tag: _local_tag_name(tag.name) == "nonfraction")
        totals = defaultdict(set)
        for node in nodes:
            context = contexts.get(node.get("contextref"), {})
            value = _inline_number(node)
            if (context and not context["dimensions"] and _qname_local(str(node.get("name", ""))) in total_concepts
                    and units.get(node.get("unitref")) == "USD" and value is not None and value >= 0):
                totals[context["period_start"], context["period_end"]].add(value)
        for node in nodes:
            context_id = node.get("contextref", "")
            context = contexts.get(context_id, {})
            dims = context.get("dimensions", [])
            concept = _qname_local(str(node.get("name", "")))
            if len(dims) != 1 or not _is_revenue_concept(concept) or units.get(node.get("unitref")) != "USD":
                continue
            if (source_facts[0]["ticker"], compact(dims[0]["member_label"])) not in lookup:
                continue
            start, end = context["period_start"], context["period_end"]
            kind = "FY" if valid_period(start, end, "FY") else "Q" if include_quarters and valid_period(start, end, "Q") else ""
            if not kind or not latest_year - 2 <= date.fromisoformat(end).year <= latest_year:
                continue
            values = totals.get((start, end), set())
            value = _inline_number(node)
            key = path_text, context_id, concept
            if key in existing or len(values) != 1 or value is None:
                continue
            existing.add(key)
            expanded.append({**source_facts[0], **dims[0], "period_start": start, "period_end": end,
                             "period_type": kind, "context_id": context_id, "xbrl_concept": concept,
                             "revenue_amount": value, "company_total_revenue": next(iter(values)),
                             "partition_reconciliation_status": "individual_comparative_fact_not_an_exhaustive_partition"})
    return facts + expanded, soups


def historical_total(source, panel):
    eligible = [r for r in panel if r.get("ticker") == source["ticker"] and r.get("revenue_total_unit") == "USD"
                and r.get("strict_source_rank", "").startswith("A_sec_") and r.get("continuous_slot_status") == "source_backed"
                and r.get("source_url", "").startswith("https://www.sec.gov/Archives/")]
    by_end = defaultdict(list)
    for row in eligible:
        by_end[row["period_end"]].append(row)
    unique = {}
    for end, group in by_end.items():
        values = {float(r["revenue_total"]) for r in group if r.get("revenue_total")}
        if len(values) == 1:
            unique[end] = group[0]
    if source["period_type"] == "Q":
        row = unique.get(source["period_end"], {})
        return {"total_revenue": row["revenue_total"], "source_url": row["source_url"]} if row else {}
    quarters = [r for end, r in sorted(unique.items()) if source["period_start"] <= end <= source["period_end"]]
    if len(quarters) != 4 or quarters[-1]["period_end"] != source["period_end"]:
        return {}
    previous = date.fromisoformat(source["period_start"])
    for row in quarters:
        end = date.fromisoformat(row["period_end"])
        if not 60 <= (end - previous).days <= 110:
            return {}
        previous = end
    return {"total_revenue": sum(float(r["revenue_total"]) for r in quarters),
            "source_url": json.dumps(sorted({r["source_url"] for r in quarters}))}


def base_observation(scope, company):
    return {"scope_id": scope["scope_id"], "ticker": scope["ticker"], "company_name": company.get("company_name", ""),
            "product_name": scope["product_name"], "granularity": scope["granularity"], "parent_scope_id": scope.get("parent_scope_id", ""),
            "currency": "USD", "validation_status": "pass", "validation_notes": "", "forecast_eligible": "no_validated_product_forecast_model",
            "confidence_label": "high_for_disclosed_scope_only",
            "confidence_basis": "Explicit official numeric disclosure; source, period, name and sales scope verified. Not a calibrated probability or a claim of SKU precision.",
            "additivity_policy": "Do not sum overlapping scopes or time periods; never distribute a parent value to children.",
            "extractor_version": VERSION}


def observation_key(row):
    return tuple(str(row.get(k, "")) for k in ["scope_id", "period_start", "period_end", "period_type", "geography", "customer_scope"])


def consolidate(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[observation_key(row)].append(row)
    output, issues = [], []
    for key, group in sorted(groups.items()):
        values = {(r.get("revenue_amount", ""), r.get("reported_lower_bound", ""), r.get("value_qualifier", "")) for r in group}
        if len(values) > 1:
            issues.append({"ticker": group[0]["ticker"], "scope_id": group[0]["scope_id"], "issue": "conflicting_values_same_product_period_and_sales_scope", "detail": str(values)})
            continue
        chosen = sorted(group, key=lambda r: (r.get("source_type") != "official_filing_exhibit", r["source_url"]))[0].copy()
        urls = sorted({r["source_url"] for r in group})
        chosen.update(corroborating_source_count=len(urls), corroborating_source_urls=json.dumps(urls),
                      observation_id="revenue_" + hashlib.sha256("|".join(key).encode()).hexdigest()[:20])
        output.append(chosen)
    return output, issues


def build_specific_revenue_evidence(*, revenue_dir=REVENUE_DIR, output_dir=None,
                                    scope_config=None, source_config=None, strict_path=STRICT_PATH, quarter_panel=QUARTER_PANEL):
    revenue_dir = Path(revenue_dir)
    output = Path(output_dir) if output_dir else revenue_dir / "specific_product_revenue_evidence"
    scopes = load_json(Path(scope_config or CONFIG_DIR / "specific_revenue_scopes.json"))["scopes"]
    source_specs = load_json(Path(source_config or CONFIG_DIR / "specific_revenue_official_sources.json"))["sources"]
    companies = {r["ticker"]: r for r in read_csv(revenue_dir / "canonical_company_universe.csv")}
    strict = read_csv(Path(strict_path))
    protected_paths = [*revenue_dir.glob("*.csv"), Path(strict_path)]
    protected = {str(p): digest(p) for p in protected_paths if p.is_file()}
    scope_by_id = {r["scope_id"]: r for r in scopes}
    if len(scope_by_id) != len(scopes):
        raise ValueError("duplicate revenue scope IDs")
    lookup = {}
    for scope in scopes:
        for alias in [scope["product_name"], *scope.get("aliases", [])]:
            key = scope["ticker"], compact(alias)
            if key in lookup and lookup[key]["scope_id"] != scope["scope_id"]:
                raise ValueError("ambiguous product scope alias")
            lookup[key] = scope
    raw_rows, issues, traces = [], [], []
    facts = read_csv(revenue_dir / "official_dimensional_revenue_facts.csv") + read_csv(revenue_dir / "official_quarterly_dimensional_revenue_facts.csv")
    facts, soups = expand_comparative_facts(facts, lookup)
    for fact in facts:
        scope = lookup.get((fact["ticker"], compact(fact["member_label"])))
        if not scope or fact.get("dimension_type") != "product_or_service":
            continue
        try:
            path = Path(fact["source_local_path"])
            if not fact["source_url"].startswith("https://www.sec.gov/Archives/"):
                raise ValueError("source is not a verified SEC filing")
            if path not in soups:
                soups[path] = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
            evidence = replay_xbrl_fact(fact, soups[path])
            row = {**base_observation(scope, companies.get(scope["ticker"], {})), **evidence,
                   "period_type": fact["period_type"], "period_start": fact["period_start"], "period_end": fact["period_end"],
                   "fiscal_year": "", "fiscal_period": "FY" if fact["period_type"] == "FY" else "reported_quarter",
                   "revenue_amount": float(fact["revenue_amount"]), "reported_lower_bound": "", "reported_upper_bound": "",
                   "value_qualifier": "reported_at_filing_precision", "geography": "worldwide_as_reported",
                   "customer_scope": "all_customers_as_reported", "sales_scope": "entire_named_scope_as_reported", "is_global_product_total": "yes",
                   "method": "direct_reported_named_scope_xbrl", "source_id": fact.get("accession", ""), "source_type": "official_filing",
                   "source_url": fact["source_url"], "source_path": str(path), "source_sha256": digest(path),
                   "source_filed_date": fact["filing_date"], "source_page": "", "xbrl_concept": fact["xbrl_concept"],
                   "xbrl_axis": fact["axis_name"], "xbrl_member": fact["member_name"], "xbrl_context": fact["context_id"],
                   "company_period_total": float(fact["company_total_revenue"]), "company_total_source": fact["source_url"],
                   "reconciliation_status": "individual_reported_fact_below_company_total", "partition_status": fact.get("partition_reconciliation_status", "")}
            raw_rows.append(row)
        except (ValueError, OSError, KeyError, TypeError) as error:
            issues.append({"ticker": fact["ticker"], "scope_id": scope["scope_id"], "issue": "xbrl_evidence_rejected", "detail": str(error)})
    manifest = {r["source_url"]: r for r in read_csv(output / "source_manifest.csv")}
    total_rows = read_csv(revenue_dir / "official_annual_company_total_anchors.csv") + read_csv(revenue_dir / "official_quarterly_company_total_anchors.csv")
    totals = {(r["ticker"], r["period_start"], r["period_end"]): r for r in total_rows}
    historical_panel = read_csv(Path(quarter_panel)) if quarter_panel else []
    for source in source_specs:
        entry = manifest.get(source["source_url"], {})
        if entry.get("status") != "ok":
            issues.append({"ticker": source["ticker"], "scope_id": "", "issue": "official_source_not_cached", "detail": source["source_url"]})
            continue
        path = Path(entry["local_path"])
        if not path.is_file() or digest(path) != entry["sha256"]:
            issues.append({"ticker": source["ticker"], "scope_id": "", "issue": "source_hash_mismatch", "detail": source["source_url"]})
            continue
        blocks, document_text, document_soup = source_document(path)
        if source.get("results_section_heading"):
            blocks = official_results_section(document_soup, source["results_section_heading"])
        if not valid_period(source["period_start"], source["period_end"], source["period_type"]) or not all(compact(v) in compact(document_text) for v in source["period_phrases"]):
            issues.append({"ticker": source["ticker"], "scope_id": "", "issue": "document_period_not_verified", "detail": source["source_id"]})
            continue
        for scope_id in source["scope_ids"]:
            scope = scope_by_id[scope_id]
            for block in blocks:
                claims = narrative_claims(block["text"], scope)
                for claim in claims:
                    period_context = block["text"]
                    explicit_period = claim_period_verified(source, period_context, claim)
                    if not explicit_period:
                        issues.append({"ticker": source["ticker"], "scope_id": scope_id, "issue": "claim_period_ambiguous", "detail": claim["source_quote"]})
                        continue
                    if not claim["source_quote"] or claim["source_quote"] not in document_text:
                        # PDF block order and punctuation have already been normalized.
                        issues.append({"ticker": source["ticker"], "scope_id": scope_id, "issue": "quote_not_replayable", "detail": claim["source_quote"]})
                        continue
                    total = totals.get((source["ticker"], source["period_start"], source["period_end"]), {}) or historical_total(source, historical_panel)
                    value = claim["revenue_amount"] if claim["revenue_amount"] != "" else claim["reported_lower_bound"]
                    if total and float(value) > float(total["total_revenue"]) * 1.02:
                        issues.append({"ticker": source["ticker"], "scope_id": scope_id, "issue": "revenue_exceeds_same_period_total", "detail": str(value)})
                        continue
                    row = {**base_observation(scope, companies.get(scope["ticker"], {})), **claim,
                           **{k: source[k] for k in ["period_type", "fiscal_year", "fiscal_period", "period_start", "period_end", "source_id", "source_url", "source_type"]},
                           "method": "direct_reported_named_scope_narrative", "source_path": str(path), "source_sha256": entry["sha256"],
                           "source_filed_date": source["filing_date"], "source_page": block["page"],
                           "source_period_evidence": " | ".join(source["period_phrases"] + source.get("claim_period_terms", [])),
                           "company_period_total": total.get("total_revenue", ""), "company_total_source": total.get("source_url", ""),
                           "reconciliation_status": "below_same_period_company_total" if total else "explicit_official_statement_parent_total_not_loaded",
                           "partition_status": "partial_disclosure_not_an_exhaustive_partition"}
                    raw_rows.append(row)
    observations, conflicts = consolidate(raw_rows)
    issues.extend(conflicts)
    for row in observations:
        scope = scope_by_id[row["scope_id"]]
        aliases = {compact(v) for v in [scope["product_name"], *scope.get("aliases", [])]}
        row["linked_verified_product_ids"] = json.dumps(sorted({p["verified_product_id"] for p in strict if p["ticker"] == row["ticker"] and compact(p["product_name"]) in aliases}))
        row["display_policy"] = "show_only_with_product_grain_period_and_sales_scope; do_not_inherit_to_children"
        if row.get("xbrl_context"):
            soup = soups[Path(row["source_path"])]
            if row["period_type"] == "FY":
                row["fiscal_year"], row["validation_notes"] = filing_fiscal_label(soup, row["period_end"])
        traces.extend({"observation_id": row["observation_id"], **r} for r in raw_rows if observation_key(r) == observation_key(row))
    by_scope = defaultdict(list)
    for row in observations:
        by_scope[row["scope_id"]].append(row)
    link_rows = []
    for scope in scopes:
        for row in by_scope[scope["scope_id"]]:
            for product_id in json.loads(row["linked_verified_product_ids"]):
                link_rows.append({"verified_product_id": product_id, "scope_id": scope["scope_id"], "observation_id": row["observation_id"],
                                  "relationship": "same_named_reporting_scope", "inherit_numeric_to_children": "no"})
    queue = []
    linked_ids = {r["verified_product_id"] for r in link_rows}
    for product in strict:
        if product["verified_product_id"] not in linked_ids:
            queue.append({"ticker": product["ticker"], "verified_product_id": product["verified_product_id"], "product_name": product["product_name"],
                          "next_action": "search_official_product_revenue_or_realized_units_and_net_ASP",
                          "reason": "No direct same-scope numeric observation. Parent revenue must not be assigned automatically."})
    unchanged = protected == {p: digest(Path(p)) for p in protected}
    checks = [
        ("original_revenue_and_product_inputs_unchanged", unchanged),
        ("unique_observation_business_keys", len(observations) == len({observation_key(r) for r in observations})),
        ("source_trace_on_every_observation", all(r.get("source_url", "").startswith("https://") and r.get("source_quote") and r.get("source_sha256") for r in observations)),
        ("periods_explicit_and_standard", all(valid_period(r["period_start"], r["period_end"], r["period_type"]) for r in observations)),
        ("lower_bounds_not_relabelled_as_points", all(r["revenue_amount"] == "" for r in observations if r["value_qualifier"] in {"strict_lower_bound", "at_least"})),
        ("no_geographic_or_customer_subset_promoted_to_global", all(r["is_global_product_total"] == "no" for r in observations if r["sales_scope"] == "regional_or_customer_subset")),
        ("no_child_revenue_inheritance", all(r["inherit_numeric_to_children"] == "no" for r in link_rows)),
        ("source_values_not_from_text_weight_allocation", all(r["method"].startswith("direct_reported_named_scope") for r in observations)),
        ("source_hashes_reverified", all(digest(Path(r["source_path"])) == r["source_sha256"] for r in observations)),
        ("same_period_total_present_and_not_exceeded", all(r.get("company_period_total") not in {None, ""} and
            float(r["revenue_amount"] if r["revenue_amount"] != "" else r["reported_lower_bound"]) <= float(r["company_period_total"]) * 1.02 for r in observations)),
        ("nonnegative_finite_official_values", all(Decimal(str(v)).is_finite() and Decimal(str(v)) >= 0
            for r in observations for v in [r["revenue_amount"], r["reported_lower_bound"]] if v != "")),
        ("links_reference_real_observations_and_products", all(r["observation_id"] in {o["observation_id"] for o in observations}
            and r["verified_product_id"] in {p["verified_product_id"] for p in strict} for r in link_rows)),
    ]
    write_csv(output / "specific_product_revenue_observations.csv", observations, OBS_FIELDS)
    write_csv(output / "numeric_source_evidence.csv", traces, OBS_FIELDS)
    write_csv(output / "product_revenue_links.csv", link_rows, ["verified_product_id", "scope_id", "observation_id", "relationship", "inherit_numeric_to_children"])
    write_csv(output / "numeric_evidence_issues.csv", issues, ["ticker", "scope_id", "issue", "detail"])
    write_csv(output / "specific_revenue_research_queue.csv", queue, ["ticker", "verified_product_id", "product_name", "next_action", "reason"])
    write_csv(output / "validation_report.csv", [{"check": n, "status": "pass" if p else "fail"} for n, p in checks], ["check", "status"])
    write_json(output / "product_revenue_drilldown.json", {"numeric_inheritance": "forbidden", "companies": [
        {"ticker": ticker, "company_name": companies.get(ticker, {}).get("company_name", ""), "revenue_scopes": [
            {**scope, "observations": by_scope[scope["scope_id"]]} for scope in scopes if scope["ticker"] == ticker]}
        for ticker in sorted({s["ticker"] for s in scopes})]})
    summary = {"status": "pass" if all(p for _, p in checks) else "fail", "generated_at": datetime.now(timezone.utc).isoformat(),
               "extractor_version": VERSION, "paid_llm_calls": 0, "configured_named_scopes": len(scopes),
               "implementation_sha256": digest(Path(__file__)),
               "scope_config_sha256": digest(Path(scope_config or CONFIG_DIR / "specific_revenue_scopes.json")),
               "source_config_sha256": digest(Path(source_config or CONFIG_DIR / "specific_revenue_official_sources.json")),
               "scopes_with_numeric_observations": len({r["scope_id"] for r in observations}),
               "companies_with_numeric_observations": len({r["ticker"] for r in observations}), "observation_count": len(observations),
               "point_or_rounded_observations": sum(r["revenue_amount"] != "" for r in observations),
               "lower_bound_observations": sum(r["reported_lower_bound"] != "" for r in observations),
               "observations_by_granularity": dict(Counter(r["granularity"] for r in observations)),
               "new_live_narrative_observations": sum(r["method"].endswith("_narrative") for r in observations),
               "cached_xbrl_observations": sum(r["method"].endswith("_xbrl") for r in observations),
               "specific_model_global_total_observations": sum(r["granularity"] == "specific_model" and r["is_global_product_total"] == "yes" for r in observations),
               "specific_model_scoped_observations": sum(r["granularity"] == "specific_model" and r["is_global_product_total"] == "no" for r in observations),
               "independently_estimated_observations": 0, "unit_ASP_status": "no_validated_realized_units_and_ASP_pairs_loaded; no invented estimates",
               "distinct_existing_product_ids_linked": len(linked_ids), "research_queue_rows": len(queue), "issue_counts": dict(Counter(r["issue"] for r in issues)),
               "required_checks": len(checks), "required_failures": sum(not p for _, p in checks), "input_hashes": protected,
               "legacy_core_table_overwritten": False, "production_promoted": False,
               "interpretation": "New observations are a separate product-scope ledger, not newly precise values for every legacy SKU. Named family, bundle, region and customer boundaries remain explicit."}
    write_json(output / "run_summary.json", summary)
    return summary
