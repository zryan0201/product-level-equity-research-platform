"""Tests for final CSV product-readiness enrichment helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_DIR / "scripts"))

from export_completed_subsector_final_csvs import (  # noqa: E402
    build_revenue_disclosure_fields,
    format_product_entity_one_sentence_description,
)


class FinalCsvReadinessEnrichmentTests(unittest.TestCase):
    def test_build_revenue_disclosure_fields_marks_segment_revenue_not_sku_level(self) -> None:
        row = {
            "revenue_granularity": "segment_or_business_line",
            "product_detail_level": "business_line_only",
            "source_1_name": "Communications Solutions Group",
            "source_1_revenue": "$3,726m",
            "source_2_name": "Electronic Industrial Solutions Group",
            "source_2_revenue": "$1,649m",
        }

        result = build_revenue_disclosure_fields(row)

        self.assertEqual(result["revenue_disclosure_level"], "segment_or_business_line_revenue")
        self.assertEqual(result["sku_revenue_disclosure_status"], "sku_level_revenue_not_disclosed_segment_only")
        self.assertIn("SKU-level revenue is not separately disclosed", result["revenue_disclosure_note"])


    def test_build_revenue_disclosure_fields_marks_context_only_no_revenue(self) -> None:
        row = {
            "revenue_granularity": "product_context_only_no_product_revenue_disclosure",
            "product_detail_level": "named_product_or_platform",
            "source_1_name": "Machine vision systems and sensors",
            "source_1_revenue": "not separately disclosed",
        }

        result = build_revenue_disclosure_fields(row)

        self.assertEqual(result["revenue_disclosure_level"], "product_context_only_no_separate_revenue")
        self.assertEqual(result["sku_revenue_disclosure_status"], "sku_level_revenue_not_disclosed_context_only")
        self.assertIn("separate product revenue is not disclosed", result["revenue_disclosure_note"])


    def test_format_product_entity_one_sentence_description_removes_navigation_snippet(self) -> None:
        item = {
            "cleaned_entity_name": "EUV",
            "entity_description": (
                "South Korea China Technology Back Technology overview All about chips Back "
                "Lithography principles Back Lithography principles overview EUV lithography "
                "uses extreme ultraviolet light to print the smallest chip features. Careers "
                "Company Investors Newsroom copyright 2026."
            ),
            "parent_product_name": "EUV lithography systems",
        }

        result = format_product_entity_one_sentence_description(item)

        self.assertTrue(result.startswith("EUV: "))
        self.assertLessEqual(len(result), 220)
        self.assertNotIn("South Korea China", result)
        self.assertNotIn("Technology Back", result)
        self.assertIn("extreme ultraviolet light", result)


if __name__ == "__main__":
    unittest.main()
