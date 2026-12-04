from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from product_revenue.forecasting_v2 import _forecast_values, rolling_origin_backtest
from product_revenue.official_numeric_evidence_v2 import (
    _canonicalize_extraction_frame,
    backfill_revenue_lanes_from_official_dimensions,
    direct_product_name_match_score,
    match_direct_product_revenue,
    parse_inline_xbrl_annual_filing,
    parse_inline_xbrl_quarterly_filing,
)
from product_revenue.pipeline_v2 import _build_core_product_revenue_display
from product_revenue.product_truth_adapter import build_revenue_lanes, clean_lane_name, select_canonical_company_rows
from product_revenue.revenue_intelligence_v2 import (
    apply_allocation_coverage_policy,
    build_constrained_product_revenue_estimates,
    build_strict_revenue_lane_anchors,
    parse_money_strict,
)
from product_revenue.revenue_lane_llm import lane_is_source_eligible, run_revenue_lane_llm_mapping
from product_revenue.revenue_lane_llm_verifier import verify_revenue_lane_llm_promotions


class ProductRevenuePipelineV2Tests(unittest.TestCase):
    def test_catalog_growth_cannot_change_allocation_assumptions(self):
        policy = pd.DataFrame([{"ticker": "T", "allocation_coverage_status": "partial_specific_product_coverage", "assumption_origin": "explicit_scenario"}])
        old = pd.DataFrame([{"ticker": "T", "product_coverage_status": "partial_specific_product_coverage"}])
        new = pd.DataFrame([{"ticker": "T", "product_coverage_status": "saturated_baseline"}, {"ticker": "NEW", "product_coverage_status": "saturated_baseline"}])
        a, b = apply_allocation_coverage_policy(old, policy), apply_allocation_coverage_policy(new, policy)
        self.assertEqual(a.iloc[0]["allocation_coverage_status"], b.iloc[0]["allocation_coverage_status"])
        self.assertEqual(b.iloc[1]["allocation_coverage_status"], "unassessed")
        self.assertEqual(b.iloc[0]["product_coverage_status"], "saturated_baseline")

    def test_cache_only_classifier_never_calls_api_or_promotes_missing_judgment(self):
        mapping = pd.DataFrame([{"verified_product_id": "p1", "ticker": "T", "mapping_method": "heuristic"}])
        lanes = pd.DataFrame([{"ticker": "T", "lane_rank": 1, "lane_name": "Controllers"}])
        with tempfile.TemporaryDirectory() as temp, \
                patch("product_revenue.revenue_lane_llm.load_openai_settings", return_value=("", "test")), \
                patch("product_revenue.revenue_lane_llm._build_candidates", return_value=[{"verified_product_id": "p1"}]), \
                patch("product_revenue.revenue_lane_llm._call_with_retry") as call:
            result, summary = run_revenue_lane_llm_mapping(mapping, lanes, Path(temp), cache_only=True)
        call.assert_not_called()
        self.assertEqual(summary["pending_llm_count"], 1)
        self.assertEqual(result.iloc[0]["mapping_method"], "heuristic")
        self.assertEqual(result.iloc[0]["llm_lane_guard_status"], "not_evaluated")

    def test_cache_only_verifier_requires_a_real_cached_confirmation(self):
        original = pd.DataFrame([{"verified_product_id": "p1", "ticker": "T", "mapping_method": "heuristic", "human_review_required": "yes"}])
        proposed = original.copy()
        proposed["mapping_method"] = "llm_revenue_lane_classifier_with_official_evidence"
        proposed["mapped_revenue_lane_rank"] = 1
        lanes = pd.DataFrame([{"ticker": "T", "lane_rank": 1, "lane_name": "Controllers",
                               "lane_source_confidence": "high", "lane_extraction_method": "html_revenue_table_row"}])
        with tempfile.TemporaryDirectory() as temp, \
                patch("product_revenue.revenue_lane_llm_verifier.load_openai_settings", return_value=("", "test")), \
                patch("product_revenue.revenue_lane_llm_verifier._candidate_rows", return_value=[{"verified_product_id": "p1"}]), \
                patch("product_revenue.revenue_lane_llm_verifier._call_with_retry") as call:
            result, _, summary = verify_revenue_lane_llm_promotions(proposed, original, lanes, Path(temp), cache_only=True)
        call.assert_not_called()
        self.assertEqual(summary["pending_llm_count"], 1)
        self.assertEqual(result.iloc[0]["mapping_method"], "heuristic")

    def test_official_numeric_frame_is_stable_across_csv_cache_roundtrip(self):
        cold = pd.DataFrame(
            [
                {
                    "ticker": "TEST",
                    "sec_cik": "0000000001",
                    "accession": "000000000126000001",
                    "period_end": "2025-12-31",
                    "filing_date": "2026-02-01",
                    "source_local_path": "/tmp/test.htm",
                    "source_file_size": 123,
                    "source_file_mtime_ns": 1_234_567_890_123_456_789,
                    "duration_days": 365,
                    "total_revenue": 1_000_000.0,
                }
            ]
        )
        first = _canonicalize_extraction_frame(cold, "totals")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "cache.csv"
            first.to_csv(path, index=False)
            cached = pd.read_csv(path, dtype=str, keep_default_na=False)
        second = _canonicalize_extraction_frame(cached, "totals")
        self.assertEqual(first.to_csv(index=False), second.to_csv(index=False))
        self.assertEqual(second.iloc[0]["sec_cik"], "0000000001")
        self.assertEqual(second.iloc[0]["accession"], "000000000126000001")

    def test_llm_lane_promotion_requires_source_verified_lane(self):
        self.assertFalse(lane_is_source_eligible({"lane_source_confidence": "low", "lane_extraction_method": "heuristic_lane_fallback"}))
        self.assertTrue(lane_is_source_eligible({"lane_source_confidence": "high", "lane_extraction_method": "html_revenue_table_row"}))

    def test_generic_xbrl_member_does_not_match_specific_product(self):
        self.assertEqual(direct_product_name_match_score("Aehr Test FOX systems", "Systems"), 0.0)
        self.assertEqual(direct_product_name_match_score("Agentforce Apps", "Agentforce Apps"), 1.0)
        self.assertGreaterEqual(direct_product_name_match_score("NVIDIA H100", "H100"), 0.92)

    def test_inline_xbrl_extracts_scaled_total_and_product_member(self):
        filing = """<html xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">
        <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
        <xbrli:context id="total"><xbrli:entity><xbrli:identifier>1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
        <xbrli:context id="product"><xbrli:entity><xbrli:identifier>1</xbrli:identifier><xbrli:segment><xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">test:Alpha100Member</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
        <table><tr><td><ix:nonFraction name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax" contextRef="total" unitRef="usd" scale="3">1,000</ix:nonFraction></td></tr></table>
        <table><tr><td><ix:nonFraction name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax" contextRef="product" unitRef="usd" scale="3">1,000</ix:nonFraction></td></tr></table>
        </html>"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "10-K_2026-02-01_000000000126000001.htm"
            path.write_text(filing, encoding="utf-8")
            totals, facts, issues = parse_inline_xbrl_annual_filing(
                path,
                {"ticker": "TEST", "company_name": "Test", "sec_cik": "1", "subsector_code": "10102010"},
            )
        self.assertFalse(issues)
        self.assertEqual(totals[0]["total_revenue"], 1_000_000.0)
        self.assertEqual(facts[0]["member_label"], "Alpha100")
        self.assertEqual(facts[0]["partition_reconciliation_status"], "high_reconciles_98_102pct")

    def test_official_dimension_backfills_matching_revenue_lane(self):
        lanes = pd.DataFrame(
            [{"ticker": "T", "company_name": "Test", "lane_rank": 1, "lane_name": "Software as a service"}]
        )
        facts = pd.DataFrame(
            [
                {
                    "ticker": "T",
                    "member_label": "Software As A Service",
                    "dimension_type": "product_or_service",
                    "partition_reconciliation_status": "high_reconciles_98_102pct",
                    "revenue_amount": 80.0,
                    "company_total_revenue": 100.0,
                    "period_end": "2025-12-31",
                    "source_url": "https://www.sec.gov/Archives/example",
                    "source_local_path": "filing.htm",
                    "filing_form": "10-K",
                    "filing_date": "2026-02-01",
                    "accession": "000000000126000001",
                    "axis_name": "srt:ProductOrServiceAxis",
                    "member_name": "test:SoftwareAsAServiceMember",
                }
            ]
        )
        enriched, audit = backfill_revenue_lanes_from_official_dimensions(lanes, facts)
        self.assertEqual(len(audit), 1)
        self.assertEqual(enriched.iloc[0]["lane_source_confidence"], "high")
        self.assertIn("80.00", enriched.iloc[0]["lane_revenue_raw"])

    def test_shadow_quarter_parser_uses_current_quarter_not_ytd(self):
        filing = """<html xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL">
        <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
        <xbrli:context id="quarter"><xbrli:entity><xbrli:identifier>1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-04-01</xbrli:startDate><xbrli:endDate>2026-06-30</xbrli:endDate></xbrli:period></xbrli:context>
        <xbrli:context id="ytd"><xbrli:entity><xbrli:identifier>1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-01-01</xbrli:startDate><xbrli:endDate>2026-06-30</xbrli:endDate></xbrli:period></xbrli:context>
        <table><tr><td><ix:nonFraction name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax" contextRef="quarter" unitRef="usd">100</ix:nonFraction></td></tr></table>
        <table><tr><td><ix:nonFraction name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax" contextRef="ytd" unitRef="usd">190</ix:nonFraction></td></tr></table>
        </html>"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "src_sec_test.html"
            path.write_text(filing, encoding="utf-8")
            totals, facts, issues = parse_inline_xbrl_quarterly_filing(
                path,
                {"ticker": "TEST", "company_name": "Test", "sec_cik": "1", "subsector_code": "10102010"},
                {
                    "form_type": "10-Q",
                    "filed_date": "2026-08-01",
                    "accession": "000000000126000001",
                    "source_url": "https://www.sec.gov/Archives/edgar/data/1/000000000126000001/test.htm",
                    "source_document_id": "src_sec_test",
                    "source_origin": "live_shadow_refresh",
                },
            )
        self.assertFalse(issues)
        self.assertFalse(facts)
        self.assertEqual(totals[0]["period_type"], "Q")
        self.assertEqual(totals[0]["duration_days"], 91)
        self.assertEqual(totals[0]["total_revenue"], 100.0)
        self.assertEqual(totals[0]["source_document_id"], "src_sec_test")

    def test_direct_product_match_rejects_unreconciled_partition(self):
        products = pd.DataFrame(
            [{"verified_product_id": "p1", "ticker": "T", "company_name": "Test", "product_name": "Alpha 100"}]
        )
        facts = pd.DataFrame(
            [{
                "ticker": "T", "member_label": "Alpha 100", "dimension_type": "product_or_service",
                "period_normalization_status": "standard_quarter", "partition_reconciliation_status": "partial_or_overlapping_partition",
                "revenue_amount": 70.0, "company_total_revenue": 100.0, "period_type": "Q",
            }]
        )
        self.assertTrue(match_direct_product_revenue(products, facts).empty)

    def test_nan_does_not_become_a_fake_revenue_lane(self):
        self.assertEqual(clean_lane_name(float("nan")), "")
        companies = pd.DataFrame(
            [{"ticker": "T", "company_name": "Test", "source_1_name": float("nan"), "source_2_name": "Hardware"}]
        )
        lanes = build_revenue_lanes(companies)
        self.assertEqual(lanes["lane_name"].tolist(), ["Hardware"])

    def test_primary_subsector_resolves_cross_subsector_duplicate(self):
        universe = pd.DataFrame(
            [
                {
                    "ticker": "T",
                    "company_name": "Test",
                    "subsector_code": "10102010",
                    "subsector_label": "Semiconductors",
                    "effective_subsector_code": "10102010",
                    "effective_scope_status": "current_subsector_validated",
                    "comparison_scope": "adjacent_product_service_candidate",
                    "icb_subsector_code": "10102015",
                    "quality_score": 99,
                },
                {
                    "ticker": "T",
                    "company_name": "Test",
                    "subsector_code": "10102015",
                    "subsector_label": "Electronic Components",
                    "effective_subsector_code": "10102015",
                    "effective_scope_status": "current_subsector_validated",
                    "comparison_scope": "primary_subsector",
                    "icb_subsector_code": "10102015",
                    "quality_score": 90,
                },
            ]
        )
        canonical, _audit = select_canonical_company_rows(universe)
        self.assertEqual(len(canonical), 1)
        self.assertEqual(canonical.iloc[0]["canonical_subsector_code"], "10102015")

    def test_ambiguous_money_requires_total_anchor(self):
        amount, _currency, status = parse_money_strict("USD 39,388")
        self.assertIsNone(amount)
        self.assertEqual(status, "ambiguous_unit_without_total_anchor")

    def test_money_scale_infers_millions_from_total_and_percent(self):
        amount, currency, status = parse_money_strict("90,405", 113_538_000_000, 79.6)
        self.assertAlmostEqual(amount, 90_405_000_000)
        self.assertEqual(currency, "USD")
        self.assertIn("millions", status)

    def test_non_overlapping_subset_beats_overlapping_products_line(self):
        lanes = pd.DataFrame(
            [
                self._lane(1, "Products", "90,405", 79.6),
                self._lane(2, "Infrastructure Solutions Group", "60,826", 53.6),
                self._lane(3, "Client Solutions Group", "50,984", 44.9),
            ]
        )
        totals = pd.DataFrame(
            [{"ticker": "DELL", "total_revenue": 113_538_000_000, "period_type": "TTM", "period_end": "2026-01-30"}]
        )
        lanes["annual_filing_date"] = "2026-03-16"
        anchors = build_strict_revenue_lane_anchors(lanes, totals, totals)
        selected = set(anchors.loc[anchors["anchor_selected_for_allocation"].eq("yes"), "lane_rank"])
        self.assertEqual(selected, {2, 3})

    def test_revenue_lane_uses_total_before_annual_filing_date(self):
        lane = self._lane(1, "Segment A", "100 million", 100.0)
        lane["ticker"] = "T"
        lane["annual_filing_date"] = "2026-02-25"
        totals = pd.DataFrame([{"ticker": "T", "total_revenue": 140_000_000, "period_end": "2026-04-30"}])
        history = pd.DataFrame(
            [
                {"ticker": "T", "total_revenue": 100_000_000, "period_end": "2026-01-31"},
                {"ticker": "T", "total_revenue": 140_000_000, "period_end": "2026-04-30"},
            ]
        )
        anchors = build_strict_revenue_lane_anchors(pd.DataFrame([lane]), totals, history)
        self.assertEqual(float(anchors.iloc[0]["company_total_revenue"]), 100_000_000)
        self.assertIn("aligned_to_annual_filing_date", anchors.iloc[0]["company_total_alignment_method"])

    def test_product_estimates_plus_residual_reconcile_to_lane(self):
        mappings = pd.DataFrame(
            [
                {
                    "verified_product_id": "p1",
                    "ticker": "T",
                    "company_name": "Test",
                    "canonical_company_id": "t",
                    "canonical_subsector_code": "10102010",
                    "canonical_subsector_label": "Semiconductors",
                    "product_name": "Alpha",
                    "product_family": "Family",
                    "entity_type": "model_or_sku",
                    "product_description": "Alpha product",
                    "product_source_url": "https://example.com/product",
                    "product_verification_status": "llm_confirmed",
                    "product_coverage_status": "partial_specific_product_coverage",
                    "allocation_coverage_status": "partial_specific_product_coverage",
                    "mapped_revenue_lane_rank": 1,
                    "mapped_revenue_lane_name": "Segment A",
                    "mapping_score": 0.90,
                    "mapping_method": "llm_revenue_lane_classifier_with_official_evidence",
                    "mapping_confidence_label": "high",
                    "automation_decision": "auto_accepted_llm_guarded",
                    "human_review_required": "no",
                    "review_priority_score": 0.1,
                }
            ]
        )
        anchors = pd.DataFrame(
            [
                {
                    "ticker": "T",
                    "company_name": "Test",
                    "canonical_company_id": "t",
                    "canonical_subsector_code": "10102010",
                    "canonical_subsector_label": "Semiconductors",
                    "lane_rank": 1,
                    "lane_name": "Segment A",
                    "lane_revenue_amount": 100.0,
                    "company_total_revenue": 100.0,
                    "period_type": "TTM",
                    "period_end": "2025-12-31",
                    "numeric_source_rank": "A_company_filing_revenue_lane",
                    "numeric_source_url": "https://www.sec.gov/example",
                    "lane_evidence_paths": "filing.txt",
                    "anchor_selected_for_allocation": "yes",
                }
            ]
        )
        totals = pd.DataFrame([{"ticker": "T", "total_revenue": 100.0, "period_end": "2025-12-31"}])
        estimates = build_constrained_product_revenue_estimates(mappings, anchors, totals)
        self.assertAlmostEqual(pd.to_numeric(estimates["estimated_product_revenue_mid"]).sum(), 100.0)
        self.assertEqual((estimates["row_type"] == "unallocated_revenue_residual").sum(), 1)
        mappings["product_coverage_status"] = "saturated_baseline"
        expanded = build_constrained_product_revenue_estimates(mappings, anchors, totals)
        self.assertEqual(estimates["estimated_product_revenue_mid"].tolist(), expanded["estimated_product_revenue_mid"].tolist())
        no_assumption = build_constrained_product_revenue_estimates(mappings.drop(columns="allocation_coverage_status"), anchors, totals)
        product = no_assumption[no_assumption["row_type"].eq("verified_specific_product")].iloc[0]
        self.assertEqual(product["estimated_product_revenue_mid"], "")

    def test_directional_scenario_is_hidden_from_core_numeric_display(self):
        scenario = pd.DataFrame(
            [
                {
                    "estimate_id": "p1:TTM",
                    "row_type": "verified_specific_product",
                    "safe_for_core_product_revenue_display": "no",
                    "estimated_product_revenue_low": 10.0,
                    "estimated_product_revenue_mid": 20.0,
                    "estimated_product_revenue_high": 30.0,
                    "estimated_product_revenue_percent_mid": 20.0,
                    "method": "official_lane_constrained_equal_weight_with_residual",
                    "direct_or_estimated": "estimated",
                    "numeric_role": "constrained_allocation_scenario",
                    "estimate_precision_tier": "directional_scenario_only",
                }
            ]
        )
        core = _build_core_product_revenue_display(scenario)
        self.assertEqual(core.iloc[0]["estimated_product_revenue_mid"], "")
        self.assertEqual(core.iloc[0]["allocation_scenario_revenue_mid"], 20.0)
        self.assertEqual(core.iloc[0]["numeric_role"], "parent_lane_revenue_context_only")

    def test_rolling_backtest_selects_model_without_future_data(self):
        values = [100, 110, 120, 130, 105, 115, 125, 135, 110, 120, 130, 140]
        metrics, selected = rolling_origin_backtest(values)
        self.assertIn(selected, set(metrics["model"]))
        self.assertGreaterEqual(int(metrics.loc[metrics["model"].eq(selected), "backtest_observations"].iloc[0]), 4)
        forecasts = _forecast_values(values, selected, 4)
        self.assertEqual(len(forecasts), 4)
        self.assertTrue(all(value >= 0 for value in forecasts))

    @staticmethod
    def _lane(rank, name, revenue, percent):
        return {
            "ticker": "DELL",
            "company_name": "Dell",
            "canonical_company_id": "dell",
            "canonical_subsector_code": "10102030",
            "canonical_subsector_label": "Computer Hardware",
            "lane_rank": rank,
            "lane_name": name,
            "lane_revenue_raw": revenue,
            "lane_percent_raw": percent,
            "lane_evidence_paths": "data/raw/sec/filings/DELL/10-K.txt",
            "annual_filing_source_id": "src_sec_dell_10_k_20260316_000157199626000008",
            "sec_cik": "0001571996",
        }


if __name__ == "__main__":
    unittest.main()
