"""Explicit issuer-specific XBRL scope maps, with shared context and unit checks."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

METRICS = {
    "us-gaap:GrossProfit": "Gross profit",
    "us-gaap:OperatingIncomeLoss": "Operating income / loss",
    "us-gaap:NetIncomeLoss": "Net income / loss",
    "us-gaap:NetCashProvidedByUsedInOperatingActivities": "Operating cash flow",
}


def iter_facts(config, sources, soups, concepts):
    for source in sources:
        if source["kind"] != "filing":
            continue
        soup = soups[source["id"]]
        contexts = {c.get("id"): c for c in soup.find_all("xbrli:context")}
        units = {u.get("id"): u.get_text(strip=True) for u in soup.find_all("xbrli:unit")}
        for fact in soup.find_all("ix:nonfraction"):
            if fact.get("name") not in concepts or units.get(fact.get("unitref")) != "iso4217:USD":
                continue
            c = contexts.get(fact.get("contextref"))
            if c is None or c.find("xbrldi:typedmember"):
                continue
            issuer = c.find("xbrli:identifier")
            if issuer is None or issuer.text.lstrip("0") != config["filing_extraction"]["cik"].lstrip("0"):
                raise ValueError("Issuer mismatch in mapped filing")
            start, end = c.find("xbrli:startdate"), c.find("xbrli:enddate")
            if not start or not end:
                continue
            days = (date.fromisoformat(end.text) - date.fromisoformat(start.text)).days + 1
            kind = "Q" if 75 <= days <= 106 else "FY" if 350 <= days <= 381 else None
            if not kind:
                continue
            if end.text > source["filed_at"] or source["filed_at"] > config["reviewed_at"]:
                raise ValueError("Invalid financial evidence chronology")
            dims = {d["dimension"]: d.get_text() for d in c.find_all("xbrldi:explicitmember")}
            value = Decimal(fact.get_text(strip=True).replace(",", "")) * Decimal(10) ** int(fact.get("scale", 0))
            if fact.get("sign") == "-":
                value = -value
            if not value.is_finite():
                raise ValueError("Nonfinite financial fact")
            decimals = fact.get("decimals", "INF")
            precision = float(Decimal(10) ** -int(decimals)) if decimals != "INF" else 0
            tr = fact.find_parent("tr")
            row = {"period_start": start.text, "period_end": end.text, "period_type": kind,
                   "fiscal_year": None, "currency": "USD", "revenue_amount": float(value),
                   "source_id": source["id"], "source_url": source["url"], "source_sha256": source["sha256"],
                   "source_filed_date": source["filed_at"], "source_type": "official_sec_filing",
                   "source_quote": tr.get_text(" ", strip=True)[:500] if tr else fact.get_text(),
                   "xbrl_concept": fact["name"], "xbrl_context": fact["contextref"],
                   "xbrl_axis": " | ".join(sorted(dims)) or None,
                   "xbrl_member": " | ".join(dims[k] for k in sorted(dims)) or None,
                   "dimensions": dims, "rounding_unit": precision, "lower_bound": None,
                   "value_qualifier": "reported_at_filing_precision", "method": "direct_reported_scope_xbrl",
                   "geography": "as_defined_by_reporting_scope", "customer_scope": "all_customers_as_reported",
                   "is_global_product_total": False, "forecast_eligible": False, "inherit_numeric_to_children": False}
            yield row


def select_consistent(rows, key_fields):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in key_fields)].append(row)
    selected = []
    for group in groups.values():
        if len({r["revenue_amount"] for r in group}) != 1:
            raise ValueError("Conflicting same-scope financial values; explicit vintage review required")
        selected.append(max(group, key=lambda r: (r["source_filed_date"], r["source_id"])))
    return sorted(selected, key=lambda r: (r["period_end"], r.get("name", "")))


def mapped_revenue(config, sources, soups):
    spec = config["filing_extraction"]
    rows = []
    for row in iter_facts(config, sources, soups, {spec["concept"]}):
        matches = [s for s in spec["scopes"] if row["dimensions"] in s["dimensions"]]
        if not matches:
            continue
        if len(matches) != 1 or row["revenue_amount"] < 0:
            raise ValueError("Ambiguous or negative mapped revenue")
        scope = matches[0]
        rows.append({**row, "scope_id": scope["id"], "name": scope["name"], "dimension": scope["dimension"],
                     "sales_scope": scope["dimension"], "scope_note": scope.get("note", "Reported scope, not an allocation to a named offering.")})
    rows = select_consistent(rows, ["scope_id", "period_start", "period_end", "currency"])
    if not rows or not any(r["dimension"] == "company" for r in rows):
        raise ValueError("No mapped company revenue")
    return rows


def financial_metrics(config, sources, soups):
    rows = [dict(r, name=METRICS[r["xbrl_concept"]]) for r in iter_facts(config, sources, soups, METRICS) if not r["dimensions"]]
    rows = select_consistent(rows, ["xbrl_concept", "period_start", "period_end", "currency"])
    return [{**{k:v for k,v in r.items() if k != "revenue_amount"}, "amount": r["revenue_amount"],
             "metric": r["xbrl_concept"], "method": "direct_reported_company_metric"} for r in rows]
