import unittest

from product_revenue.confidence_scoring import label_for_score, score_row


class ConfidenceScoringTests(unittest.TestCase):
    def test_confidence_score_is_capped_between_zero_and_one(self):
        score, _label = score_row(
            {
                "method": "direct_reported",
                "source_1_type": "10-K business description",
                "evidence_count": 5,
                "evidence_strength_score": 1.0,
            }
        )
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)

    def test_direct_reported_receives_high_confidence(self):
        score, label = score_row(
            {
                "method": "direct_reported",
                "source_1_type": "10-K business description",
                "evidence_count": 2,
                "evidence_strength_score": 1.0,
            }
        )
        self.assertGreaterEqual(score, 0.80)
        self.assertEqual(label, "high")

    def test_label_thresholds(self):
        self.assertEqual(label_for_score(0.80), "high")
        self.assertEqual(label_for_score(0.60), "medium")
        self.assertEqual(label_for_score(0.40), "low")
        self.assertEqual(label_for_score(0.39), "needs_more_research")


if __name__ == "__main__":
    unittest.main()
