"""Rebuild a source-backed offering profile without modifying the serving database."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import requests
from offering_filing_facts import mapped_revenue, financial_metrics

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT.parent / "app_backend"
if (ROOT.parents[1] / "product_intel.db").is_file():
    BACKEND = ROOT.parents[1]
ALLOWED_HOSTS = {"www.sec.gov", "www.palantir.com", "learn.microsoft.com", "www.databricks.com", "docs.aws.amazon.com"}
ALLOWED_HOSTS |= {"www.nvidia.com", "docs.nvidia.com", "nvidianews.nvidia.com", "instinct.docs.amd.com",
                  "www.accenture.com", "newsroom.accenture.com", "www.ibm.com", "aws.amazon.com", "azure.microsoft.com"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = encode(value)
    if not path.exists() or path.read_bytes() != raw:
        path.write_bytes(raw)


def normalize(value):
    return " ".join(value.split()).casefold()


def checked_url(url):
    p = urlparse(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password:
        raise ValueError(f"Unapproved source URL: {url}")
    return url


def sources_for(config, fetch=False):
    evidence, soups = [], {}
    for source in config["sources"]:
        checked_url(source["url"])
        if source.get("local_path"):
            path = (ROOT / source["local_path"]).resolve()
            if not any(path.is_relative_to(p) for p in [ROOT / "data/raw/sec/filings", ROOT / "technology/outputs/continuous_intelligence_v2_shadow/raw/processed_sec_filings"]):
                raise ValueError("Filing cache path outside allowed root")
            if not path.exists():
                raise ValueError(f"Missing official filing cache: {path.name}")
            origin = "existing_filing_cache"
        else:
            path = ROOT / "data/raw/offering_profiles" / config["ticker"] / (source["id"] + ".html")
            origin = "official_web_download"
            if not path.exists():
                if not fetch:
                    raise ValueError(f"Missing cache for {source['id']}; run with --fetch")
                response = requests.get(source["url"], timeout=60, headers={"User-Agent": "CapstoneProductResearch/1.0"})
                response.raise_for_status()
                checked_url(response.url)
                if "html" not in response.headers.get("content-type", "").lower():
                    raise ValueError("Expected an official HTML source")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(response.content)
                write(path.with_suffix(".metadata.json"), {"url":source["url"], "resolved_url":response.url,
                    "retrieved_at":datetime.now(timezone.utc).isoformat(), "sha256":digest(response.content)})
                time.sleep(.3)
        raw = path.read_bytes()
        soup = BeautifulSoup(raw, "html.parser")
        # Navigation can contain names; semantic interpretation remains an explicit editorial step.
        text = soup.get_text(" ", strip=True)
        if normalize(source["anchor"]) not in normalize(text):
            raise ValueError(f"Source anchor no longer present: {source['id']}")
        metadata_path = path.with_suffix(".metadata.json")
        metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
        if not source.get("local_path") and metadata.get("url") != source["url"]:
            raise ValueError(f"Cached source URL changed: {source['id']}")
        if metadata.get("sha256") and metadata["sha256"] != digest(raw):
            raise ValueError(f"Cached source changed: {source['id']}")
        evidence.append({k:v for k,v in source.items() if k != "local_path"} | {
            "sha256":digest(raw), "retrieved_at":metadata.get("retrieved_at"),
            "retrieval_basis":origin, "reviewed_at":config["reviewed_at"], "evidence_quote":source["anchor"]})
        soups[source["id"]] = soup
        print(f"Verified source {source['id']}: {origin}", flush=True)
    return evidence, soups


def tag(soup, name):
    return soup.find(lambda t: t.name and t.name.lower() == name)


def revenue_rows(config, sources, soups):
    spec = config["filing_extraction"]
    rows = {}
    for source in sources:
        if source["kind"] != "filing":
            continue
        soup = soups[source["id"]]
        contexts = {c.get("id"):c for c in soup.find_all(lambda t:t.name and t.name.lower()=="xbrli:context")}
        units = {u.get("id"):u.get_text(strip=True) for u in soup.find_all(lambda t:t.name and t.name.lower()=="xbrli:unit")}
        for fact in soup.find_all(lambda t:t.name and t.name.lower()=="ix:nonfraction"):
            if fact.get("name") != spec["concept"]:
                continue
            context = contexts.get(fact.get("contextref"))
            if context is None or units.get(fact.get("unitref")) != "iso4217:USD":
                continue
            identifier = tag(context, "xbrli:identifier")
            if identifier is None or identifier.get_text().lstrip("0") != spec["cik"].lstrip("0"):
                raise ValueError("Issuer mismatch")
            start, end = tag(context,"xbrli:startdate"), tag(context,"xbrli:enddate")
            if start is None or end is None:
                continue
            start, end = start.get_text(), end.get_text()
            days = (date.fromisoformat(end)-date.fromisoformat(start)).days
            period = "Q" if 75 <= days <= 105 else "FY" if 350 <= days <= 380 else None
            if period is None:
                continue
            dims = {d.get("dimension"):d.get_text() for d in context.find_all(lambda t:t.name and t.name.lower()=="xbrldi:explicitmember")}
            if context.find(lambda t:t.name and "typedmember" in t.name.lower()):
                continue
            member = dims.get(spec["axis"])
            axis = spec["axis"]
            dimension = "customer_segment"
            if not dims:
                name = "Total revenue"
                dimension = "company"
            elif (member in spec["members"] and set(dims) <= {spec["axis"], "srt:ConsolidationItemsAxis"}
                  and dims.get("srt:ConsolidationItemsAxis", "us-gaap:OperatingSegmentsMember") == "us-gaap:OperatingSegmentsMember"):
                name = spec["members"][member]
            elif (dims.get(spec["geography_axis"]) in spec["geography_members"]
                  and set(dims) <= {spec["geography_axis"], "us-gaap:ConcentrationRiskByTypeAxis"}
                  and dims.get("us-gaap:ConcentrationRiskByTypeAxis", "us-gaap:GeographicConcentrationRiskMember") == "us-gaap:GeographicConcentrationRiskMember"):
                axis = spec["geography_axis"]
                member = dims[axis]
                name = spec["geography_members"][member]
                dimension = "geography"
            else:
                continue
            value = Decimal(fact.get_text(strip=True).replace(",","")) * Decimal(10) ** int(fact.get("scale",0))
            if fact.get("sign") == "-" or value < 0 or not value.is_finite():
                raise ValueError("Invalid revenue fact")
            key = (name, start, end)
            row = {"scope_id":f"{config['ticker']}:{dimension}:{name.lower().replace(' ','_')}","dimension":dimension,
                "name":name,"period_start":start,"period_end":end,"period_type":period,"fiscal_year":end[:4],
                "revenue_amount":float(value),"currency":"USD","source_id":source["id"],
                "source_url":source["url"],"source_sha256":source["sha256"],"source_filed_date":source["filed_at"],
                "source_type":"official_sec_filing","source_quote":name if name != "Total revenue" else "Revenue",
                "xbrl_axis":axis if member else None,"xbrl_member":member,
                "xbrl_context":fact.get("contextref"),"xbrl_concept":spec["concept"],
                "raw_numeric_text":fact.get_text(strip=True),"scale":int(fact.get("scale",0)),
                "lower_bound":None,"value_qualifier":"reported_exact","method":"direct_reported_scope_xbrl",
                "geography":name if dimension=="geography" else "global","customer_scope":name if dimension=="customer_segment" else "all_customers","sales_scope":dimension,
                "is_global_product_total":False,"forecast_eligible":False,"inherit_numeric_to_children":False}
            if key in rows and rows[key]["revenue_amount"] != row["revenue_amount"]:
                raise ValueError(f"Conflicting same-period values: {key}")
            rows[key] = row
    ordered = sorted(rows.values(),key=lambda r:(r["period_end"],r["name"]))
    validate_revenue(ordered, set(spec["members"].values()),set(spec["geography_members"].values()))
    periods = sorted({(r["period_start"],r["period_end"]) for r in ordered})
    for start,end in periods:
        by_name = {r["name"]:r for r in ordered if (r["period_start"],r["period_end"])==(start,end)}
        parts = [by_name["United Kingdom"],by_name["Rest of world"]]
        row = dict(parts[0],name="International (non-U.S.)",dimension="geography_rollup",
            scope_id=f"{config['ticker']}:geography_rollup:international",geography="non_us",
            revenue_amount=sum(p["revenue_amount"] for p in parts),method="sum_disclosed_geographies",
            value_qualifier="calculated_from_reported",xbrl_axis=None,xbrl_member=None,xbrl_context=None,
            source_quote="United Kingdom; Rest of world",calculation_note="United Kingdom + Rest of world. A subtotal, not an additional segment.",
            input_scope_ids=[p["scope_id"] for p in parts])
        if abs(row["revenue_amount"]+by_name["United States"]["revenue_amount"]-by_name["Total revenue"]["revenue_amount"])>1:
            raise ValueError("International rollup does not reconcile")
        ordered.append(row)
    # Limited to the two explicitly dated periods in this reviewed MD&A sentence.
    qsource = next(s for s in sources if s["id"]=="quarter")
    text = " ".join(soups["quarter"].get_text(" ",strip=True).split())
    for segment in ["government","commercial"]:
        pattern = rf"Revenue from U\.S\. {segment} customers was \$(\d+) million for the three months ended March 31, 2026 compared to \$(\d+) million for the same period in 2025"
        match = re.search(pattern,text)
        if not match:raise ValueError(f"Dated U.S. {segment} revenue sentence not found")
        for year,number in zip(["2026","2025"],match.groups()):
            base = next(r for r in ordered if r["name"]==segment.title() and r["period_end"]==f"{year}-03-31")
            amount = float(number)*1e6
            if amount>base["revenue_amount"]:raise ValueError("Cross-scope revenue exceeds parent")
            ordered.append(dict(base,name=f"U.S. {segment.title()}",scope_id=f"{config['ticker']}:customer_geography:us_{segment}",
                dimension="customer_geography",revenue_amount=amount,geography="United States",
                value_qualifier="reported_rounded",method="official_narrative_rounded",xbrl_axis=None,xbrl_member=None,xbrl_context=None,
                source_quote=f"U.S. {segment} customers",source_url=qsource["url"],rounding_unit=1e6,
                raw_numeric_text=number,scale=6))
    return ordered


def validate_revenue(rows, member_names, geography_names):
    grouped = defaultdict(dict)
    for r in rows:
        key = (r["period_start"],r["period_end"])
        if r["name"] in grouped[key]:
            raise ValueError("Duplicate scope-period")
        grouped[key][r["name"]] = r["revenue_amount"]
    if not grouped:
        raise ValueError("No reported revenue extracted")
    for period, values in grouped.items():
        if set(values) != member_names | geography_names | {"Total revenue"}:
            raise ValueError(f"Incomplete reported partitions {period}")
        for partition in [member_names,geography_names]:
            if abs(sum(values[m] for m in partition)-values["Total revenue"]) > 1:
                raise ValueError(f"Revenue partition does not reconcile {period}")


def validate_profile(profile):
    source_ids = {s["id"] for s in profile["sources"]}
    offerings = profile["offerings"]
    ids = {o["id"] for o in offerings}
    if len(ids) != len(offerings) or len({o["name"].casefold() for o in offerings}) != len(ids):
        raise ValueError("Duplicate offering identity")
    def walk(value):
        if isinstance(value,dict):
            refs = ([value["source_id"]] if "source_id" in value else []) + value.get("source_ids",[])
            refs += [value[k] for k in ("deployment_source_id","customer_scope_source_id") if k in value]
            if not set(refs) <= source_ids:
                raise ValueError("Unresolved source reference")
            for item in value.values():walk(item)
        elif isinstance(value,list):
            for item in value:walk(item)
    walk(profile)
    for o in offerings:
        if o["revenue"]["amount"] is not None or o["revenue"]["estimate"] is not None or o["revenue"]["forecast"] is not None:
            raise ValueError("Context-only offerings cannot receive numeric revenue")
        for c in o["components"]:
            if c["independent_revenue_verified"]:
                raise ValueError("A named component is not a verified revenue stream")
        if not set(o.get("revenue_context_scope_ids",[])) <= {r["scope_id"] for r in profile["revenue_observations"]}:
            raise ValueError("Unresolved offering revenue context")
        if o["revenue"]["status"] == "reported_scope_reference_available":
            if {r["scope_id"] for r in o["revenue"]["reference_scopes"]} != set(o["revenue_reference_scope_ids"]):
                raise ValueError("Mismatched named revenue reference")
    for r in profile.get("ecosystem_relationships",[]):
        if r["anchor_id"] not in ids or len(set(r["source_ids"])) < 2:
            raise ValueError("Unresolved ecosystem relationship")
    for r in profile["relationships"]:
        if r["from"] not in ids or r["to"] not in ids:raise ValueError("Orphan platform relationship")
    for c in profile["comparables"]:
        anchor = next((o for o in offerings if o["id"]==c["anchor_id"]),None)
        if anchor is None or c["anchor_component"] not in {v["name"] for v in anchor["components"]}:
            raise ValueError("Comparable must name a real component")
        if len(set(c["source_ids"])) < 2 or c["similarity_score"] is not None:
            raise ValueError("Comparable requires both sides' sources and no fabricated similarity score")


def add_metrics(rows):
    lookup={(r["scope_id"],r["period_type"],r["period_end"]):r for r in rows}
    totals={(r["period_type"],r["period_end"]):r["revenue_amount"] for r in rows if r["dimension"]=="company"}
    for r in rows:
        end=date.fromisoformat(r["period_end"])
        candidates=[p for p in rows if p["scope_id"]==r["scope_id"] and p["period_type"]==r["period_type"]
                    and p["currency"]==r["currency"] and p["source_sha256"]==r["source_sha256"]
                    and 350 <= (end-date.fromisoformat(p["period_end"])).days <= 378
                    and 350 <= (date.fromisoformat(r["period_start"])-date.fromisoformat(p["period_start"])).days <= 378
                    and abs((end-date.fromisoformat(r["period_start"])).days-(date.fromisoformat(p["period_end"])-date.fromisoformat(p["period_start"])).days)<=8]
        prev=candidates[0] if len(candidates)==1 else None
        total=totals.get((r["period_type"],r["period_end"]))
        prior_total=totals.get((r["period_type"],prev["period_end"])) if prev else None
        r["share_of_company_percent"]=100*r["revenue_amount"]/total if total else None
        r["yoy_percent"]=100*(r["revenue_amount"]/prev["revenue_amount"]-1) if prev and prev["revenue_amount"] else None
        r["yoy_growth_contribution_pp"]=100*(r["revenue_amount"]-prev["revenue_amount"])/prior_total if prev and prior_total else None
        last_quarter=(date.fromisoformat(r["period_start"])-timedelta(days=1)).isoformat()
        prev_q=lookup.get((r["scope_id"],"Q",last_quarter)) if r["period_type"]=="Q" else None
        if prev_q and any(prev_q.get(k)!=r.get(k) for k in ["currency","source_sha256","xbrl_axis","xbrl_member"]):
            prev_q=None
        r["qoq_percent"]=100*(r["revenue_amount"]/prev_q["revenue_amount"]-1) if prev_q and prev_q["revenue_amount"] else None
    return rows


def build_revenue_trees(rows, spec):
    """Use explicit scope relationships, never infer a hierarchy from labels."""
    if not spec:
        return []
    known = {r["scope_id"] for r in rows}
    refs = {spec["root"]} | set(spec["children"])
    refs |= {c for children in spec["children"].values() for c in children}
    if not refs <= known:
        raise ValueError("Unknown revenue tree scope")
    visited = set()

    def check_structure(scope, ancestors=()):
        if scope in ancestors:
            raise ValueError("Revenue hierarchy cycle")
        if scope in visited:
            raise ValueError("Revenue scope repeated under multiple parents")
        visited.add(scope)
        for child in spec["children"].get(scope, []):
            check_structure(child, ancestors + (scope,))

    check_structure(spec["root"])
    if visited != refs:
        raise ValueError("Unreachable revenue hierarchy scope")
    results = []
    for start, end, kind in sorted({(r["period_start"], r["period_end"], r["period_type"]) for r in rows}):
        facts = {r["scope_id"]: r for r in rows if (r["period_start"], r["period_end"], r["period_type"]) == (start, end, kind)}

        def node(scope, ancestors=()):
            if scope in ancestors:
                raise ValueError("Revenue hierarchy cycle")
            row = facts[scope]
            expected = spec["children"].get(scope, [])
            present = [child for child in expected if child in facts]
            if present and len(present) != len(expected):
                raise ValueError("Partially available child partition")
            children = [node(c, ancestors + (scope,)) for c in present]
            result = {"scope_id": scope, "children": children, "share_of_parent_percent": None,
                      "reconciliation": "not_disclosed", "rounding_tolerance": None,
                      "unavailable_note": spec.get("unavailable_notes", {}).get(scope, "Child breakdown is not disclosed in the selected filing evidence for this period." if expected else None) if not children else None}
            if children:
                if any(facts[c]["currency"] != row["currency"] for c in present):
                    raise ValueError("Hierarchy currency mismatch")
                difference = sum(facts[c]["revenue_amount"] for c in present) - row["revenue_amount"]
                tolerance = sum(facts[c].get("rounding_unit", 0) / 2 for c in present) + row.get("rounding_unit", 0) / 2
                if abs(difference) > max(1, tolerance):
                    raise ValueError("Hierarchy children do not reconcile within disclosure precision")
                result.update(reconciliation="within_reported_rounding" if difference else "exact",
                              rounding_tolerance=tolerance, child_sum_difference=difference)
                for child in children:
                    value = facts[child["scope_id"]]["revenue_amount"]
                    child["share_of_parent_percent"] = value / row["revenue_amount"] * 100 if row["revenue_amount"] else None
            return result

        if spec["root"] in facts:
            results.append({"period_start": start, "period_end": end, "period_type": kind, "root": node(spec["root"])})
    return results


def build(config, fetch=False):
    sources,soups = sources_for(config,fetch)
    profile = {k:v for k,v in config.items() if k not in {"sources","filing_extraction","revenue_tree_config"}}
    profile = json.loads(json.dumps(profile))
    profile["sources"] = sources
    extractor = mapped_revenue if config["filing_extraction"].get("mode")=="explicit_scopes" else revenue_rows
    profile["revenue_observations"] = add_metrics(extractor(config,sources,soups))
    profile["financial_highlights"] = financial_metrics(config,sources,soups)
    profile["revenue_trees"] = build_revenue_trees(profile["revenue_observations"], config.get("revenue_tree_config"))
    for offering in profile["offerings"]:
        offering["commercial_model_basis"] = "Company policy only; no verified platform-to-billing-model allocation"
        offering["revenue"] = {"status":"context_only_not_separately_verified","amount":None,"estimate":None,"forecast":None,
            "needed_evidence":["Same-platform recognized revenue or a contract allocation", "Matched-period realized billing drivers", "Out-of-sample validation before publishing an estimate"]}
        for component in offering["components"]:component["independent_revenue_verified"] = False
    if any(o.get("revenue_reference_scope_ids") for o in profile["offerings"]):
        pointer=json.loads((BACKEND/"data/product_revenue/current.json").read_text())
        raw=(BACKEND/"data/product_revenue"/pointer["file"]).read_bytes()
        if digest(raw)!=pointer["sha256"]:raise ValueError("Named revenue snapshot checksum mismatch")
        company=json.loads(raw)["companies"][config["ticker"]]
        scopes={s["scope_id"]:s for s in company["named_scopes"]}
        for offering in profile["offerings"]:
            refs=offering.get("revenue_reference_scope_ids",[])
            if not set(refs)<=set(scopes):raise ValueError("Unverified named revenue reference")
            if refs:
                offering["revenue"]["status"]="reported_scope_reference_available"
                offering["revenue"]["reference_scopes"]=[scopes[s] for s in refs]
                offering["revenue"]["reference_release"]=pointer["release_id"]
    validate_profile(profile)
    return profile


def publish(profile, destination):
    return publish_batch([profile], destination)


def publish_batch(profiles, destination):
    companies={}
    if (destination/"current.json").exists():
        prior=json.loads((destination/"current.json").read_text())
        filename=prior.get("file","")
        if not re.fullmatch(r"offerings-[a-f0-9]{20}\.json",filename):raise ValueError("Invalid prior offering bundle")
        path=(destination/filename).resolve()
        if path.parent!=destination.resolve():raise ValueError("Prior bundle escapes root")
        previous=path.read_bytes()
        if digest(previous)!=prior["sha256"]:raise ValueError("Prior bundle checksum mismatch")
        companies=json.loads(previous)["companies"]
    for profile in profiles:
        validate_profile(profile)
        companies[profile["ticker"]]=profile
    raw = encode({"schema_version":1,"companies":companies})
    sha = digest(raw); filename = f"offerings-{sha[:20]}.json"
    destination.mkdir(parents=True,exist_ok=True)
    (destination/filename).write_bytes(raw)
    pointer = {"schema_version":1,"file":filename,"sha256":sha,"release_id":filename[:-5],"reviewed_at":max(p["reviewed_at"] for p in companies.values())}
    temporary = destination / "current.json.tmp"
    temporary.write_bytes(encode(pointer)); temporary.replace(destination/"current.json")
    return pointer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,default=ROOT/"technology/inputs/offering_profiles/PLTR.json")
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--publish",action="store_true")
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    db = BACKEND/"product_intel.db"; before = digest(db.read_bytes())
    profile = build(config,args.fetch)
    out = ROOT/"technology/outputs/offering_profiles"/config["ticker"]
    write(out/"profile.json",profile)
    result = {"ticker":config["ticker"],"offerings":len(profile["offerings"]),
        "components":sum(len(o["components"]) for o in profile["offerings"]),"sources":len(profile["sources"]),
        "relationships":len(profile["relationships"]),"functional_comparables":len(profile["comparables"]),
        "revenue_observations":len(profile["revenue_observations"]),
        "company_financial_observations":len(profile["financial_highlights"]),
        "filing_precision_observations":sum(r["value_qualifier"]=="reported_at_filing_precision" for r in profile["revenue_observations"]),
        "exact_reported_observations":sum(r["value_qualifier"]=="reported_exact" for r in profile["revenue_observations"]),
        "rounded_reported_observations":sum(r["value_qualifier"]=="reported_rounded" for r in profile["revenue_observations"]),
        "calculated_geography_subtotals":sum(r["value_qualifier"]=="calculated_from_reported" for r in profile["revenue_observations"]),"platform_numeric_estimates":0,
        "source_replay":"pass","reconciliation":"pass","db_sha256_before":before,
        "db_unchanged":before==digest(db.read_bytes()),"publication":"not_requested"}
    if args.publish:result["publication"] = publish(profile,BACKEND/"data/offering_profiles")
    write(out/"validation.json",result)
    print(json.dumps(result,indent=2))


if __name__ == "__main__":main()
