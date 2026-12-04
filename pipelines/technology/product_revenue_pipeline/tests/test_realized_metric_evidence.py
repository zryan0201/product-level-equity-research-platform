from pathlib import Path
import tempfile
import unittest

from product_revenue.realized_metric_evidence import validate_metric_source, process_metric_inputs
from product_revenue.specific_product_revenue_evidence import digest


class RealizedMetricTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "official.html"
        self.quote = "Widget X: from January 1, 2025 to December 31, 2025, worldwide, 1,000 units sold. Realized net average selling price was $200 USD."
        self.path.write_text("<html><p>" + self.quote + "</p></html>")
        self.scope = {"scope_id": "X:widget", "ticker": "X", "product_name": "Widget X"}
        self.url = "https://ir.example.com/results"
        self.manifest = {self.url: {"ticker": "X", "status": "ok", "local_path": str(self.path), "sha256": digest(self.path)}}
        self.units = {"scope_id": "X:widget", "metric": "units_sold", "period_start": "2025-01-01", "period_end": "2025-12-31",
                      "geography": "worldwide", "value": "1000", "source_url": self.url, "evidence_quote": self.quote,
                      "measurement_basis": "realized_units_sold"}
        self.asp = {**self.units, "metric": "realized_net_asp", "value": "200", "currency": "USD", "measurement_basis": "realized_net_selling_price"}

    def test_realized_pair_is_estimate_not_reported(self):
        _, rows, issues = process_metric_inputs([self.units, self.asp], self.manifest, [self.scope])
        self.assertFalse(issues)
        self.assertEqual(rows[0]["estimated_revenue_mid"], 200000)
        self.assertEqual(rows[0]["safe_for_core_numeric_display"], "no")

    def test_source_validated_flag_not_trusted(self):
        row = {**self.units, "source_validated": True, "value": "9999"}
        with self.assertRaises(ValueError):
            validate_metric_source(row, self.manifest, {"X:widget": self.scope})

    def test_hash_modified_is_rejected(self):
        self.path.write_text("altered")
        with self.assertRaises(ValueError):
            validate_metric_source(self.units, self.manifest, {"X:widget": self.scope})

    def test_missing_period_does_not_borrow_filing_date(self):
        with self.assertRaises(ValueError):
            validate_metric_source({**self.units, "period_start": "2024-01-01"}, self.manifest, {"X:widget": self.scope})

    def test_list_price_rejected(self):
        quote = self.quote + " This is a retail price, not an actual sale."
        self.path.write_text("<p>" + quote + "</p>")
        self.manifest[self.url]["sha256"] = digest(self.path)
        with self.assertRaises(ValueError):
            validate_metric_source({**self.asp, "evidence_quote": quote}, self.manifest, {"X:widget": self.scope})

    def test_unsourced_uncertainty_bounds_rejected(self):
        with self.assertRaises(ValueError):
            validate_metric_source({**self.units, "value_low": "800", "value_high": "1200"}, self.manifest, {"X:widget": self.scope})

    def test_empty_input_creates_no_estimate(self):
        self.assertEqual(process_metric_inputs([], self.manifest, [self.scope]), ([], [], []))


if __name__ == "__main__":
    unittest.main()
