"""Conservative same-document revenue-share calculations, never parent allocations.

Ranges are sensitivity to assumed nearest-unit rounding of both published inputs,
not statistical confidence intervals. Names and periods are not propagated.
"""

import csv
from datetime import date, datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .specific_product_revenue_evidence import digest, write_csv, write_json

METHOD = "reported_share_x_reported_parent"
ASSUMPTION = ("Assumes both published inputs were rounded to the nearest displayed unit; "
              "range is rounding sensitivity, not a confidence interval or a reported revenue range.")


def clean(text):
    return " ".join(text.split())


def calculate(parent_text, scale_text, share_text):
    scale = {"million": Decimal(10) ** 6, "billion": Decimal(10) ** 9}[scale_text.lower()]
    parent, share = Decimal(parent_text), Decimal(share_text)
    if not parent.is_finite() or not share.is_finite() or parent <= 0 or not 0 < share < 100:
        raise ValueError("Invalid revenue or share")
    parent_step = Decimal(10) ** parent.as_tuple().exponent * scale
    share_step = Decimal(10) ** share.as_tuple().exponent
    amount = parent * scale
    low = max(Decimal(0), amount - parent_step / 2) * max(Decimal(0), share - share_step / 2) / 100
    high = (amount + parent_step / 2) * min(Decimal(100), share + share_step / 2) / 100
    mid = amount * share / 100
    return {"reported_parent_revenue": float(amount), "reported_share_percent": float(share),
            "parent_rounding_unit_usd": float(parent_step), "share_rounding_unit_percentage_points": float(share_step),
            "estimated_revenue_low": float(low), "estimated_revenue_mid": float(mid), "estimated_revenue_high": float(high)}


def parse_paragraph(text, parent_name, product_name, other_names):
    # Binding is local to one sentence, explicitly anchored to the named denominator.
    if re.search(r"\b(expect\w*|forecast\w*|guidance|project\w*|will|would|could|prior quarter|last year|year.to.date)\b", text, re.I):
        return None
    parent = re.findall(re.escape(parent_name) + r" revenue was \$(\d+(?:\.\d+)?) (million|billion)\b", text, re.I)
    if not parent:
        return None
    if len(set(parent)) != 1:
        raise ValueError("Conflicting parent revenue in paragraph")
    pattern = (r"\b" + re.escape(product_name) + r"\b(?P<bridge>[^.!?;]{0,180}?)"
               r"\b(?:represented|represents) (?P<share>\d+(?:\.\d+)?)% of (?:total )?" + re.escape(parent_name) + r" revenue\b")
    matches = []
    for match in re.finditer(pattern, text, re.I):
        if any(re.search(r"\b" + re.escape(n) + r"\b", match["bridge"], re.I) for n in other_names if n != product_name):
            continue
        if re.search(r"\b(?:combined|together|including|and|or)\b", match["bridge"], re.I):
            continue
        matches.append(match["share"])
    if not matches:
        return None
    if len(set(matches)) != 1:
        raise ValueError("Conflicting shares in paragraph")
    return calculate(*parent[0], matches[0])


