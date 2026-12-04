"""Audit the whole-universe supplement and export actionable evidence gaps."""
from collections import Counter
import json
from pathlib import Path
import sys

from continuous_intelligence_common import BASE_DIR, read_csv, read_json, write_csv, write_json, sha256_file
from build_company_information_universe import BACKEND, OUTPUT, INPUTS, validate

sys.path.insert(0, str(BACKEND))
from app.company_information_store import protected_input_path, snapshot
from app.offering_store import snapshot as reviewed_snapshot


def main():
    body, release = snapshot()
    profiles = body["companies"]
    master = {r["ticker"]:r for r in read_csv(INPUTS / "canonical_company_universe.csv")}
    failures = validate(profiles, master)
    for path,digest in body["summary"]["protected_input_sha256"].items():
        if sha256_file(protected_input_path(BACKEND, path)) != digest:
            failures.append("protected_file_changed:" + Path(path).name)
    source_hashes = {s["id"]:s["sha256"] for p in profiles.values() for s in p["sources"]}
    for p in profiles.values():
        for r in p["revenue_observations"] + p["financial_highlights"]:
            if source_hashes[r["source_id"]] != r["source_sha256"]:failures.append("source_hash_reference_mismatch")
    reviewed,_ = reviewed_snapshot()
    by_sector=[];gaps=[]
    for code in sorted({p["subsector_code"] for p in profiles.values()}):
        group=[p for p in profiles.values() if p["subsector_code"]==code]
        by_sector.append({"subsector_code":code,"companies":len(group),
            "with_auto_named_offerings":sum(bool(p["offerings"]) for p in group),
            "with_auto_revenue_facts":sum(bool(p["revenue_observations"]) for p in group),
            "with_auto_financial_facts":sum(bool(p["financial_highlights"]) for p in group),
            "with_reconciled_partitions":sum(bool(p["revenue_partitions"]) for p in group)})
    for ticker,p in sorted(profiles.items()):
        actions=[]
        if not master[ticker].get("sec_cik"):actions.append("Resolve canonical issuer identifier before financial extraction")
        if not p["revenue_observations"]:actions.append("Check non-USD, custom-concept and non-inline official financial disclosures")
        if not p["offerings"] and ticker not in reviewed:actions.append("Collect first-party named product/service definitions from official pages")
        if not p["revenue_partitions"]:actions.append("Find disaggregated revenue tables; keep partial dimensions separate")
        if p["days_since_latest_cached_filing"] is None or p["days_since_latest_cached_filing"]>180:
            actions.append("Check official filing refresh; cache age alone does not prove a newer filing exists")
        if actions:gaps.append({"ticker":ticker,"company_name":p["company_name"],"subsector_code":p["subsector_code"],
            "priority":"source_identity_or_numeric" if not p["revenue_observations"] else "named_offering_evidence" if not p["offerings"] and ticker not in reviewed else "scope_or_freshness",
            "auto_offering_count":len(p["offerings"]),"selected_editorial_profile_preserved":ticker in reviewed,
            "latest_cached_filing_date":p["latest_cached_filing_date"],"next_source_actions":" | ".join(actions),
            "execution_status":"queued_not_executed","automatic_numeric_allocation_allowed":False})
    s=body["summary"]
    result={"release":release,"company_count":len(profiles),"required_fail":len(failures),"failures":failures,
        "protected_inputs_unchanged":not any(f.startswith("protected_file_changed") for f in failures),
        "research_queue_companies":len(gaps),"research_priority_counts":dict(Counter(r["priority"] for r in gaps)),
        "full_chain_reviewed":0,"selected_editorial_profiles_preserved":sorted(reviewed),
        "auto_or_editorial_named_company_count":len({t for t,p in profiles.items() if p["offerings"]}|set(reviewed)),
        "semantic_accuracy_measured":False,"warning":"Contract gates are not a measured semantic-accuracy score."}
    write_csv(OUTPUT/"subsector_coverage.csv",by_sector,list(by_sector[0]))
    write_csv(OUTPUT/"next_source_actions.csv",gaps,list(gaps[0]))
    write_json(OUTPUT/"release_audit.json",result)
    report=f'''# Company Information Expansion: Verified Snapshot

Snapshot: {s['as_of']} | Release: `{release['release_id']}`

## What was completed

The additive company-information pipeline was executed for all **{len(profiles)} companies** across eight ICB subsectors, inspecting **{s['documents_checked']:,} cached filings**. All companies receive a status and gap record. The original four selected editorial profiles and the original database/revenue releases remain unchanged.

| Automatic layer result | Companies / observations |
|---|---:|
| Revenue facts available | {s['companies_with_revenue_facts']} companies; {s['revenue_facts']:,} observations |
| Company financial highlights | {s['companies_with_financial_highlights']} companies; {s['financial_facts']:,} observations |
| Complete same-period reconciled splits | {s['companies_with_reconciled_partitions']} companies; {s['reconciled_partitions']:,} splits |
| Named offering evidence | {s['companies_with_named_offerings']} companies; {s['named_offerings']:,} names |
| Company business-policy quotations | {s['companies_with_business_policy_quotes']} companies |
| Two-ended source-checked comparison candidates | {s['candidate_comparisons']} candidates, not validated substitutes |

Numbers above describe this automatic layer, not additional unique records relative to every prior dataset. The separate reviewed profiles bring the union of companies with auto or editorial named-offering information to {result['auto_or_editorial_named_company_count']}.

## Accuracy controls

Inline XBRL facts are checked for issuer, date range, currency, units, scale, dimensions and precision. Year-to-date facts are not mistaken for standalone quarters. Partitions require one filing, period, currency, axis, table and concept, with a precision-based reconciliation. Cross-dimensional subtotals stay separate in the UI. Product identities require first-party evidence; person names, financing terminology, subsidiaries and generic categories are rejected. Exact named-revenue references point back to existing reported scopes without assigning family totals to individual models.

{s['issue_counts'].get('conflicting_same_scope_period_values_withheld',0)} conflicting scope-period groups were withheld. {s['issue_counts'].get('partial_or_overlapping_not_a_complete_partition',0)} incomplete/overlapping groups were not presented as complete partitions. Excluded values are retained in the issue ledger for research.

## What is not complete

**Full processing is not full product coverage.** {len(profiles)-s['companies_with_named_offerings']} companies have no admitted named offering in this automatic pass. {len(profiles)-s['companies_with_revenue_facts']} have no qualifying USD inline revenue fact here; other existing datasets may still contain financial evidence. Only the four prior selected profiles have their richer editorial structure; none is claimed to be an exhaustive catalog.

Detailed component trees, offering-specific deployment/pricing context and validated product substitutability are not uniformly available. Product revenue remains missing where it is not disclosed or supported by defensible inputs. No new allocation model, forecast, paid LLM call or live latest-filing refresh was run.

## Repeatability and next work

Identical inputs and code produce the same content-addressed release. Changed filings can be added to the existing official cache and replayed. `README.md` contains commands and field-level rules. `next_source_actions.csv` prioritizes issuer/numeric gaps, official offering definitions, missing splits and freshness checks. This is a queued next-work list, not a demand for manual review of every company.

Contract audit: **required_fail = {len(failures)}**. Passing these checks does not establish a statistical semantic accuracy rate. The next measurement should use a held-out labeled sample spanning all eight subsectors.
'''
    (OUTPUT/"EXPANSION_REPORT.md").write_text(report)
    print(json.dumps(result,indent=2))
    if failures:raise SystemExit(1)


if __name__=="__main__":main()
