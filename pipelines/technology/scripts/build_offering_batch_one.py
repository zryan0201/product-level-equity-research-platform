"""Replay the reviewed PLTR/NVDA/MSFT/ACN profiles and publish one atomic supplement."""
import argparse
import json
from pathlib import Path
from build_offering_profile import ROOT, BACKEND, build, digest, publish_batch, write


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch",action="store_true",help="Download only uncached allowlisted official pages")
    parser.add_argument("--publish",action="store_true",help="Switch the optional backend supplement after all profiles pass")
    args=parser.parse_args()
    db=BACKEND/"product_intel.db"
    pointer=BACKEND/"data/product_revenue/current.json"
    original={str(p):digest(p.read_bytes()) for p in [db,pointer,pointer.parent/json.loads(pointer.read_text())["file"]]}
    profiles=[]; results=[]
    for ticker in ["PLTR","NVDA","MSFT","ACN"]:
        profile=build(json.loads((ROOT/f"technology/inputs/offering_profiles/{ticker}.json").read_text()),args.fetch)
        profiles.append(profile)
        result={"ticker":ticker,"source_replay":"pass","reconciliation":"pass",
                "offerings":len(profile["offerings"]),"components":sum(len(o["components"]) for o in profile["offerings"]),
                "sources":len(profile["sources"]),"revenue_observations":len(profile["revenue_observations"]),
                "company_financial_observations":len(profile["financial_highlights"]),
                "functional_comparables":len(profile["comparables"]),"ecosystem_relationships":len(profile.get("ecosystem_relationships",[])),
                "new_numeric_product_estimates":0,"catalog_scope":"selected_offerings_not_exhaustive"}
        out=ROOT/f"technology/outputs/offering_profiles/{ticker}"
        write(out/"profile.json",profile);write(out/"validation.json",result)
        results.append(result)
    unchanged=all(digest(Path(p).read_bytes())==sha for p,sha in original.items())
    if not unchanged:raise ValueError("Original database or revenue snapshot changed during build")
    report={"profiles":results,"original_data_unchanged":unchanged,"publication":"not_requested"}
    if args.publish:report["publication"]=publish_batch(profiles,BACKEND/"data/offering_profiles")
    write(ROOT/"technology/outputs/offering_profiles/batch_one_validation.json",report)
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()
