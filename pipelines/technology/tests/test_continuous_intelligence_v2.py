from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from build_canonical_product_registry import (  # noqa: E402
    apply_human_product_decisions,
    candidate_is_noise,
    distinctive_product_candidate,
)
from build_hybrid_comparable_engine_v2 import (  # noqa: E402
    KEEP_TIERS,
    build_comparable_drift_audit,
    choose_group_split,
    guardrailed_tier,
    promotion_state,
)
from build_new_comparable_discovery import discovery_product_is_eligible  # noqa: E402
from build_incremental_source_registry import source_record  # noqa: E402
from build_verified_specific_product_layer import (  # noqa: E402
    blocking_product_reason,
    canonicalize_candidate_name,
    choose_best_evidence,
    official_product_page_heading_definition_match,
    known_product_owner_mismatch,
    load_official_source_paths,
    strong_model_tokens,
)
from continuous_intelligence_common import stable_id, write_csv  # noqa: E402
from import_continuous_intelligence_reviews import import_reviews, normalize_product_decision  # noqa: E402
from run_specific_product_llm_verification import (  # noqa: E402
    assess_result_alignment,
    build_verified_product_nonregression_audit,
    hard_identity_guard_passes,
    specific_alias_cluster_key,
)
from extract_filing_product_candidates_llm import normalize_packet_products  # noqa: E402
from process_source_refresh_queue_shadow import (  # noqa: E402
    filing_payload_is_complete,
    prioritize_source_rows,
    source_value_profile,
)


