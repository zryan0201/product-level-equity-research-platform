import unittest

from product_revenue.allocation_model import generate_product_revenue_estimates
from product_revenue.validators import validate_estimates


class AllocationModelTests(unittest.TestCase):
    def test_segment_allocated_revenue_sums_to_segment_revenue(self):
        products = [
            {
                "ticker": "T",
                "company_name": "Test Co",
                "product_category": "Segment A",
                "product_family": "P1",
                "product_name": "P1",
                "reported_segment_guess": "Segment A",
                "subsector": "Semiconductors",
                "evidence_count": 1,
                "evidence_strength_score": 1.0,
            },
            {
                "ticker": "T",
                "company_name": "Test Co",
                "product_category": "Segment A",
                "product_family": "P2",
                "product_name": "P2",
                "reported_segment_guess": "Segment A",
                "subsector": "Semiconductors",
                "evidence_count": 1,
                "evidence_strength_score": 1.0,
            },
        ]
        anchors = [
            {
                "ticker": "T",
                "company_name": "Test Co",
                "fiscal_year": "2025",
                "reported_revenue_name": "Segment A",
                "reported_revenue_value": "100.00",
                "currency": "USD",
                "revenue_anchor_class": "segment_revenue",
                "anchor_classification_status": "classified",
            }
        ]
        rows = generate_product_revenue_estimates([], products, anchors, "2025")
        rows, _report = validate_estimates(rows)
        self.assertEqual(sum(float(row["estimated_product_revenue_mid"]) for row in rows), 100.0)
        self.assertEqual({row["validation_status"] for row in rows}, {"pass"})


if __name__ == "__main__":
    unittest.main()
