"""Tests for completed-subsector contract audit helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_DIR / "scripts"))

from audit_completed_subsector_contract import (  # noqa: E402
    ColumnRequirement,
    audit_required_columns,
    audit_target_coverage,
    completion_gate_status,
)


class CompletedSubsectorContractAuditTests(unittest.TestCase):
    def test_audit_required_columns_fails_when_column_is_missing(self) -> None:
        rows = [{"ticker": "ASML", "company_name": "ASML Holding N.V."}]
        requirements = [
            ColumnRequirement("ticker", "Company ticker", "company_universe"),
            ColumnRequirement("source_1_products", "Mapped source-1 products", "revenue_product"),
        ]

        checks = audit_required_columns("10102020", "Production Technology Equipment", rows, requirements)

        missing_column_check = next(check for check in checks if check["check_id"] == "required_column:source_1_products")
        self.assertEqual(missing_column_check["status"], "fail")
        self.assertEqual(missing_column_check["missing_column_count"], "1")

    def test_audit_required_columns_counts_active_value_gaps(self) -> None:
        rows = [
            {"ticker": "A", "source_1_products": "EUV systems"},
            {"ticker": "B", "source_1_products": ""},
        ]
        requirements = [
            ColumnRequirement("source_1_products", "Mapped source-1 products", "revenue_product"),
        ]

        checks = audit_required_columns("10102020", "Production Technology Equipment", rows, requirements)

        value_check = next(check for check in checks if check["check_id"] == "required_value:source_1_products")
        self.assertEqual(value_check["status"], "fail")
        self.assertEqual(value_check["missing_value_count"], "1")
        self.assertEqual(value_check["coverage_rate"], "0.5000")

    def test_audit_target_coverage_reports_gap_below_threshold(self) -> None:
        rows = [
            {"ticker": "A", "llm_revenue_reasoning_result_status": "executed"},
            {"ticker": "B", "llm_revenue_reasoning_result_status": ""},
        ]

        check = audit_target_coverage(
            "10102020",
            "Production Technology Equipment",
            rows,
            "llm_revenue_reasoning_result_status",
            "executed",
            0.90,
            "LLM reasoning execution coverage",
            "llm_reasoning",
        )

        self.assertEqual(check["status"], "gap")
        self.assertEqual(check["coverage_rate"], "0.5000")
        self.assertEqual(check["target_rate"], "0.9000")

    def test_completion_gate_fails_on_required_failures_but_records_target_gaps(self) -> None:
        payload = {
            "summaries": [
                {
                    "subsector_code": "10102010",
                    "subsector_label": "Semiconductors",
                    "required_fail_count": "0",
                    "target_gap_count": "2",
                    "major_gap_summary": "target:llm_revenue_reasoning_executed_coverage",
                },
                {
                    "subsector_code": "10102015",
                    "subsector_label": "Electronic Components",
                    "required_fail_count": "1",
                    "target_gap_count": "0",
                    "major_gap_summary": "required_value:source_1_products",
                },
            ]
        }

        gate = completion_gate_status(payload)

        self.assertEqual(gate["required_gate_status"], "fail")
        self.assertEqual(gate["required_failure_count"], "1")
        self.assertEqual(gate["target_gap_count"], "2")
        self.assertIn("10102015", gate["required_failure_summary"])


if __name__ == "__main__":
    unittest.main()
