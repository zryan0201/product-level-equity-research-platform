"""Record per-company rollout readiness without changing the original database."""
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT.parent / "app_backend"
sys.path.insert(0, str(BACKEND))
from app.filing_highlights import build
from app.revenue_store import snapshot
from app.offering_store import snapshot as offering_snapshot, enrich_revenue


def main():
    body, release = snapshot()
    profiles, offering_release = offering_snapshot()
    body,_ = enrich_revenue(body,release)
    before = hashlib.sha256((BACKEND / "product_intel.db").read_bytes()).hexdigest()
    rows, rejections = [], Counter()
    for ticker, company in sorted(body["companies"].items()):
        result = build(company, profiles.get(ticker), release={"revenue": release, "offerings": offering_release})
        json.dumps(result, allow_nan=False)
        rejections.update(result["rejected_observations"])
        rows.append({"ticker": ticker, "company_name": company["company_name"], "subsector_code": company["subsector_code"],
                     "highlight_status": result["status"], "highlight_count": len(result["highlights"]),
                     "latest_period_end": result["latest_period_end"], "latest_filed_date": result["latest_filed_date"],
                     "days_since_latest_filing": result["days_since_latest_filing"],
                     "verified_product_count": result["verified_product_count"],
                     "full_offering_chain_reviewed": result["full_offering_chain_reviewed"],
                     "selected_offering_chain_reviewed": result["selected_offering_chain_reviewed"],
                     "rejected_observations": sum(result["rejected_observations"].values()),
                     "next_action": " | ".join(result["next_steps"])})
    summary = {"as_of": date.today().isoformat(), "company_count": len(rows),
               "highlight_status_counts": dict(Counter(r["highlight_status"] for r in rows)),
               "highlight_rows": sum(r["highlight_count"] for r in rows),
               "full_offering_chain_reviewed": sum(r["full_offering_chain_reviewed"] for r in rows),
               "selected_offering_chain_reviewed": sum(r["selected_offering_chain_reviewed"] for r in rows),
               "source_rejection_counts": dict(rejections), "revenue_release": release, "offering_release": offering_release,
               "database_unchanged": before == hashlib.sha256((BACKEND / "product_intel.db").read_bytes()).hexdigest(),
               "meaning": "Shared highlight framework coverage is not full reviewed product/service-chain coverage."}
    out = ROOT / "technology/outputs/company_information_rollout"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "company_rollout_status.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
