"""Replay numeric evidence, protected-file hashes and cached-run determinism."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from bs4 import BeautifulSoup

from continuous_intelligence_common import BASE_DIR, read_csv, read_json, sha256_file, utc_now, write_json

sys.path.insert(0, str(BASE_DIR / "product_revenue_pipeline/src"))
from product_revenue.specific_product_revenue_evidence import (
    CONFIG_DIR, REVENUE_DIR, build_specific_revenue_evidence, claim_period_verified,
    compact, narrative_claims, replay_xbrl_fact, source_document, valid_period,
)

OUTPUT = REVENUE_DIR / "specific_product_revenue_evidence"
STABLE_EXPORTS = ["specific_product_revenue_observations.csv", "numeric_source_evidence.csv", "product_revenue_links.csv",
                  "numeric_evidence_issues.csv", "specific_revenue_research_queue.csv", "validation_report.csv", "product_revenue_drilldown.json"]


def audit(output=OUTPUT, rebuild_check=False):
    rows = read_csv(output / "specific_product_revenue_observations.csv")
    baseline = read_json(output / "baseline_before.json")
    sources = {r["source_id"]: r for r in read_json(CONFIG_DIR / "specific_revenue_official_sources.json")["sources"]}
    scopes = {r["scope_id"]: r for r in read_json(CONFIG_DIR / "specific_revenue_scopes.json")["scopes"]}
    companies = {r["ticker"]: r for r in read_csv(REVENUE_DIR / "canonical_company_universe.csv")}
    protected_failures = []
    for path, metadata in baseline["production"].items():
        if not Path(path).is_file() or sha256_file(Path(path)) != metadata["sha256"]:
            protected_failures.append(path)
    for path, checksum in baseline["shadow"].items():
        if not Path(path).is_file() or sha256_file(Path(path)) != checksum:
            protected_failures.append(path)
    errors, soups, documents = [], {}, {}
    for row in rows:
        try:
            path = Path(row["source_path"])
            assert sha256_file(path) == row["source_sha256"], "source hash"
            assert scopes[row["scope_id"]]["ticker"] == row["ticker"], "scope issuer"
            assert valid_period(row["period_start"], row["period_end"], row["period_type"]), "period"
            value = float(row["revenue_amount"] or row["reported_lower_bound"])
            assert 0 <= value <= float(row["company_period_total"]) * 1.02, "company total ceiling"
            if row["method"].endswith("_xbrl"):
                if path not in soups:
                    soups[path] = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
                original = {**row, "context_id": row["xbrl_context"], "axis_name": row["xbrl_axis"],
                            "member_name": row["xbrl_member"], "company_total_revenue": row["company_period_total"],
                            "sec_cik": companies[row["ticker"]]["sec_cik"]}
                replay = replay_xbrl_fact(original, soups[path])
                assert replay["source_quote"] == row["source_quote"], "original XBRL row text"
            else:
                if path not in documents:
                    documents[path] = source_document(path)
                blocks, text, _ = documents[path]
                assert row["source_quote"] in text, "literal source quote"
                verified = []
                for block in blocks:
                    for claim in narrative_claims(block["text"], scopes[row["scope_id"]]):
                        if claim["source_quote"] == row["source_quote"] and claim_period_verified(sources[row["source_id"]], block["text"], claim):
                            verified.append(claim)
                assert verified, "revenue phrase and period"
                match = verified[0]
                assert float(match["revenue_amount"] or match["reported_lower_bound"]) == value, "numeric value"
                assert all(match[k] == row[k] for k in ["geography", "customer_scope", "value_qualifier", "sales_scope"]), "sales scope"
        except (AssertionError, OSError, ValueError, KeyError) as error:
            errors.append({"observation_id": row["observation_id"], "error": str(error)})
    repeatability = {"status": "not_run"}
    previous = read_json(output / "independent_audit_summary.json").get("repeatability", {})
    if previous.get("status") == "pass" and all((output / name).is_file() and sha256_file(output / name) == value for name, value in previous.get("after", {}).items()):
        repeatability = previous
    if rebuild_check:
        before = {name: sha256_file(output / name) for name in STABLE_EXPORTS}
        rebuilt = build_specific_revenue_evidence(output_dir=output)
        after = {name: sha256_file(output / name) for name in STABLE_EXPORTS}
        repeatability = {"status": "pass" if before == after and rebuilt["status"] == "pass" else "fail",
                         "stable_export_count": len(before), "before": before, "after": after}
    summary = {"completed_at": utc_now(), "status": "pass" if not errors and not protected_failures and repeatability["status"] != "fail" else "fail",
               "observations_replayed": len(rows), "replay_errors": errors,
               "protected_production_files": len(baseline["production"]), "protected_shadow_files": len(baseline["shadow"]),
               "changed_protected_files": protected_failures, "repeatability": repeatability,
               "observations_by_ticker": dict(Counter(r["ticker"] for r in rows)),
               "scope_caveat": "Replay establishes provenance and rule consistency, not a statistically calibrated accuracy rate."}
    write_json(output / "independent_audit_summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild-check", action="store_true")
    args = parser.parse_args()
    summary = audit(rebuild_check=args.rebuild_check)
    print(json.dumps({k: v for k, v in summary.items() if k != "repeatability"}, indent=2))
    if summary["status"] != "pass":
        raise SystemExit(1)
