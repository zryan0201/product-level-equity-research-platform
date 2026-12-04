import copy
import unittest

from scripts.build_app_payload import enrich_comparison
from scripts.build_comparison_pipeline import (
    build_anchor_proxy_basis, build_comparison_record, classify_terms, extract_product_features,
    infer_anchor_proxy_level, rank_peer_companies, select_best_matches, sum_reported_segment_revenue,
)
from scripts.public_company_filters import is_current_public_company
from scripts.research_integrity import validate_research_links
from scripts.schemas import COMPARISON_SCHEMA, validate_record


def product(product_id, name, family, tags, source_id):
    return {
        "product_id": product_id, "product_name": name, "product_family": family,
        "segment_id": "network", "description": name, "technology_tags": tags,
        "deployment_context": ["datacenter interconnect", "cloud"],
        "customer_use_cases": ["transport", "capacity expansion"],
        "sources": [source_id], "importance_note": "Used by service providers.",
    }


class ResearchPipelineTests(unittest.TestCase):
    def setUp(self):
        self.segment = {
            "segment_id": "network", "segment_name": "Networking Platforms",
            "revenue": None, "revenue_percent": None, "sources": ["filing"],
        }
        self.wave = product("wave", "WaveLogic", "Coherent Optics", ["coherent optics"], "wave-page")
        self.pse = product("pse", "PSE-6s Coherent Optics", "Coherent Optics", ["coherent optics"], "pse-page")
        self.automation = product("auto", "Service Lifecycle Automation", "Automation", ["automation"], "auto-page")
        self.anchor = {
            "company_id": "ciena", "segments": [self.segment], "products": [self.wave], "sources": ["filing"],
        }
        self.peer = {
            "company_id": "nokia", "ticker": "NOK", "exchange": "NYSE", "name": "Nokia",
            "primary_market_focus": ["optical networking"], "sources": ["pse-page"],
        }
        self.catalog = [{"peer_company": self.peer, "products": [self.pse, self.automation]}]
        self.anchor_sources = [{"source_id": k, "url": f"https://ciena.example/{k}"} for k in ("filing", "wave-page")]
        self.peer_sources = [{"source_id": k, "url": f"https://nokia.example/{k}"} for k in ("pse-page", "auto-page")]

    def compare(self, peer_product, signals=None):
        return build_comparison_record(
            self.anchor, self.wave, self.segment, None, self.peer, peer_product, pair_signals=signals,
        )

    def validate_links(self, comparison):
        validate_research_links(self.anchor, self.catalog, [comparison], self.anchor_sources, self.peer_sources)

    def test_coherent_families_match_with_a_traceable_reason(self):
        signals = {}
        comparison = self.compare(self.pse, signals)
        validate_record(comparison, COMPARISON_SCHEMA, schema_name="test comparison")
        self.validate_links(comparison)
        self.assertEqual(comparison["status"], "candidate_for_review")
        self.assertEqual(comparison["confidence_label"], "high")
        audit = signals[comparison["comparison_id"]]
        self.assertIn("coherent optics", audit["technology_overlap"])
        self.assertEqual(audit["anchor_lane"], "optical")
        self.assertEqual(comparison["evidence"][0]["claim_kind"], "product_description_summary")

    def test_shared_deployment_context_cannot_create_an_unrelated_match(self):
        self.assertIsNone(self.compare(self.automation))
        self.assertEqual(extract_product_features(self.automation)["lane"], "automation")
        self.assertEqual(classify_terms(["Maintenance and knowledge"], {"cloud and ai": ["ai"], "edge": ["edge"]}), set())

    def test_unknown_and_zero_revenue_are_distinct(self):
        self.assertIsNone(sum_reported_segment_revenue([self.segment, {"revenue": 150}]))
        self.assertIsNone(sum_reported_segment_revenue([]))
        self.assertEqual(sum_reported_segment_revenue([{"revenue": 0}, {"revenue": 150}]), 150)
        self.assertEqual(infer_anchor_proxy_level(self.wave, self.segment), "segment_membership")
        self.assertIn("unavailable", build_anchor_proxy_basis(self.wave, self.segment))
        comparison = self.compare(self.pse)
        source_lookup = {source["source_id"]: source for source in [*self.anchor_sources, *self.peer_sources]}
        enriched = enrich_comparison(comparison, source_lookup)
        self.assertIsNone(enriched["anchor_company_total_revenue"])
        self.assertFalse(enriched["anchor_product_revenue_known"])
        self.assertEqual(enriched["evidence"][0]["source_url"], "https://ciena.example/wave-page")

    def test_links_reject_wrong_company_unrelated_evidence_and_unavailable_sources(self):
        comparison = self.compare(self.pse)
        with self.assertRaisesRegex(ValueError, "does not own"):
            self.validate_links({**comparison, "peer_company_id": "other-company"})
        bad_evidence = [{"source_id": "filing"}, {"source_id": "pse-page"}]
        with self.assertRaisesRegex(ValueError, "both compared products"):
            self.validate_links({**comparison, "evidence": bad_evidence})
        self.anchor_sources[1]["fetch_status"] = "unavailable"
        with self.assertRaisesRegex(ValueError, "unavailable source"):
            self.validate_links(comparison)

    def test_links_reject_duplicate_source_ids_and_bad_segment_links(self):
        comparison = self.compare(self.pse)
        self.peer_sources.append(copy.deepcopy(self.anchor_sources[0]))
        with self.assertRaisesRegex(ValueError, "Duplicate source_id"):
            self.validate_links(comparison)
        self.peer_sources.pop()
        self.wave["segment_id"] = "unknown"
        with self.assertRaisesRegex(ValueError, "unknown segment"):
            self.validate_links(comparison)

    def test_only_public_peers_can_reach_a_published_comparison(self):
        self.peer["public_company_verification"] = {
            "is_current_public_company": False, "verification_notes": [],
        }
        self.assertFalse(is_current_public_company(self.peer))
        with self.assertRaisesRegex(ValueError, "ineligible peer"):
            self.validate_links(self.compare(self.pse))
        self.peer["public_company_verification"]["is_current_public_company"] = True
        self.assertTrue(is_current_public_company(self.peer))
        self.peer["company_status"] = "acquired"
        self.assertFalse(is_current_public_company(self.peer))

    def test_deduplication_and_ranking_are_deterministic(self):
        comparison = self.compare(self.pse)
        selected = select_best_matches([comparison, copy.deepcopy(comparison)])
        self.assertEqual(len(selected), 1)
        ranked = rank_peer_companies(selected, self.catalog)
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["peer_company_id"], "nokia")
        self.assertEqual(rank_peer_companies([], self.catalog), [])
