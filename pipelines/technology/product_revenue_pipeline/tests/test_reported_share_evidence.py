import json
from pathlib import Path
import tempfile
import unittest

from product_revenue.reported_share_evidence import calculate, parse_paragraph, extract_document, build, validate
from product_revenue.specific_product_revenue_evidence import digest, narrative_claims, write_csv


class ReportedShareTests(unittest.TestCase):
    parent = "Grow Solutions"
    products = [{"scope_id": "U:vector", "name": "Unity Vector"}, {"scope_id": "U:network", "name": "IronSource Ad Network"}]
    source = {"ticker": "U", "official_host": "investors.unity.com", "issuer_phrase": "Unity (NYSE: U)",
        "source_url": "https://investors.unity.com/test", "parent_name": parent,
        "period_start": "2025-10-01", "period_end": "2025-12-31",
        "period_phrase": "fourth quarter and fiscal year ended December 31, 2025",
        "section_heading": "Fourth Quarter 2025 Results:"}
    paragraph = "Grow Solutions revenue was $338 million. Unity Vector, which represented 56% of total Grow Solutions revenue in the fourth quarter."

    def parse(self, paragraph):
        return parse_paragraph(paragraph, self.parent, "Unity Vector", [p["name"] for p in self.products])

    def html(self, paragraph=None):
        return ("<html><body><p>Unity (NYSE: U) reports fourth quarter and fiscal year ended December 31, 2025</p>"
                "<p>Fourth Quarter 2025 Results:</p><ul><li>Grow Solutions revenue was $338 million.</li></ul><p>" +
                (paragraph or self.paragraph) + "</p></body></html>")

    def test_known_rounding_bounds(self):
        row = self.parse(self.paragraph)
        self.assertEqual(row["estimated_revenue_mid"], 189280000)
        self.assertEqual(row["estimated_revenue_low"], 187312500)
        self.assertEqual(row["estimated_revenue_high"], 191252500)

    def test_growth_is_not_share(self):
        text = "Grow Solutions revenue was $287 million. Unity Vector, which grew 15% quarter-over-quarter in Q2 (now represents 49% of total Grow Solutions revenue)."
        self.assertEqual(self.parse(text)["reported_share_percent"], 49)
        self.assertIsNone(self.parse(text.replace(" (now represents 49% of total Grow Solutions revenue)", "")))

    def test_wrong_denominator(self):
        self.assertIsNone(self.parse(self.paragraph.replace("of total Grow Solutions", "of total company")))

    def test_future_or_other_period_rejected(self):
        for term in ["expected ", "guidance ", "prior quarter ", "last year ", "year-to-date "]:
            self.assertIsNone(self.parse(term + self.paragraph))

    def test_product_binding(self):
        self.assertIsNone(self.parse(self.paragraph.replace("Unity Vector, which", "Unity Vector and IronSource Ad Network, which")))
        self.assertIsNone(self.parse(self.paragraph.replace("Unity Vector, which", "Unity Vector. A different product")))

    def test_conflicts_rejected(self):
        with self.assertRaises(ValueError):
            self.parse(self.paragraph + " Grow Solutions revenue was $339 million.")
        with self.assertRaises(ValueError):
            self.parse(self.paragraph + " Unity Vector represented 11% of total Grow Solutions revenue.")

    def test_numeric_limits(self):
        for share in ["0", "100", "101", "-1", "NaN", "Infinity"]:
            with self.assertRaises(ValueError):
                calculate("338", "million", share)
        with self.assertRaises(ValueError):
            calculate("-1", "million", "50")

    def test_precision_and_parent_bound(self):
        row = calculate("338.2", "million", "56.2")
        self.assertEqual(row["parent_rounding_unit_usd"], 100000)
        self.assertEqual(row["share_rounding_unit_percentage_points"], 0.1)
        self.assertLess(row["estimated_revenue_high"], row["reported_parent_revenue"])

    def test_document_and_period_gates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.html"
            path.write_text(self.html())
            self.assertEqual(len(extract_document(path, self.source, self.products)), 1)
            for change in [{"period_end": "2026-03-31"}, {"period_start": "2025-10-02"},
                           {"period_end": "2025-12-30"}, {"issuer_phrase": "Another issuer"},
                           {"section_heading": "Fiscal Year 2025 Results:"}]:
                with self.assertRaises(ValueError):
                    extract_document(path, {**self.source, **change}, self.products)

    def test_crosscheck_and_annual_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.html"
            path.write_text(self.html().replace("<li>Grow Solutions revenue was $338", "<li>Grow Solutions revenue was $339"))
            with self.assertRaises(ValueError):
                extract_document(path, self.source, self.products)
            path.write_text(self.html().replace("</ul>", "</ul><p>Fiscal Year 2025 Results:</p>"))
            self.assertEqual(extract_document(path, self.source, self.products), [])

    def test_source_replay_and_tamper_gates(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            source = out / "raw.html"
            source.write_text(self.html())
            config = out / "config.json"
            config.write_text(json.dumps({"sources": [self.source], "products": self.products}))
            manifest = {"ticker": "U", "status": "ok", "source_url": self.source["source_url"],
                "final_url": self.source["source_url"], "owner_url": self.source["source_url"],
                "local_path": str(source), "sha256": digest(source)}
            write_csv(out / "source_manifest.csv", [manifest], list(manifest))
            result = build(out, config)
            self.assertEqual(result["derived_observations"], 1)
            self.assertEqual(len(validate(out)), 1)
            source.write_text(self.html().replace("56%", "57%"))
            with self.assertRaises(ValueError):
                validate(out)

    def test_unvalidated_csv_cannot_serve(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            self.assertEqual(validate(out), [])
            (out / "reported_share_revenue_estimates.csv").write_text("not audited")
            with self.assertRaises(ValueError):
                validate(out)

    def test_crosses_milestone_is_lower_bound(self):
        scope = {"narrative_aliases": ["Micron HBM"]}
        claims = narrative_claims("Micron HBM revenue crosses $1 billion milestone in fiscal Q2", scope)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["reported_lower_bound"], 1000000000)
        self.assertFalse(claims[0]["revenue_amount"])


if __name__ == "__main__":
    unittest.main()
