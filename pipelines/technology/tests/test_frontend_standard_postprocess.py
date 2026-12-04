"""Tests for the frontend standard postprocess helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_DIR / "scripts"))

from build_frontend_standard_postprocess import (  # noqa: E402
    build_display_policy_audit_rows,
    clean_description_field,
    has_artifact_signal,
    select_primary_company_rows,
)


class FrontendStandardPostprocessTests(unittest.TestCase):
    def test_clean_description_removes_page_chrome_and_preserves_product_meaning(self) -> None:
        raw = (
            "CVflow: Products Applications Services Support Company About / History "
            "CVflow AI SoC architecture supports computer vision autonomy workloads. "
            "[ close ] Log in You don't have an account? Register Email add"
        )

        cleaned = clean_description_field(raw)

        self.assertTrue(cleaned.startswith("CVflow: "))
        self.assertIn("computer vision autonomy", cleaned)
        self.assertNotIn("Log in", cleaned)
        self.assertFalse(has_artifact_signal(cleaned))

    def test_primary_company_display_selects_one_row_per_ticker(self) -> None:
        rows = [
            {
                "ticker": "MPWR",
                "company_name": "Monolithic Power Systems, Inc.",
                "active_subsector_code": "10102015",
                "source_subsector_code": "10102015",
                "active_universe_role": "active_core_reclassified",
                "quality_score": "90",
                "pipeline_consistency_score": "90",
                "rank": "20",
            },
            {
                "ticker": "MPWR",
                "company_name": "Monolithic Power Systems, Inc.",
                "active_subsector_code": "10102010",
                "source_subsector_code": "10102010",
                "active_universe_role": "active_core_manual_validated",
                "quality_score": "88",
                "pipeline_consistency_score": "88",
                "rank": "18",
            },
        ]

        primary = select_primary_company_rows(rows)

        self.assertEqual(len(primary), 1)
        self.assertEqual(primary[0]["active_subsector_code"], "10102010")
        self.assertEqual(primary[0]["frontend_display_scope"], "primary_company_display")

    def test_policy_audit_marks_duplicate_active_rows_as_suppressed(self) -> None:
        membership = [
            {
                "ticker": "AVGO",
                "company_name": "Broadcom Inc.",
                "active_subsector_code": "10102010",
                "source_subsector_code": "10102010",
                "active_universe_role": "active_core_manual_validated",
            }
        ]
        primary = select_primary_company_rows(membership)
        audit = membership + [
            {
                "ticker": "AVGO",
                "company_name": "Broadcom Inc.",
                "active_subsector_code": "10102010",
                "source_subsector_code": "10102015",
                "active_universe_role": "active_core_reclassified",
            }
        ]

        rows = build_display_policy_audit_rows(audit, membership, primary)

        self.assertEqual(rows[1]["frontend_display_scope"], "audit_duplicate_suppressed")
        self.assertEqual(rows[1]["frontend_subsector_membership_display"], "false")


if __name__ == "__main__":
    unittest.main()
