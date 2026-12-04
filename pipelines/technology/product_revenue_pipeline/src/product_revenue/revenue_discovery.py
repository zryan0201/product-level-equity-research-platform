"""Conservative discovery and identity gates for the additive revenue ledger."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .specific_product_revenue_evidence import compact
from .specific_product_revenue_evidence import clean, digest, source_document
from pathlib import Path


GENERIC = re.compile(
    r"^(?:hardware|software|services?|products?|other|subscription|maintenance|"
    r"professional services|cloud services|support|license|licenses|manufacturing|"
    r"consumer|industrial|automotive|semiconductors?|saas|platform|solutions|"
    r"product and service other|subscription and circulation)$", re.I)


def product_aliases(product):
    aliases = product.get("aliases", "")
    if isinstance(aliases, str):
        try:
            aliases = json.loads(aliases) if aliases.startswith("[") else aliases.split("|")
        except json.JSONDecodeError:
            aliases = []
    return {compact(v) for v in [product.get("product_name", ""), *(aliases or [])] if isinstance(v, str) and v.strip()}


def discover_scopes(facts, strict, legacy, initial, rules):
    """Exact matches nominate a reporting scope, never allocate its revenue.

    Legacy catalog matches alone are review candidates. Auto-discovery requires
    the stricter product registry and an unambiguous non-generic label.
    """
    scopes = {s["scope_id"]: dict(s, discovery_method="existing_reviewed_rule") for s in initial}
    scopes.update({s["scope_id"]: dict(s, discovery_method="explicit_name_grain_rule") for s in rules})
    lookup = {(s["ticker"], compact(a)): s for s in scopes.values() for a in [s["product_name"], *s.get("aliases", [])]}
    index, legacy_index = defaultdict(list), defaultdict(list)
    for product in strict:
        for alias in product_aliases(product):
            index[product["ticker"], alias].append(product)
    for product in legacy:
        if product.get("entity_cleaning_decision") == "keep":
            for field in ["entity_name", "normalized_entity_name", "cleaned_entity_name"]:
                if product.get(field):
                    legacy_index[product["ticker"], compact(product[field])].append(product)
    candidates, seen = [], set()
    for fact in facts:
        key = fact["ticker"], compact(fact["member_label"])
        if key in seen:
            continue
        seen.add(key)
        scope = lookup.get(key)
        matches = {p["verified_product_id"]: p for p in index[key]}
        decision = "unresolved_reporting_label"
        if fact.get("dimension_type") != "product_or_service":
            decision = "context_only_not_product_dimension"
        elif scope:
            decision = "accepted_name_rule_pending_source_replay"
        elif GENERIC.fullmatch(fact["member_label"].strip()):
            decision = "generic_category_not_named_product"
        elif len(matches) == 1:
            product = next(iter(matches.values()))
            if str(product.get("official_source_verified", "")).lower() in {"true", "yes", "1"}:
                sid = fact["ticker"] + ":discovered_" + hashlib.sha256(key[1].encode()).hexdigest()[:16]
                scope = {"ticker": fact["ticker"], "scope_id": sid,
                         "product_name": product["product_name"], "granularity": "named_reporting_scope",
                         "aliases": [fact["member_label"]], "discovery_method": "exact_strict_registry_identity",
                         "scope_note": "Same named reporting scope; does not establish individual SKU revenue."}
                scopes[sid] = scope
                lookup[key] = scope
                decision = "auto_named_scope_pending_source_replay"
        elif len(matches) > 1:
            decision = "ambiguous_identity_review"
        if decision == "unresolved_reporting_label" and legacy_index[key]:
            decision = "legacy_name_match_requires_grain_verification"
        candidates.append({"ticker": fact["ticker"], "member_label": fact["member_label"],
                           "dimension_type": fact.get("dimension_type", ""), "decision": decision,
                           "scope_id": scope["scope_id"] if scope and fact.get("dimension_type") == "product_or_service" else "",
                           "strict_matches": len(matches), "legacy_matches": len(legacy_index[key]),
                           "source_url": fact["source_url"], "numeric_status": "requires_raw_source_replay"})
    return sorted(scopes.values(), key=lambda s: s["scope_id"]), candidates


def discover_ir_links(html, owner_url, ticker):
    """Follow observed same-host official links; no guessed URLs or site-wide crawl."""
    rows, seen = [], set()
    owner_host = urlparse(owner_url).hostname
    for anchor in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = urljoin(owner_url, anchor["href"]).split("#")[0]
        parsed = urlparse(url)
        label = anchor.get_text(" ", strip=True)
        if (parsed.scheme != "https" or parsed.hostname != owner_host or parsed.username
                or url in seen or url == owner_url):
            continue
        if not re.search(r"earnings|financial.results|annual.report|10-k|10-q|quarter.*results", label + " " + parsed.path, re.I):
            continue
        seen.add(url)
        rows.append({"ticker": ticker, "source_url": url, "owner_url": owner_url,
                     "parent_source_url": owner_url, "discovery_label": label[:250],
                     "status": "discovered_not_numerically_verified"})
    return sorted(rows, key=lambda r: r["source_url"], reverse=True)


def build_identity_links(observations, scopes, products, companies):
    by_id = {s["scope_id"]: s for s in scopes}
    company_map = {c["ticker"]: c for c in companies}
    links = []
    for obs in observations:
        scope = by_id[obs["scope_id"]]
        scope_aliases = {compact(v) for v in [scope["product_name"], *scope.get("aliases", [])]}
        for product in products:
            if product["ticker"] == obs["ticker"] and product_aliases(product) & scope_aliases:
                links.append({"verified_product_id": product["verified_product_id"], "scope_id": obs["scope_id"],
                              "observation_id": obs["observation_id"], "ticker": obs["ticker"],
                              "relationship": "same_named_reporting_scope", "inherit_numeric_to_children": "no",
                              "company_scope_status": company_map.get(obs["ticker"], {}).get("effective_scope_status", ""),
                              "method": "exact_ticker_scoped_name_or_registry_alias"})
    return links


def version_rows(facts):
    result = []
    for fact in facts:
        key = "|".join(str(fact.get(k, "")) for k in ["ticker", "member_name", "period_start", "period_end", "accession", "context_id", "xbrl_concept"])
        result.append({"source_fact_version_id": hashlib.sha256(key.encode()).hexdigest()[:24], **fact,
                       "availability_date": fact.get("filing_date", ""),
                       "version_policy": "retain_filing_versions; conflicting_amounts_quarantined; not_an_asof_training_panel"})
    return result


def official_ir_total(source, entry):
    """First quarter column only when the entire explicit column header is proven."""
    if not source.get("total_table_period_header") or entry.get("status") != "ok":
        return None
    path = Path(entry["local_path"])
    if not path.is_file() or digest(path) != entry["sha256"]:
        raise ValueError("IR total source hash mismatch")
    _, text, soup = source_document(path)
    if not all(compact(p) in compact(text) for p in source["period_phrases"]):
        raise ValueError("IR total period not verified")
    values, quotes = set(), []
    for table in soup.find_all("table"):
        contents = clean(table.get_text(" ", strip=True))
        if ("CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS" not in contents
                or source["total_table_period_header"] not in contents
                or source["total_table_unit"] not in contents):
            continue
        for tr in table.find_all("tr"):
            row_text = clean(tr.get_text(" ", strip=True))
            match = re.fullmatch(r"Revenue \$ ([\d,]+) \$ ([\d,]+) \$ ([\d,]+) \$ ([\d,]+)", row_text)
            if match:
                values.add(float(match[1].replace(",", "")) * 1000)
                quotes.append(row_text)
    if len(values) != 1:
        raise ValueError("IR total current-quarter column ambiguous or unsupported")
    return {"ticker": source["ticker"], "period_start": source["period_start"], "period_end": source["period_end"],
            "period_type": source["period_type"], "total_revenue": next(iter(values)), "currency": "USD",
            "source_url": source["source_url"], "source_local_path": str(path), "source_sha256": entry["sha256"],
            "source_quote": quotes[0], "source_period_evidence": source["total_table_period_header"],
            "source_type": "official_earnings_release", "currency_basis": source["total_table_currency_basis"]}