def extract_document(path, source, products):
    products = [p for p in products if p["scope_id"].split(":", 1)[0] == source["ticker"]]
    if not products:
        raise ValueError("No issuer-specific product definitions")
    soup = BeautifulSoup(path.read_text(errors="replace"), "html.parser")
    full = clean(soup.get_text(" ", strip=True))
    start, end = date.fromisoformat(source["period_start"]), date.fromisoformat(source["period_end"])
    if not 80 <= (end - start).days <= 100 or start.day != 1:
        raise ValueError("Only complete calendar quarters supported by this extractor")
    month = 3 * ((start.month - 1) // 3 + 1)
    if start.month not in {1, 4, 7, 10} or end.month != month or end.year != start.year:
        raise ValueError("Quarter boundaries mismatch")
    expected_end = date(end.year, end.month + 1, 1).toordinal() - 1 if end.month < 12 else date(end.year, 12, 31).toordinal()
    if end.toordinal() != expected_end:
        raise ValueError("Incomplete reporting quarter")
    if source["issuer_phrase"] not in full or source["period_phrase"] not in full:
        raise ValueError("Issuer or reporting period not verified")
    if end.strftime("%B") + f" {end.day}, {end.year}" not in source["period_phrase"]:
        raise ValueError("Period label disagrees with date")
    heading = next((p for p in soup.find_all(["p", "h2", "h3", "h4"])
                    if clean(p.get_text(" ", strip=True)) == source["section_heading"]), None)
    if heading is None:
        raise ValueError("Quarter-specific results section not found")
    parent_name = source["parent_name"]
    date_tag = soup.select_one(".evergreen-news-date-text")
    filed_date = datetime.strptime(clean(date_tag.get_text()), "%B %d, %Y").date().isoformat() if date_tag else ""
    if filed_date and date.fromisoformat(filed_date) <= end:
        raise ValueError("Disclosure date does not follow reporting quarter")
    table = heading.find_next_sibling("ul")
    table_text = clean(table.get_text(" ", strip=True)) if table is not None else ""
    parent_pattern = re.escape(parent_name) + r" revenue was \$(\d+(?:\.\d+)?) (million|billion)\b"
    parent_crosscheck = re.findall(parent_pattern, table_text, re.I)
    selected = []
    for paragraph in soup.find_all("p"):
        quote = clean(paragraph.get_text(" ", strip=True))
        if not re.search(parent_pattern, quote, re.I):
            continue
        previous = next((p for p in paragraph.find_previous_siblings()
                         if re.search(r"(?:Quarter|Fiscal Year).*Results:", clean(p.get_text(" ", strip=True)), re.I)), None)
        if previous != heading:
            continue
        for product in products:
            values = parse_paragraph(quote, parent_name, product["name"], [p["name"] for p in products])
            if values is None:
                continue
            expected = re.findall(parent_pattern, quote, re.I)
            if len(set(parent_crosscheck)) != 1 or set(expected) != set(parent_crosscheck):
                raise ValueError("Parent revenue disagrees with quarter results bullet table")
            selected.append({"ticker": source["ticker"], "scope_id": product["scope_id"], "product_name": product["name"],
                "granularity": "platform_family", "period_start": start.isoformat(), "period_end": end.isoformat(),
                "period_type": "Q", "fiscal_year": str(end.year), "currency": "USD", "parent_name": parent_name,
                **values, "source_quote": quote, "source_period_heading": source["section_heading"],
                "source_filed_date": filed_date,
                "source_url": source["source_url"], "source_path": str(path), "source_sha256": digest(path),
                "method": METHOD, "direct_or_estimated": "derived", "range_assumption": ASSUMPTION,
                "forecast_eligible": "no", "inherit_numeric_to_children": "no", "validation_status": "pass"})
    by_key = {}
    for row in selected:
        key = row["scope_id"]
        row["observation_id"] = hashlib.sha256((key + start.isoformat() + end.isoformat()).encode()).hexdigest()[:24]
        if key in by_key and row != by_key[key]:
            raise ValueError("Conflicting same-product evidence")
        by_key[key] = row
    return list(by_key.values())


def generate(output, config):
    with (output / "source_manifest.csv").open() as handle:
        manifest = list(csv.DictReader(handle))
    rows, issues, raw_hashes = [], [], {}
    for source in config["sources"]:
        found = [r for r in manifest if r["source_url"] == source["source_url"] and r["status"] == "ok" and r["ticker"] == source["ticker"]]
        try:
            if len(found) != 1:
                raise ValueError("Unique cached official source not available")
            record = found[0]
            for field in ["source_url", "final_url", "owner_url"]:
                parsed = urlparse(record[field])
                if parsed.scheme != "https" or parsed.hostname != source["official_host"] or parsed.username or parsed.password:
                    raise ValueError("Official source identity mismatch")
            path = Path(record["local_path"])
            if digest(path) != record["sha256"]:
                raise ValueError("Source content changed")
            raw_hashes[str(path)] = digest(path)
            extracted = extract_document(path, source, config["products"])
            rows.extend(extracted)
            if not extracted:
                issues.append({"ticker": source["ticker"], "source_url": source["source_url"],
                               "status": "unresolved", "reason": "No same-period named revenue share; growth commentary is not a share"})
        except (ValueError, OSError, KeyError) as error:
            issues.append({"ticker": source["ticker"], "source_url": source["source_url"], "status": "unresolved", "reason": str(error)})
    keys = [(r["ticker"], r["scope_id"], r["period_start"], r["period_end"]) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate product-period source rows; reconcile before publishing")
    return rows, issues, raw_hashes


def build(output, config_path):
    config = json.loads(config_path.read_text())
    snapshot = output / "inputs/reported_share_sources.json"
    write_json(snapshot, config)
    rows, issues, hashes = generate(output, config)
    if not rows:
        raise ValueError("No supported disclosed-share calculations")
    write_csv(output / "reported_share_revenue_estimates.csv", rows, list(rows[0]))
    write_csv(output / "reported_share_evidence_issues.csv", issues, ["ticker", "source_url", "status", "reason"])
    files = ["inputs/reported_share_sources.json", "reported_share_revenue_estimates.csv", "reported_share_evidence_issues.csv", "source_manifest.csv"]
    summary = {"status": "pass", "derived_observations": len(rows), "derived_scopes": len({r["scope_id"] for r in rows}),
               "source_documents_checked": len(config["sources"]), "unresolved_documents": len(issues),
               "raw_source_sha256": hashes, "file_sha256": {f: digest(output / f) for f in files},
               "method": METHOD, "range_assumption": ASSUMPTION, "paid_api_calls": 0}
    write_json(output / "reported_share_validation.json", summary)
    validate(output)
    return summary


def validate(output):
    """Replay from raw source; reject edited results/config/cache before serving."""
    marker = output / "reported_share_validation.json"
    if not marker.exists():
        if (output / "reported_share_revenue_estimates.csv").exists():
            raise ValueError("Derived evidence exists without validation")
        return []
    summary = json.loads(marker.read_text())
    required = {"inputs/reported_share_sources.json", "reported_share_revenue_estimates.csv", "reported_share_evidence_issues.csv", "source_manifest.csv"}
    if summary.get("status") != "pass" or not required.issubset(summary.get("file_sha256", {})):
        raise ValueError("Derived validation incomplete")
    for name, sha in summary["file_sha256"].items():
        if digest(output / name) != sha:
            raise ValueError("Derived evidence changed after validation")
    rows, _, hashes = generate(output, json.loads((output / "inputs/reported_share_sources.json").read_text()))
    with (output / "reported_share_revenue_estimates.csv").open() as handle:
        saved = list(csv.DictReader(handle))
    if [{k: str(v) for k, v in r.items()} for r in rows] != saved or hashes != summary["raw_source_sha256"]:
        raise ValueError("Derived evidence raw-source replay mismatch")
    return rows
