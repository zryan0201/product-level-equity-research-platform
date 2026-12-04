"""A fail-closed input gate for real units/net-ASP evidence, separate from reported revenue."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
import re

from .specific_product_revenue_evidence import compact, digest, source_document, validate_unit_asp_pair


def date_visible(value, quote):
    d = date.fromisoformat(value)
    choices = [value, f"{d:%B} {d.day}, {d.year}", f"{d:%b} {d.day}, {d.year}"]
    return any(compact(s) in compact(quote) for s in choices)


def validate_metric_source(row, manifest, scopes):
    scope = scopes.get(row.get("scope_id"))
    if not scope:
        raise ValueError("Unknown named product scope")
    entry = manifest.get(row.get("source_url"), {})
    if entry.get("status") != "ok" or entry.get("ticker") != scope["ticker"]:
        raise ValueError("No verified issuer-scoped official source cache entry")
    path = Path(entry.get("local_path") or "/nonexistent")
    if not path.is_file() or digest(path) != entry.get("sha256"):
        raise ValueError("Source file/hash mismatch")
    if row.get("source_local_path") and Path(row["source_local_path"]).resolve() != path.resolve():
        raise ValueError("Input source path differs from verified manifest")
    _, text, _ = source_document(path)
    quote = " ".join(row.get("evidence_quote", "").split())
    if not quote or quote not in text:
        raise ValueError("Exact metric quote not replayable")
    names = [scope["product_name"], *scope.get("aliases", [])]
    if not any(compact(n) in compact(quote) for n in names):
        raise ValueError("Product identity missing from metric quote")
    if not all(date_visible(row[k], quote) for k in ["period_start", "period_end"]):
        raise ValueError("Actual metric period not explicitly supported")
    geo = row.get("geography", "")
    if not geo or (geo == "worldwide" and not re.search(r"\bworldwide\b|\bglobal\b", quote, re.I)) or (geo != "worldwide" and compact(geo) not in compact(quote)):
        raise ValueError("Metric geography not supported")
    if re.search(r"forecast|expected|guidance|capacity|list price|retail price|MSRP|target|up to|hypothetical|illustrative|scenario|not actual|not realized", quote, re.I):
        raise ValueError("Non-realized units or price context")
    number = r"(?P<value>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>million|billion|thousand)?"
    if row.get("metric") == "units_sold":
        pattern = number + r"\s+units\s+(?:were\s+)?sold"
        if row.get("measurement_basis") != "realized_units_sold":
            raise ValueError("Units measurement basis mismatch")
    elif row.get("metric") == "realized_net_asp":
        pattern = r"(?:realized\s+net\s+(?:average\s+)?selling\s+price|realized\s+net\s+ASP)\s+(?:was\s+|of\s+)?\$" + number
        if row.get("measurement_basis") != "realized_net_selling_price" or row.get("currency") != "USD":
            raise ValueError("Price basis or currency mismatch")
        if not re.search(r"\bUSD\b|U\.S\. dollars", quote):
            raise ValueError("USD must be explicit in price evidence")
    else:
        raise ValueError("Unsupported metric")
    values = {Decimal(m["value"].replace(",", "")) * {None: 1, "thousand": 1000, "million": 1000000, "billion": 1000000000}[m["scale"].lower() if m["scale"] else None]
              for m in re.finditer(pattern, quote, re.I)}
    value = Decimal(str(row.get("value", "")))
    if not value.is_finite() or value < 0 or values != {value}:
        raise ValueError("Metric numeric value not uniquely tied to the source phrase")
    if any(row.get(k) not in {None, ""} for k in ["value_low", "value_high"]):
        raise ValueError("Uncertainty bounds need a separately validated source; input bounds are not trusted")
    return {**row, "source_validated": True, "source_sha256": entry["sha256"]}


def process_metric_inputs(rows, manifest, scopes):
    groups, issues, valid, estimates = defaultdict(list), [], [], []
    scope_map = {s["scope_id"]: s for s in scopes}
    for row in rows:
        try:
            verified = validate_metric_source(row, manifest, scope_map)
            valid.append(verified)
            groups[tuple(row[k] for k in ["scope_id", "period_start", "period_end", "geography"])].append(verified)
        except (ValueError, KeyError, OSError, ArithmeticError) as error:
            issues.append({"scope_id": row.get("scope_id", ""), "status": "rejected", "reason": str(error)})
    for key, group in groups.items():
        units = [r for r in group if r["metric"] == "units_sold"]
        prices = [r for r in group if r["metric"] == "realized_net_asp"]
        if len(units) != 1 or len(prices) != 1:
            issues.append({"scope_id": key[0], "status": "unresolved", "reason": "Missing or conflicting realized metric pair"})
            continue
        result = validate_unit_asp_pair(units[0], prices[0])
        estimates.append({**dict(zip(["scope_id", "period_start", "period_end", "geography"], key)), **result,
                          "unit_source_url": units[0]["source_url"], "asp_source_url": prices[0]["source_url"],
                          "currency": "USD", "direct_or_estimated": "estimated", "forecast_eligible": "no",
                          "manual_review_status": "review_recommended", "confidence_label": "low",
                          "note": "Arithmetic estimate only; accounting basis and uncertainty remain unverified. Not an official reported number."})
    return valid, estimates, issues
