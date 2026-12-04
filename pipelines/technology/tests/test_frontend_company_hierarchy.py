"""Tests for frontend company hierarchy builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_DIR / "scripts"))

from build_frontend_company_hierarchy import build_company_hierarchy, split_pipe  # noqa: E402


class FrontendCompanyHierarchyTests(unittest.TestCase):
    def test_split_pipe_trims_and_deduplicates_values(self) -> None:
        self.assertEqual(split_pipe("A | B | A |  "), ["A", "B"])

    def test_build_company_hierarchy_nests_revenue_product_and_peer_products(self) -> None:
        active_rows = [
            {
                "ticker": "NVDA",
                "company_name": "NVIDIA Corporation",
                "company_id": "nvda",
                "active_subsector_code": "10102010",
                "active_subsector_label": "Semiconductors",
                "active_universe_role": "active_core_manual_validated",
                "include_in_product_display": "true",
                "quality_score": "95",
                "revenue_disclosure_level": "product_or_service_line_revenue",
                "sku_revenue_disclosure_status": "sku_level_revenue_not_disclosed_product_line_available",
                "revenue_disclosure_note": "Product-line revenue is available.",
                "source_1_name": "Compute & Networking",
                "source_1_revenue": "USD 193,479 millions",
                "source_1_percent": "89.6",
                "source_1_percent_source": "calculated_from_mapped_revenue_sources",
                "source_1_products": "Data Center accelerated computing and networking platforms",
                "source_1_product_descriptions": "NVIDIA data-center computing and networking platforms.",
            }
        ]
        product_comparable_rows = [
            {
                "anchor_ticker": "NVDA",
                "anchor_revenue_source_rank": "1",
                "anchor_revenue_source_name": "Compute & Networking",
                "anchor_product_name": "Data Center accelerated computing and networking platforms",
                "anchor_product_description": "NVIDIA data-center computing and networking platforms.",
                "peer_ticker": "AMD",
                "peer_company_name": "Advanced Micro Devices, Inc.",
                "peer_product_name": "Instinct accelerators",
                "peer_product_description": "AMD data-center GPU accelerators.",
                "peer_revenue_source_name": "Data Center",
                "peer_revenue_display": "not separately disclosed",
                "product_similarity_score": "0.8600",
                "confidence_label": "high",
                "product_relationship_tier": "core_product_peer",
                "comparison_type": "human_validated_product_peer",
                "reasoning_decision": "keep_core",
                "reasoning_summary": "Both products target data-center AI acceleration.",
                "review_status": "human_validated",
            }
        ]

        payload, preview_rows = build_company_hierarchy(active_rows, product_comparable_rows, [])

        company = payload["companies"][0]
        source = company["revenue_sources"][0]
        product = source["products"][0]
        peer = product["comparable_products"][0]

        self.assertEqual(payload["company_count"], 1)
        self.assertEqual(company["ticker"], "NVDA")
        self.assertEqual(source["name"], "Compute & Networking")
        self.assertEqual(product["name"], "Data Center accelerated computing and networking platforms")
        self.assertEqual(product["product_revenue_basis"], "not_separately_disclosed_parent_revenue_source_available")
        self.assertEqual(peer["peer_ticker"], "AMD")
        self.assertEqual(peer["product_similarity_score"], "0.8600")
        self.assertEqual(len(preview_rows), 1)
        self.assertEqual(preview_rows[0]["peer_product_name"], "Instinct accelerators")


if __name__ == "__main__":
    unittest.main()