class ContinuousIntelligenceV2Tests(unittest.TestCase):
    def test_product_name_canonicalizer_removes_trademark_suffixes(self) -> None:
        self.assertEqual(canonicalize_candidate_name("Apollo TM"), "Apollo")
        self.assertEqual(canonicalize_candidate_name("OmniTrack ®"), "OmniTrack")

    def test_official_product_heading_definition_handles_trademark_text_without_widening_categories(self) -> None:
        url = "https://www.semtech.com/products/wireless-rf/software-library-protocol-solution"
        context = (
            "BlueRiver Platform For SDVoE™ BlueRiver Platform For SDVoE™ "
            "BlueRiver AV-over-IP chipsets are the foundation for SDVoE technology."
        )
        self.assertTrue(official_product_page_heading_definition_match("BlueRiver Platform For SDVoE", url, context))
        self.assertFalse(
            official_product_page_heading_definition_match(
                "Passive Optical Networks",
                "https://www.semtech.com/products/signal-integrity/fttx-passive-optical-networks",
                "Data Center Passive Optical Networks Mobile Transport Professional AV Products Overview.",
            )
        )
        self.assertFalse(
            official_product_page_heading_definition_match(
                "BlueRiver Platform For SDVoE",
                "https://example.com/news/partner-products",
                context,
            )
        )

    def test_comparable_drift_audit_separates_internal_and_boundary_changes(self) -> None:
        prior = [
            {"match_id": "1", "proposed_tier": "partial_peer", "human_locked": "false"},
            {"match_id": "2", "proposed_tier": "reject", "human_locked": "false"},
        ]
        current = [
            {"match_id": "1", "proposed_tier": "core_peer", "ticker": "AAA", "peer_ticker": "BBB"},
            {"match_id": "2", "proposed_tier": "broad_reference", "ticker": "CCC", "peer_ticker": "DDD"},
        ]
        rows, summary = build_comparable_drift_audit(prior, current)
        self.assertEqual(rows[0]["drift_status"], "review_only_internal_tier_drift")
        self.assertEqual(rows[1]["drift_status"], "blocked_boundary_regression")
        self.assertEqual(summary["changed_tier_count"], 2)
        self.assertEqual(summary["keep_boundary_change_count"], 1)

    def test_verified_product_nonregression_accepts_alias_and_flags_silent_drop(self) -> None:
        prior = [
            {"verified_product_id": "old_a", "ticker": "AAA", "product_name": "Alpha systems"},
            {"verified_product_id": "old_b", "ticker": "BBB", "product_name": "Beta"},
        ]
        current = [
            {"verified_product_id": "new_a", "ticker": "AAA", "product_name": "Alpha", "aliases": "Alpha | Alpha systems"},
        ]
        rows, summary = build_verified_product_nonregression_audit(prior, current, [])
        self.assertEqual(rows[0]["resolution_status"], "retained_as_alias")
        self.assertEqual(rows[1]["resolution_status"], "unaccounted_missing")
        self.assertEqual(summary["retained_as_alias_count"], 1)
        self.assertEqual(summary["unaccounted_missing_count"], 1)

    def test_product_specific_official_page_beats_unowned_filing_mention(self) -> None:
        rows = [
            {
                "source_type": "llm_official_filing_product_candidate",
                "confidence": "1.0",
                "source_url": "https://www.sec.gov/example",
                "ownership_phrase": "",
            },
            {
                "source_type": "official_company_product_page",
                "confidence": "0.76",
                "source_url": "https://example.com/products/alpha",
                "evidence_path": "alpha.txt",
            },
        ]
        self.assertEqual(choose_best_evidence(rows)["source_type"], "official_company_product_page")

    def test_owned_filing_beats_manual_row_with_unreadable_workbook_evidence(self) -> None:
        rows = [
            {
                "source_type": "manual_review_product_entity",
                "confidence": "0.99",
                "evidence_path": "/tmp/manual_review.xlsx",
            },
            {
                "source_type": "llm_official_filing_product_candidate",
                "confidence": "0.95",
                "evidence_path": "/tmp/filing.txt",
                "ownership_phrase": "our named platform Alpha",
            },
        ]
        self.assertEqual(choose_best_evidence(rows)["source_type"], "llm_official_filing_product_candidate")

    def test_filing_payload_completion_guard_rejects_truncation(self) -> None:
        self.assertTrue(filing_payload_is_complete(b"<html><body>filing</body></html>"))
        self.assertTrue(filing_payload_is_complete(b"<SEC-DOCUMENT>filing</SEC-DOCUMENT>"))
        self.assertFalse(filing_payload_is_complete(b"<html><body>truncated filing"))

    def test_source_value_priority_favors_verified_numeric_gaps(self) -> None:
        verified = {"NVDA", "AMD"}
        numeric_gaps = {"NVDA", "INTC"}
        mapping_gaps = {"AMD"}
        rows = [
            {"source_document_id": "new", "ticker": "OTHER", "form_type": "10-Q", "filed_date": "2026-08-30", "review_priority": "high"},
            {"source_document_id": "nvda", "ticker": "NVDA", "form_type": "10-K", "filed_date": "2026-02-20", "review_priority": "high"},
            {"source_document_id": "amd", "ticker": "AMD", "form_type": "10-Q", "filed_date": "2026-05-01", "review_priority": "high"},
            {"source_document_id": "intc", "ticker": "INTC", "form_type": "10-Q", "filed_date": "2026-07-01", "review_priority": "high"},
        ]
        ranked = prioritize_source_rows(
            rows,
            verified_tickers=verified,
            numeric_gap_tickers=numeric_gaps,
            product_mapping_gap_tickers=mapping_gaps,
        )
        self.assertEqual([row["source_document_id"] for row in ranked], ["nvda", "amd", "intc", "new"])
        profile = source_value_profile(
            rows[1],
            verified_tickers=verified,
            numeric_gap_tickers=numeric_gaps,
            product_mapping_gap_tickers=mapping_gaps,
        )
        self.assertEqual(profile["priority_tier"], "P0_verified_product_and_numeric_gap")

    def test_source_value_priority_spreads_first_pass_across_companies(self) -> None:
        rows = [
            {"source_document_id": "a_new", "ticker": "AAA", "form_type": "10-Q", "filed_date": "2026-08-01", "review_priority": "high"},
            {"source_document_id": "a_old", "ticker": "AAA", "form_type": "10-Q", "filed_date": "2026-05-01", "review_priority": "high"},
            {"source_document_id": "b_new", "ticker": "BBB", "form_type": "10-Q", "filed_date": "2026-07-01", "review_priority": "high"},
        ]
        ranked = prioritize_source_rows(
            rows,
            verified_tickers=set(),
            numeric_gap_tickers=set(),
            product_mapping_gap_tickers=set(),
        )
        self.assertEqual([row["source_document_id"] for row in ranked], ["a_new", "b_new", "a_old"])

    def test_stable_id_is_deterministic_and_normalized(self) -> None:
        self.assertEqual(stable_id("prd", "NVDA", "H100 GPU"), stable_id("prd", "nvda", "H100-GPU"))

    def test_source_change_classification(self) -> None:
        common = {
            "source_id": "src_1",
            "ticker": "NVDA",
            "company_name": "NVIDIA",
            "source_kind": "sec_filing",
            "source_type": "10-Q",
            "cik": "0001045810",
            "accession": "x",
            "form_type": "10-Q",
            "filed_date": "2026-08-01",
            "period_end": "2026-07-31",
            "source_url": "https://www.sec.gov/example",
            "local_path": "filing.txt",
            "content_hash": "new_hash",
            "hash_method": "sha256",
            "content_size": 10,
            "generated_at": "2026-08-28T00:00:00+00:00",
            "has_local": True,
            "historical_uncached": False,
        }
        baseline = source_record(previous=None, **common)
        unchanged = source_record(previous={"content_hash": "new_hash", "hash_method": "sha256", "first_seen_at": "old"}, **common)
        changed = source_record(previous={"content_hash": "old_hash", "hash_method": "sha256", "first_seen_at": "old"}, **common)
        upgraded = source_record(previous={"content_hash": "metadata_hash", "hash_method": "size_mtime_sha256", "first_seen_at": "old"}, **common)
        self.assertEqual(baseline["change_status"], "baseline_existing")
        self.assertEqual(unchanged["change_status"], "unchanged")
        self.assertEqual(changed["change_status"], "source_changed")
        self.assertEqual(upgraded["change_status"], "hash_method_upgraded")

    def test_product_candidate_gate_rejects_marketing_and_accepts_model(self) -> None:
        self.assertTrue(candidate_is_noise("Revolutionizing AI Connectivity", "https://x.com/products"))
        self.assertFalse(candidate_is_noise("AMD EPYC 9005 Server CPUs", "https://amd.com/products/epyc"))
        self.assertTrue(
            distinctive_product_candidate(
                "AMD EPYC 9005 Server CPUs",
                "https://www.amd.com/en/products/processors/server/epyc",
            )
        )
        self.assertFalse(
            discovery_product_is_eligible(
                {"canonical_name": "PAM4", "description": "A modulation format.", "entity_class": "specific_product"}
            )
        )
        self.assertFalse(distinctive_product_candidate("Faster outcomes for every team", "https://x.com/products"))

    def test_keep_reject_boundary_is_immutable_without_review(self) -> None:
        self.assertEqual(guardrailed_tier("partial_peer", "reject"), "partial_peer")
        self.assertEqual(guardrailed_tier("reject", "core_peer"), "reject")
        self.assertEqual(guardrailed_tier("partial_peer", "core_peer"), "core_peer")
        self.assertEqual(
            promotion_state(False, "partial_peer", 0.99, binary_disagreement=True),
            "review_required",
        )

    def test_group_split_has_no_company_pair_leakage(self) -> None:
        labels = np.array(
            [label for group in range(10) for label in ["reject", "broad_reference", "adjacent_ecosystem", "partial_peer", "core_peer"]]
        )
        groups = np.array([f"pair_{group}" for group in range(10) for _ in range(5)])
        features = np.arange(len(labels) * 2, dtype=float).reshape(len(labels), 2)
        train, test = choose_group_split(features, labels, groups)
        self.assertFalse(set(groups[train]) & set(groups[test]))

    def test_human_product_creation_is_shadow_registry_only(self) -> None:
        registry = []
        aliases = []
        stats = apply_human_product_decisions(
            registry=registry,
            aliases=aliases,
            review_rows=[
                {
                    "candidate_id": "c1",
                    "ticker": "NVDA",
                    "company_name": "NVIDIA",
                    "candidate_name": "Blackwell Ultra",
                    "candidate_description": "A data-center GPU platform.",
                    "source_url": "https://www.nvidia.com/products/blackwell-ultra",
                    "human_decision": "create_product",
                    "reviewed_canonical_name": "Blackwell Ultra",
                    "reviewed_entity_class": "named_product_line",
                    "reviewed_at": "2026-08-28",
                }
            ],
            prior_by_id={},
            generated_at="2026-08-28T00:00:00+00:00",
        )
        self.assertEqual(stats["human_product_created"], 1)
        self.assertEqual(registry[0]["registry_confidence"], "0.9800")
        self.assertEqual(aliases[0]["source"], "human_product_candidate_registry")

    def test_review_import_rejects_unknown_ids_and_accepts_known_match(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            queue_fields = [
                "review_id", "match_id", "ticker", "anchor_product", "peer_ticker", "peer_product",
                "human_tier", "human_note", "human_evidence_url", "reviewed_at",
            ]
            write_csv(
                output_dir / "comparable_active_learning_review_queue.csv",
                [{"review_id": "r1", "match_id": "m1", "ticker": "NVDA", "anchor_product": "H100", "peer_ticker": "AMD", "peer_product": "MI300X"}],
                queue_fields,
            )
            review_path = output_dir / "completed.csv"
            write_csv(
                review_path,
                [
                    {"review_id": "r1", "match_id": "m1", "human_tier": "core_peer"},
                    {"review_id": "unknown", "match_id": "m2", "human_tier": "reject"},
                ],
                ["review_id", "match_id", "human_tier"],
            )
            summary = import_reviews(output_dir=output_dir, comparable_review_csv=review_path)
            self.assertEqual(summary["comparable_imported"], 1)
            self.assertEqual(summary["comparable_rejected"], 1)

    def test_product_decision_normalization(self) -> None:
        self.assertEqual(normalize_product_decision("Approved"), "create_product")
        self.assertEqual(normalize_product_decision("merge alias"), "add_alias")
        self.assertEqual(normalize_product_decision("drop"), "reject")

    def test_comparable_discovery_excludes_taxonomy_placeholders(self) -> None:
        self.assertFalse(
            discovery_product_is_eligible(
                {"canonical_name": "Network and DevOps Software offerings", "description": "Manual lane: devops.", "entity_class": "named_product_line"}
            )
        )
        self.assertFalse(
            discovery_product_is_eligible(
                {"canonical_name": "These modules", "description": "", "entity_class": "named_product_line"}
            )
        )
        self.assertTrue(
            discovery_product_is_eligible(
                {"canonical_name": "AMD EPYC 9005 Server CPUs", "description": "Server processors.", "entity_class": "named_product_line"}
            )
        )
        for noisy_name in [
            "Standard module",
            "Matter-compliant device",
            "MIL-compliant device",
            "Airgain Antenna Partner Solutions",
            "Expansive portfolio of low-power, high-bandwidth memory",
        ]:
            with self.subTest(noisy_name=noisy_name):
                self.assertFalse(
                    discovery_product_is_eligible(
                        {"canonical_name": noisy_name, "description": "", "entity_class": "named_product_line"}
                    )
                )

    def test_specific_product_gate_rejects_standards_documents_and_benchmark_ids(self) -> None:
        rejected = ["FIPS140", "AEC-Q101", "SO8-FL", "EPYC-029D", "PCN-1035"]
        for name in rejected:
            with self.subTest(name=name):
                self.assertTrue(
                    blocking_product_reason(
                        name,
                        "model_or_sku",
                        True,
                        True,
                        "https://example.com/products",
                    )
                )
        for name in ["A1000-1254AB", "TWINSCAN NXE:3800E", "YieldStar 500", "AMD EPYC 9565"]:
            with self.subTest(name=name):
                self.assertTrue(strong_model_tokens(name))

    def test_known_product_owner_guard_blocks_third_party_mentions(self) -> None:
        self.assertTrue(known_product_owner_mismatch("LTRX", "Snapdragon X75 Platform"))
        self.assertFalse(known_product_owner_mismatch("QCOM", "Snapdragon X75 Platform"))

    def test_processed_shadow_filing_path_is_available_to_exact_text_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            filing = output_dir / "filing.txt"
            filing.write_text("Our named product is Alpha 100.", encoding="utf-8")
            write_csv(
                output_dir / "processed_source_refresh_status.csv",
                [{
                    "source_url": "https://www.sec.gov/Archives/edgar/data/1/test.htm",
                    "status": "extracted_shadow",
                    "local_text_path": str(filing),
                    "local_html_path": "",
                }],
                ["source_url", "status", "local_text_path", "local_html_path"],
            )
            paths = load_official_source_paths(output_dir)
        self.assertEqual(paths["https://www.sec.gov/Archives/edgar/data/1/test.htm"], filing)

    def test_llm_alignment_rejects_cross_candidate_batch_mismatch(self) -> None:
        candidate = {
            "ticker": "OKTA",
            "product_name": "Customer Identity/Auth0, governance/privileged access",
            "evidence_quote": "Okta provides Customer Identity/Auth0, governance/privileged access services.",
            "official_text_exact_match": "true",
            "ownership_evidence": "human_reviewed_product_entity_on_official_source",
            "entity_type": "model_or_sku",
        }
        mismatched = {
            "llm_canonical_product_name": "AQ DER-1035Q",
            "llm_product_description": "AQ DER-1035Q is a Power Integrations power supply model.",
            "llm_reason": "The official page lists AQ DER-1035Q.",
            "llm_decision": "exact_product_or_model",
        }
        aligned, grounded, note = assess_result_alignment(candidate, mismatched)
        self.assertFalse(aligned)
        self.assertFalse(grounded)
        self.assertEqual(note, "llm_canonical_name_not_present_in_candidate_evidence")

    def test_llm_hard_guard_requires_exact_official_text_and_atomic_identity(self) -> None:
        row = {
            "ticker": "NVDA",
            "product_name": "NVIDIA H100",
            "entity_type": "model_or_sku",
            "official_text_exact_match": "true",
            "ownership_evidence": "direct_product_page_title_or_url",
        }
        result = {
            "llm_canonical_product_name": "NVIDIA H100",
            "llm_decision": "exact_product_or_model",
            "llm_product_description": "NVIDIA H100 is a data center GPU.",
            "llm_reason": "The official evidence names NVIDIA H100.",
            "llm_result_aligned": "true",
        }
        self.assertTrue(hard_identity_guard_passes(row, result))
        self.assertFalse(hard_identity_guard_passes({**row, "official_text_exact_match": "false"}, result))
        self.assertFalse(hard_identity_guard_passes({**row, "ownership_evidence": ""}, result))
        self.assertFalse(
            hard_identity_guard_passes(
                {**row, "product_name": "H100/A100, DGX/HGX"},
                {**result, "llm_canonical_product_name": "H100/A100, DGX/HGX"},
            )
        )

    def test_specific_product_alias_key_merges_only_conservative_variants(self) -> None:
        base = {"ticker": "ACLS", "company_name": "Axcelis Technologies", "product_name": "Purion platform"}
        plural = {**base, "product_name": "Purion platforms"}
        variant = {**base, "product_name": "Purion XE"}
        self.assertEqual(specific_alias_cluster_key(base), specific_alias_cluster_key(plural))
        self.assertNotEqual(specific_alias_cluster_key(base), specific_alias_cluster_key(variant))
        edt_rows = [
            {"company_name": "Synopsys, Inc.", "product_name": "eDT Platform"},
            {"company_name": "Synopsys, Inc.", "product_name": "Synopsys eDT Platform"},
            {"company_name": "Synopsys, Inc.", "product_name": "Synopsys Electronics Digital Twin (eDT) Platform"},
        ]
        self.assertEqual(len({specific_alias_cluster_key(row) for row in edt_rows}), 1)

    def test_filing_llm_candidate_requires_exact_same_packet_name(self) -> None:
        packet = {
            "evidence_snippet": "We experienced strong momentum in Agentforce Apps and Data 360 during the quarter."
        }
        products = [
            {
                "product_name": "Agentforce Apps",
                "product_description": "Agentforce Apps had strong momentum.",
                "ownership_phrase": "We experienced strong momentum in Agentforce Apps",
                "confidence": 0.98,
            },
            {
                "product_name": "AQ DER-1035Q",
                "product_description": "Unrelated batch result.",
                "ownership_phrase": "",
                "confidence": 0.99,
            },
        ]
        normalized = normalize_packet_products(packet, products)
        self.assertEqual([row["product_name"] for row in normalized], ["Agentforce Apps"])


if __name__ == "__main__":
    unittest.main()
