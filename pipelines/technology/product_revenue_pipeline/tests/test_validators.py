import unittest

from product_revenue.validators import build_manual_review_queue, validate_estimates


class ValidatorTests(unittest.TestCase):
    def test_product_revenue_cannot_exceed_total_revenue(self):
        rows, report = validate_estimates(
            [
                {
                    "ticker": "T",
                    "company_name": "Test Co",
                    "fiscal_year": "2025",
                    "total_revenue": "100.00",
                    "reported_segment": "Segment A",
                    "reported_segment_revenue": "120.00",
                    "estimated_product_revenue_mid": "120.00",
                    "method": "official_segment_allocated",
                    "validation_status": "pending",
                    "validation_notes": "",
                }
            ]
        )
        self.assertEqual(rows[0]["validation_status"], "fail")
        self.assertEqual(rows[0]["manual_review_status"], "manual_review_required")
        self.assertTrue(any(row["validation_rule"] == "total_revenue_reconciliation" for row in report))

    def test_textual_prior_only_cannot_produce_numeric_estimates(self):
        rows, _report = validate_estimates(
            [
                {
                    "ticker": "T",
                    "company_name": "Test Co",
                    "fiscal_year": "2025",
                    "total_revenue": "",
                    "reported_segment": "Segment A",
                    "reported_segment_revenue": "",
                    "estimated_product_revenue_mid": "10.00",
                    "method": "textual_prior_only",
                    "validation_status": "pending",
                    "validation_notes": "",
                }
            ]
        )
        self.assertEqual(rows[0]["validation_status"], "fail")

    def test_low_evidence_rows_enter_manual_review_queue(self):
        queue = build_manual_review_queue(
            [
                {
                    "ticker": "T",
                    "company_name": "Test Co",
                    "fiscal_year": "2025",
                    "reported_segment": "Segment A",
                    "product_category": "A",
                    "product_family": "P",
                    "product_name": "P",
                    "estimated_product_revenue_mid": "",
                    "method": "textual_prior_only",
                    "confidence_score": "0.25",
                    "confidence_label": "needs_more_research",
                    "validation_status": "pass",
                    "validation_notes": "",
                    "manual_review_status": "needs_more_research",
                }
            ]
        )
        self.assertEqual(len(queue), 1)
        self.assertIn("textual", queue[0]["review_question"].lower())


if __name__ == "__main__":
    unittest.main()
