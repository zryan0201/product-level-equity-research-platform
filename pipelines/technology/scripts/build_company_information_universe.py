"""Replay cached primary evidence into an additive, whole-universe information layer.

No network, paid inference, numeric product allocations, or writes to legacy data.
Every issuer receives a status record, including issuers with no eligible evidence.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys
import warnings
from urllib.parse import urlparse

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from continuous_intelligence_common import BASE_DIR, CONTINUOUS_OUTPUT_DIR, read_csv, read_json, write_csv, write_json, sha256_file
import company_information_evidence as ev
from official_product_structure import exact_product_phrase, product_text

BACKEND = BASE_DIR.parent / "app_backend"
if (BASE_DIR.parents[1] / "product_intel.db").is_file():
    BACKEND = BASE_DIR.parents[1]
OUTPUT = BASE_DIR / "technology/outputs/company_information_universe"
INPUTS = BASE_DIR / "technology/outputs/product_revenue_intelligence_v2_shadow/specific_product_revenue_v3/inputs"
PARSER_HASH = hashlib.sha256(Path(ev.__file__).read_bytes() + Path(__file__).read_bytes()).hexdigest()
# EDGAR inline XBRL is XHTML; the HTML parser intentionally retains colon names.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)


def local_path(value):
    p = Path(value)
    if p.is_file():return p
    p = BASE_DIR / value
    if p.is_file():return p
    marker = "/ciena_mvp_project/"
    if marker in value:
        p = BASE_DIR / value.split(marker, 1)[1]
        if p.is_file():return p
    return None


def snapshot(directory):
    pointer = read_json(directory / "current.json")
    path = directory / pointer["file"]
    if sha256_file(path) != pointer["sha256"]:raise ValueError("Input release checksum mismatch")
    return read_json(path), {str(path): pointer["sha256"], str(directory / "current.json"): sha256_file(directory / "current.json")}


def inputs():
    base, guards = snapshot(BACKEND / "data/product_revenue")
    curated, extra = snapshot(BACKEND / "data/offering_profiles")
    guards.update(extra)
    guards[str(BACKEND / "product_intel.db")] = sha256_file(BACKEND / "product_intel.db")
    master = {r["ticker"]: r for r in read_csv(INPUTS / "canonical_company_universe.csv")}
    if set(master) != set(base["companies"]):raise ValueError("Canonical universe differs from serving universe")
    companies = {}
    for ticker, b in base["companies"].items():
        m = master[ticker]
        companies[ticker] = {"ticker": ticker, "company_name": b["company_name"], "cik": m.get("sec_cik", "").lstrip("0"),
            "subsector_code": b["subsector_code"], "scope_status": b["company_scope_status"],
            "blocked_names": [s["name"] for s in b["reported_context"] if s["granularity"] in {"segment", "geography", "customer"}]}
    candidates = defaultdict(dict)
    for r in read_csv(CONTINUOUS_OUTPUT_DIR / "canonical_product_registry.csv"):
        if r["ticker"] not in companies or r["entity_class"] not in {"specific_product", "named_product_line"}:continue
        n = r["canonical_name"]
        if not ev.product_name_eligible(n, companies[r["ticker"]]["company_name"], companies[r["ticker"]]["blocked_names"]):continue
        candidates[r["ticker"]][product_text(n)] = {"id": "offering:" + ev.sid(r["ticker"], product_text(n)), "name": n,
            "aliases": [a.strip() for a in r.get("aliases", "").split("|") if a.strip()]}
    strict = defaultdict(list)
    for r in read_csv(CONTINUOUS_OUTPUT_DIR / "description_enrichment/enriched_product_registry.csv"):
        if r["ticker"] not in companies:continue
        strict[r["ticker"]].append(r)
    return companies, candidates, strict, base, curated, guards


def filing_inventory(companies):
    docs = defaultdict(dict)
    submissions = {}
    for directory in [BASE_DIR / "data/raw/sec/submissions", CONTINUOUS_OUTPUT_DIR / "raw/sec_submissions"]:
        for p in directory.glob("*.json"):
            try:
                sub = read_json(p)
                recent = sub.get("filings", {}).get("recent", {})
                for i, accession in enumerate(recent.get("accessionNumber", [])):
                    submissions[(str(sub["cik"]).lstrip("0"), accession.replace("-", ""))] = recent["primaryDocument"][i]
            except (ValueError, KeyError, IndexError, TypeError):continue
    for ticker, company in companies.items():
        if not company["cik"]:continue
        for path in sorted((BASE_DIR / "data/raw/sec/filings" / ticker).glob("*.htm*")):
            match = re.fullmatch(r"(10-K|10-Q|20-F|40-F)_(\d{4}-\d{2}-\d{2})_(\d{18})\.html?", path.name)
            if not match:continue
            form, filed, accession = match.groups()
            url = f"https://www.sec.gov/Archives/edgar/data/{company['cik']}/{accession}/" + submissions.get((company["cik"], accession), "")
            docs[ticker][str(path.resolve())] = {"path": str(path.resolve()), "url": url, "filed_at": filed, "form": form}
    for r in read_csv(CONTINUOUS_OUTPUT_DIR / "processed_source_refresh_status.csv"):
        ticker = r["ticker"]
        if ticker not in companies or not companies[ticker]["cik"] or r["form_type"] not in {"10-K", "10-Q", "20-F", "40-F"}:continue
        p = local_path(r.get("local_html_path", ""))
        url = r.get("source_url", "")
        expected = f"/Archives/edgar/data/{companies[ticker]['cik']}/"
        if p and urlparse(url).hostname in {"www.sec.gov", "sec.gov"} and expected in url:
            docs[ticker][str(p.resolve())] = {"path": str(p.resolve()), "url": url, "filed_at": r["filed_date"], "form": r["form_type"]}
    return {t: sorted(d.values(), key=lambda r:(r["filed_at"],r["url"]), reverse=True) for t,d in docs.items()}


def replay_filing(doc, company, candidates, output, as_of):
    path = Path(doc["path"])
    digest = sha256_file(path)
    source = {"id": "source:" + ev.sid(doc["url"], digest), "url": doc["url"], "sha256": digest,
        "filed_at": doc["filed_at"], "form": doc["form"], "title": f"{company['ticker']} {doc['form']} filed {doc['filed_at']}",
        "kind": "official_sec_filing", "local_path": str(path), "retrieved_at": None}
    key = ev.sid(PARSER_HASH, digest, company["cik"], source["url"], as_of, json.dumps(candidates, sort_keys=True), company["blocked_names"])
    cache = output / "document_cache" / (key + ".json")
    if cache.exists():return read_json(cache)
    result = {"source": source, "facts": [], "offerings": [], "business": [], "issues": []}
    if source["filed_at"] > as_of:
        result["issues"].append("future_filing_withheld")
    else:
        soup = BeautifulSoup(path.read_bytes(), "lxml")
        issuers = {i.get_text(strip=True).lstrip("0") for i in soup.find_all("xbrli:identifier")}
        if not issuers or issuers != {company["cik"]}:
            result["issues"].append("filing_identity_not_confirmed" if not issuers else "issuer_mismatch")
        else:
            facts, issues = ev.filing_facts(soup, source, company["cik"], company["ticker"], as_of)
            sentences = ev.evidence_sentences(soup)
            result.update(facts=facts, issues=issues, offerings=ev.filing_offerings(candidates, sentences, source, company),
                          business=ev.business_evidence(sentences, source))
    write_json(cache, result)
    return result


def replay_product(row, company):
    """Reuse previously guarded identities only after exact local-source replay.

    Retain a verbatim quotation instead of claiming a fresh editorial description.
    """
    if row.get("verification_status") != "verified_high_llm_guarded" or row.get("official_source_verified") != "true":return None, "prior_identity_not_guarded"
    path = local_path(row.get("local_evidence_path", ""))
    if not path:return None, "product_source_missing"
    if urlparse(row["source_url"]).scheme != "https":return None, "product_source_not_https"
    if urlparse(row["source_url"]).hostname in {"sec.gov", "www.sec.gov"}:
        if not company["cik"] or f"/edgar/data/{company['cik']}/" not in row["source_url"]:
            return None, "product_filing_issuer_mismatch"
    content = path.read_text(errors="replace")
    if path.suffix.lower() in {".htm", ".html"}:content = BeautifulSoup(content, "lxml").get_text(" ", strip=True)
    name = row["product_name"]
    quote = row.get("evidence_quote", "").strip()
    if not quote or not exact_product_phrase(name, quote) or product_text(quote) not in product_text(content):
        return None, "product_identity_quote_not_replayed"
    if ev.RISK_CONTEXT.search(quote):return None, "ambiguous_ownership_context"
    # A short source quotation is inspectable; no generated functional claim is added.
    source = {"id": "source:" + ev.sid(row["source_url"], sha256_file(path)), "url": row["source_url"],
        "sha256": sha256_file(path), "filed_at": None, "form": None, "kind": "official_product_text_cache",
        "title": f"{row['ticker']} official product evidence", "retrieved_at": row.get("last_verified_at") or None,
        "local_path": str(path), "prior_verification_method": row.get("verification_method")}
    offering = {"id": "offering:" + ev.sid(row["ticker"], product_text(name)), "name": name,
        "aliases": [a.strip() for a in row.get("aliases", "").split("|") if a.strip()], "kind": row["entity_type"],
        "description": quote, "description_status": "verbatim_product_source_context", "source_quote": quote,
        "source_url": source["url"], "source_id": source["id"], "evidence_status": "prior_guarded_identity_source_replayed",
        "method": "prior_guarded_identity_plus_exact_cached_quote", "current_availability": row.get("product_lifecycle_status", "unknown"),
        "revenue_scope_ids": [], "numeric_inheritance": False, "components": []}
    return (offering, source), None


def add_metrics(rows, all_facts):
    for row in rows:
        same = [r for r in all_facts if r["scope_id"] == row["scope_id"] and r["source_sha256"] == row["source_sha256"]
                and r["currency"] == row["currency"] and r["period_type"] == row["period_type"]
                and r["period_end"] < row["period_end"] and r["xbrl_concept"] == row["xbrl_concept"]]
        row["yoy_percent"] = None
        row["qoq_percent"] = None
        for key, low, high in [("yoy_percent", 355, 375), ("qoq_percent", 75, 106)]:
            if key == "qoq_percent" and row["period_type"] != "Q":continue
            matches = [r for r in same if low <= (date.fromisoformat(row["period_end"]) - date.fromisoformat(r["period_end"])).days <= high]
            values = {r["revenue_amount"] for r in matches}
            if len(values) == 1 and next(iter(values)) > 0:
                row[key] = 100 * (row["revenue_amount"] / next(iter(values)) - 1)
        row["growth_basis"] = "same_filing_same_scope_comparative_period_only"


def build_company(company, candidates, strict, docs, base, curated, output, as_of):
    sources, offerings, business = {}, {}, {}
    facts, issues, document_log = [], [], []
    for doc in docs:
        try:result = replay_filing(doc, company, candidates, output, as_of)
        except (OSError, ValueError) as exc:
            issues.append({"reason": "document_read_or_parse_failed", "source_url": doc["url"], "detail": str(exc)[:200]});continue
        source = result["source"]
        document_log.append({"ticker": company["ticker"], **source, "facts": len(result["facts"]),
                             "offering_mentions": len(result["offerings"]), "issues": " | ".join(result["issues"])})
        sources[source["id"]] = source
        issues.extend({"reason": r, "source_url": source["url"]} for r in result["issues"])
        facts.extend(result["facts"])
        for o in result["offerings"]:offerings.setdefault(product_text(o["name"]), o)
        for b in result["business"]:business.setdefault(b["topic"], b)
    for row in strict:
        if not ev.product_name_eligible(row["product_name"], company["company_name"], company["blocked_names"]):
            issues.append({"reason":"generic_or_scope_label_not_named_offering", "product_name":row["product_name"]});continue
        result, rejection = replay_product(row, company)
        if rejection:
            issues.append({"reason": rejection, "product_name": row["product_name"], "source_url": row["source_url"]});continue
        offering, source = result
        sources[source["id"]] = source
        offerings.setdefault(product_text(offering["name"]), offering)
    selected, conflicts = ev.select_facts(facts)
    issues.extend(conflicts)
    revenues = [r for r in selected if r["xbrl_concept"] in ev.CONTEXT_CONCEPTS]
    financials = [r for r in selected if r["xbrl_concept"] in ev.METRICS]
    add_metrics(selected, facts)
    partitions, rejected = ev.revenue_partitions(revenues)
    issues.extend(rejected)
    brand = company["company_name"].split()[0].rstrip(",")
    for key, o in list(offerings.items()):
        prefix = product_text(brand) + " "
        shorter = key.removeprefix(prefix)
        alias = offerings.get(shorter) if key.startswith(prefix) else None
        if alias and alias["source_id"] == o["source_id"]:
            o["aliases"] = sorted(set(o["aliases"] + alias["aliases"] + [alias["name"]]))
            del offerings[shorter]
    rows = sorted(offerings.values(), key=lambda o:(o["name"].casefold(), o["id"]))
    # Revenue links are inherited only from exact already-validated product identities.
    existing = {product_text(p["name"]): p for p in base["products"]}
    named = {product_text(s["name"]):s["scope_id"] for s in base["named_scopes"]}
    for o in rows:
        refs = list(existing.get(product_text(o["name"]), {}).get("same_scope_ids", []))
        if product_text(o["name"]) in named:refs.append(named[product_text(o["name"])])
        o["revenue_scope_ids"] = sorted(set(refs))
    gaps = ["Not an exhaustive product or service catalog.", "Automated evidence checks are not editorial confirmation.",
            "No new product revenue allocations, estimates or forecasts.", "Cached-source replay; not a live latest-filing refresh."]
    if not rows:gaps.append("No eligible named offering passed the current evidence checks.")
    if not revenues:gaps.append("No USD standalone revenue fact was extracted from the available inline filings.")
    if not partitions:gaps.append("No complete same-period revenue partition reconciled in this pass.")
    if not company["cik"]:gaps.append("SEC issuer identifier is unavailable in the canonical master.")
    latest = max((s["filed_at"] for s in sources.values() if s["filed_at"] and s["filed_at"] <= as_of), default=None)
    profile = {k: company[k] for k in ["ticker", "company_name", "subsector_code", "scope_status"]}
    profile.update(schema_version=1, as_of=as_of, status="evidence_available" if revenues or financials or rows else "needs_sources",
        review_status="machine_evidence_checked", selected_editorial_profile_available=company["ticker"] in curated,
        full_chain_reviewed=False, latest_cached_filing_date=latest,
        days_since_latest_cached_filing=(date.fromisoformat(as_of)-date.fromisoformat(latest)).days if latest else None,
        offerings=rows, sources=[{k:v for k,v in s.items() if k != "local_path"} for s in sources.values()],
        revenue_observations=revenues, financial_highlights=financials, revenue_partitions=partitions,
        business_evidence=list(business.values()), offering_relationships=ev.offering_relationships(rows),
        comparable_candidates=[], gaps=gaps, issue_count=len(issues),
        statistics={"named_offerings":len(rows), "revenue_facts":len(revenues), "financial_facts":len(financials),
                    "reconciled_partitions":len(partitions), "cached_filings_checked":len(document_log)})
    return profile, [{"ticker": company["ticker"], **i} for i in issues], document_log


def build_task(args):
    return build_company(*args)


def add_comparables(profiles):
    lookup = {}
    for ticker, p in profiles.items():
        for o in p["offerings"]:
            # Only canonical identity: loose aliases can collapse different products.
            lookup[(ticker, product_text(o["name"]))] = o
    for row in read_csv(CONTINUOUS_OUTPUT_DIR / "comparable_candidates_v2.csv"):
        a = lookup.get((row["ticker"], product_text(row["anchor_product"])))
        b = lookup.get((row["peer_ticker"], product_text(row["peer_product"])))
        tier = row.get("proposed_tier", "")
        if not a or not b or row["ticker"] == row["peer_ticker"] or tier in {"reject", "broad_reference", "adjacent_ecosystem"}:continue
        if row.get("human_decision", "").casefold() in {"reject", "remove"} or row.get("human_label") in {"reject", "broad_reference", "adjacent_ecosystem"}:continue
        profiles[row["ticker"]]["comparable_candidates"].append({"anchor_offering_id":a["id"],
            "peer_ticker":row["peer_ticker"],"peer_offering_id":b["id"],"peer_name":b["name"],
            "anchor_source_url":a["source_url"],"peer_source_url":b["source_url"],
            "candidate_tier":tier,"status":"retrieval_candidate_not_validated_substitute",
            "method":"prior_nlp_candidate_with_both_named_endpoint_sources_replayed",
            "similarity_probability":None,"human_prior_label":row.get("human_label") or None})
    for p in profiles.values():
        unique = {(c["anchor_offering_id"],c["peer_ticker"],c["peer_offering_id"]):c for c in p["comparable_candidates"]}
        p["comparable_candidates"] = [unique[k] for k in sorted(unique)]


def validate(profiles, expected):
    failures = []
    if set(profiles) != set(expected):failures.append("universe_mismatch")
    for ticker, p in profiles.items():
        sources = {s["id"]:s for s in p["sources"]}
        ids = {o["id"] for o in p["offerings"]}
        if len(ids)!=len(p["offerings"]):failures.append(f"{ticker}:duplicate_offering")
        for o in p["offerings"]:
            if o["source_id"] not in sources or not o["source_quote"] or o["numeric_inheritance"]:
                failures.append(f"{ticker}:unbacked_offering")
        for r in p["revenue_observations"] + p["financial_highlights"]:
            if r["source_id"] not in sources or r["inherit_numeric_to_children"] or r["period_end"]>r["source_filed_date"]:
                failures.append(f"{ticker}:invalid_fact")
        for c in p["comparable_candidates"]:
            if c["anchor_offering_id"] not in ids or c["peer_offering_id"] not in {o["id"] for o in profiles[c["peer_ticker"]]["offerings"]}:
                failures.append(f"{ticker}:broken_peer_endpoint")
        json.dumps(p, allow_nan=False)
    return failures


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--as-of", default=date.today().isoformat())
    parser.add_argument("--tickers", nargs="*")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args=parser.parse_args()
    date.fromisoformat(args.as_of)
    companies,candidates,strict,base,curated,guards=inputs()
    if args.tickers:
        if args.publish:raise ValueError("Partial runs cannot publish")
        companies={t:companies[t] for t in args.tickers}
    inventory=filing_inventory(companies)
    profiles,issues,documents={},[],[]
    tasks=[(company,list(candidates[ticker].values()),strict[ticker],inventory.get(ticker,[]),
            base["companies"][ticker],list(curated["companies"]),args.output_dir,args.as_of) for ticker,company in sorted(companies.items())]
    if not 1 <= args.workers <= 4:raise ValueError("Use 1 to 4 bounded parsing workers")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,(profile,problems,docs) in enumerate(pool.map(build_task,tasks),1):
            ticker=profile["ticker"]
            profiles[ticker]=profile;issues.extend(problems);documents.extend(docs)
            write_json(args.output_dir / "companies" / f"{ticker}.json",profile)
            if i%20==0 or i==len(companies):print(json.dumps({"processed":i,"total":len(companies),"ticker":ticker,
                "offerings_so_far":sum(len(p["offerings"]) for p in profiles.values()),"financial_facts_so_far":sum(len(p["financial_highlights"])+len(p["revenue_observations"]) for p in profiles.values())}),flush=True)
    add_comparables(profiles)
    failures=validate(profiles,companies)
    unchanged=all(sha256_file(Path(path))==digest for path,digest in guards.items())
    if not unchanged:failures.append("protected_input_changed")
    coverage=[{"ticker":t,"company_name":p["company_name"],"subsector_code":p["subsector_code"],"status":p["status"],
        "review_status":p["review_status"],**p["statistics"],"candidate_comparisons":len(p["comparable_candidates"]),
        "selected_editorial_profile_available":p["selected_editorial_profile_available"],
        "latest_cached_filing_date":p["latest_cached_filing_date"],"issue_count":p["issue_count"],"gaps":" | ".join(p["gaps"])} for t,p in profiles.items()]
    summary={"as_of":args.as_of,"method":ev.VERSION,"parser_sha256":PARSER_HASH,"company_count":len(profiles),
        "company_status_counts":dict(Counter(p["status"] for p in profiles.values())),
        "companies_with_named_offerings":sum(bool(p["offerings"]) for p in profiles.values()),
        "companies_with_revenue_facts":sum(bool(p["revenue_observations"]) for p in profiles.values()),
        "companies_with_financial_highlights":sum(bool(p["financial_highlights"]) for p in profiles.values()),
        "companies_with_reconciled_partitions":sum(bool(p["revenue_partitions"]) for p in profiles.values()),
        "companies_with_business_policy_quotes":sum(bool(p["business_evidence"]) for p in profiles.values()),
        "named_offerings":sum(len(p["offerings"]) for p in profiles.values()),
        "revenue_facts":sum(len(p["revenue_observations"]) for p in profiles.values()),
        "financial_facts":sum(len(p["financial_highlights"]) for p in profiles.values()),
        "reconciled_partitions":sum(len(p["revenue_partitions"]) for p in profiles.values()),
        "candidate_comparisons":sum(len(p["comparable_candidates"]) for p in profiles.values()),
        "selected_editorial_profiles_preserved":len(curated["companies"]),"full_chain_reviewed":0,
        "documents_checked":len(documents),"issue_counts":dict(Counter(i["reason"] for i in issues)),
        "required_fail":len(failures),"failures":failures,"protected_inputs_unchanged":unchanged,
        "protected_input_sha256":{Path(path).relative_to(BACKEND).as_posix():digest for path,digest in guards.items()},
        "meaning":"Full universe processing is not complete verified offering or SKU-revenue coverage. USD inline XBRL only; no live refresh or new numeric estimates."}
    for ticker,profile in profiles.items():write_json(args.output_dir / "companies" / f"{ticker}.json",profile)
    write_csv(args.output_dir / "company_coverage.csv",coverage,list(coverage[0]))
    write_csv(args.output_dir / "source_replay_manifest.csv",documents,["ticker","id","url","sha256","filed_at","form","local_path","facts","offering_mentions","issues"])
    write_json(args.output_dir / "evidence_issues.json",issues)
    write_json(args.output_dir / "summary.json",summary)
    if failures:raise ValueError(f"Publication blocked: {failures}")
    if args.publish:
        body={"schema_version":1,"as_of":args.as_of,"method":ev.VERSION,"companies":profiles,"coverage":coverage,"summary":summary}
        raw=(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
        digest=hashlib.sha256(raw).hexdigest();release="information-"+digest[:20]
        destination=BACKEND/"data/company_information";destination.mkdir(parents=True,exist_ok=True)
        path=destination/(release+".json")
        temporary=path.with_suffix(".tmp");temporary.write_bytes(raw);temporary.replace(path)
        write_json(destination/"current.json",{"schema_version":1,"file":path.name,"sha256":digest,"release_id":release,"as_of":args.as_of})
        summary["published_release"]=release;write_json(args.output_dir/"summary.json",summary)
    print(json.dumps({k:v for k,v in summary.items() if k!="protected_input_sha256"},indent=2),flush=True)


if __name__=="__main__":main()
