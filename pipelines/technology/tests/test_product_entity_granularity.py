"""Tests for product entity granularity classification."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_DIR / "scripts"))

from build_completed_subsector_product_entity_layer import (  # noqa: E402
    granularity_for_entity,
    records_from_named_product,
)


class ProductEntityGranularityTests(unittest.TestCase):
    def test_specific_electronic_component_categories_are_named_products(self) -> None:
        self.assertEqual(granularity_for_entity("Flex Rigid PCB", ""), "named_product_or_platform")
        self.assertEqual(granularity_for_entity("Cable Management Solutions", ""), "named_product_or_platform")
        self.assertEqual(granularity_for_entity("Optical Transceiver", ""), "named_product_or_platform")
        self.assertEqual(granularity_for_entity("LiDAR sensors", "product_family"), "named_product_or_platform")
        self.assertEqual(granularity_for_entity("Ethernet switches", "product_family"), "named_product_or_platform")
        self.assertEqual(granularity_for_entity("storage arrays", "product_family"), "named_product_or_platform")

    def test_generic_component_families_remain_product_family(self) -> None:
        self.assertEqual(granularity_for_entity("connectors", ""), "product_family")
        self.assertEqual(granularity_for_entity("fuses", ""), "product_family")

    def test_named_product_records_reclassify_specific_catalog_families(self) -> None:
        records = records_from_named_product(
            {"code": "10102015", "label": "Electronic Components"},
            {
                "ticker": "TEST",
                "company_name": "Test Components",
                "company_id": "test_components",
                "product_name": "PCB assemblies",
                "product_description": "Printed circuit board assembly products.",
                "granularity_level": "product_family",
                "source_type": "source_backed_lane_catalog",
                "confidence": "0.70",
            },
        )
        self.assertEqual(records[0]["entity_granularity"], "named_product_or_platform")


if __name__ == "__main__":
    unittest.main()
