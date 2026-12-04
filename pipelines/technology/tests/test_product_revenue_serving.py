import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export_product_revenue_serving import build, context_kind, number, public_observation, source_url
from resolve_revenue_company_identity import resolve_identities
from product_revenue.specific_product_revenue_evidence import digest


class RevenueServingTests(unittest.TestCase):
    def test_nonfinite_and_negative_numbers_rejected(self):
        for value in ["nan", "inf", "-1"]:
            with self.assertRaises(ValueError):
                number(value)
        self.assertIsNone(number(""))
        self.assertEqual(number("0"), 0)

    def test_only_public_https_links(self):
        for value in ["file:///secret", "javascript:alert(1)", "https://name:secret@sec.gov/x"]:
            self.assertEqual(source_url(value), "")
        self.assertEqual(source_url("https://www.sec.gov/x"), "https://www.sec.gov/x")

    def test_customer_is_not_product_context(self):
        self.assertEqual(context_kind({"axis_name": "CustomerAxis", "dimension_type": "product_or_service"}), "customer")
        self.assertEqual(context_kind({"axis_name": "GeographyAxis"}), "geography")
        self.assertEqual(context_kind({"member_name": "EndMarketMember"}), "end_market")

    def test_lower_bound_stays_nonpoint(self):
        row = {"ticker":"T", "period_start":"2025-01-01", "period_end":"2025-12-31", "period_type":"FY",
            "revenue_amount":"", "reported_lower_bound":"75000000000", "source_url":"https://www.sec.gov/x",
            "source_quote":"exceeded $75 billion", "source_sha256":"a"*64, "is_global_product_total":"yes"}
        result = public_observation(row, context=True)
        self.assertIsNone(result["revenue_amount"])
        self.assertEqual(result["lower_bound"], 75e9)
        self.assertFalse(result["inherit_numeric_to_children"])
        self.assertFalse(result["is_global_product_total"])
        self.assertFalse(result["forecast_eligible"])

    def test_export_requires_independent_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "run_summary.json").write_text('{"required_failures": 0}')
            with self.assertRaisesRegex(ValueError, "Independent source replay"):
                build(root)

    def audited_fixture(self, root):
        files = ["product_revenue_observations_with_scope.csv", "product_revenue_identity_links.csv", "inputs/scopes.json",
                 "inputs/canonical_company_universe.csv", "inputs/company_identity_resolution.csv"]
        (root / "inputs").mkdir()
        for file in files:
            (root / file).write_text('{"scopes": []}' if file.endswith(".json") else "ticker\n")
        (root / "run_summary.json").write_text('{"required_failures": 0}')
        (root / "independent_audit_summary.json").write_text(json.dumps({"status":"pass", "audited_file_sha256":{f:digest(root/f) for f in files}}))

    def test_postaudit_numeric_ledger_changes_block_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.audited_fixture(root)
            (root / "product_revenue_observations_with_scope.csv").write_text("ticker\nCHANGED\n")
            with self.assertRaisesRegex(ValueError, "changed after independent audit"):
                build(root)

    def test_replayed_context_csv_changes_block_cache_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.audited_fixture(root)
            file = "validated_reported_revenue_context.csv"
            (root / file).write_text("ticker\n")
            (root / "context_replay_manifest.json").write_text(json.dumps({"file_sha256":{file:digest(root/file)}}))
            (root / file).write_text("ticker\nCHANGED\n")
            with self.assertRaisesRegex(ValueError, "rerun source replay"):
                build(root, reuse_context=True)


class RevenueIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "submissions").mkdir()
        (self.root / "company_tickers.json").write_text(json.dumps({"0": {"ticker":"BLND", "cik_str":1855747, "title":"Blend Labs, Inc."}}))
        self.path = self.root / "submissions/CIK0001855747.json"
        self.path.write_text(json.dumps({"cik":"0001855747", "name":"Blend Labs, Inc.", "tickers":["BLND"]}))
        self.company = {"ticker":"BLND", "company_name":"Blend Labs, Inc.", "sec_cik":""}

    def test_two_official_records_fill_missing_identity_only(self):
        resolved, evidence = resolve_identities([self.company], self.root)
        self.assertEqual(resolved[0]["sec_cik"], "0001855747")
        self.assertEqual(self.company["sec_cik"], "")
        self.assertEqual(len(evidence[0]["submissions_sha256"]), 64)

    def test_name_mismatch_is_not_filled(self):
        resolved, evidence = resolve_identities([{**self.company, "company_name":"Other company"}], self.root)
        self.assertEqual(resolved[0]["sec_cik"], "")
        self.assertFalse(evidence)

    def test_single_official_record_is_not_enough(self):
        self.path.unlink()
        resolved, _ = resolve_identities([self.company], self.root)
        self.assertEqual(resolved[0]["sec_cik"], "")

    def test_conflicting_submissions_ticker_rejected(self):
        data = json.loads(self.path.read_text())
        data["tickers"] = ["OTHER"]
        self.path.write_text(json.dumps(data))
        resolved, _ = resolve_identities([self.company], self.root)
        self.assertEqual(resolved[0]["sec_cik"], "")

    def test_existing_master_identity_not_overwritten(self):
        resolved, evidence = resolve_identities([{**self.company, "sec_cik":"123"}], self.root)
        self.assertEqual(resolved[0]["sec_cik"], "123")
        self.assertFalse(evidence)


if __name__ == "__main__":
    unittest.main()
