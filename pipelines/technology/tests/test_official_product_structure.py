from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from official_product_structure import exact_product_phrase, extract_structured_products
from run_specific_product_llm_verification import canonical_model_identity_matches, hard_identity_guard_passes, retryable_llm_failure, retain_previous_pending_verifications, preserve_same_source_descriptions
from refresh_official_product_pages_shadow import prioritize_product_pages
from build_verified_specific_product_layer import choose_best_evidence


class OfficialProductStructureTests(unittest.TestCase):
    def test_corporate_suffix_change_does_not_invalidate_same_source_description(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "source.txt"
            quote = "AX1200 is a controller offered by Test Inc."
            path.write_text(quote, encoding="utf-8")
            old = {"verified_product_id": "p", "ticker": "T", "product_name": "AX1200",
                   "source_url": "https://official.example/products", "local_evidence_path": str(path),
                   "description": "AX1200 is a controller offered by Test.", "evidence_quote": quote,
                   "description_status": "llm_compressed_official_evidence", "llm_description_grounded": "true"}
            new = {**old, "description": quote, "ownership_evidence": "direct_product_page_title_or_url"}
            self.assertEqual(preserve_same_source_descriptions([old], [new]), 1)

    def test_description_reuse_requires_same_product_source_and_present_quote(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "source.txt"
            quote = "AX1200 is our digital controller for industrial applications."
            path.write_text(quote, encoding="utf-8")
            old = {"verified_product_id": "p", "ticker": "T", "product_name": "AX1200",
                   "source_url": "https://official.example/products", "local_evidence_path": str(path),
                   "description": "AX1200 is an industrial controller.", "evidence_quote": quote,
                   "description_status": "llm_compressed_official_evidence", "llm_description_grounded": "true"}
            new = {**old, "description": "AX1200 is in the catalog.", "ownership_evidence": "official_catalog_model_column"}
            self.assertEqual(preserve_same_source_descriptions([old], [new]), 1)
            self.assertEqual(new["description"], old["description"])
            new.update(description="New description", source_url="https://official.example/new")
            self.assertEqual(preserve_same_source_descriptions([old], [new]), 0)
            new["source_url"] = old["source_url"]
            path.write_text("Different source contents.", encoding="utf-8")
            self.assertEqual(preserve_same_source_descriptions([old], [new]), 0)

    def test_cache_outage_retains_only_prior_evidence_and_not_rejected_products(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "official.txt"
            source.write_text("Our AX1200 controller and AX1201 controller.", encoding="utf-8")
            prior = [{"verified_product_id": name, "ticker": "TEST", "product_name": name,
                      "local_evidence_path": str(source), "entity_type": "named_product_candidate",
                      "llm_decision": "exact_product_or_model"} for name in ["AX1200", "AX1201"]]
            queue = [{"ticker": "TEST", "product_name": "AX1200", "review_reason": "llm_not_executed"},
                     {"ticker": "TEST", "product_name": "AX1201", "review_reason": "not_company_owned"},
                     {"ticker": "TEST", "product_name": "AX1202", "review_reason": "llm_not_executed"}]
            rows, carried = retain_previous_pending_verifications(prior, [], queue)
            self.assertEqual(carried, 1)
            self.assertEqual([row["product_name"] for row in rows], ["AX1200"])
            self.assertEqual(rows[0]["entity_type"], "model_or_sku")

    def test_named_catalog_label_does_not_replace_full_official_description(self):
        label = {"product_name": "Example Studio", "source_type": "official_company_product_page",
                 "structural_ownership_evidence": "official_catalog_exact_product_link",
                 "structural_evidence_path": "/cached/page.html"}
        full = {"product_name": "Example Studio", "source_type": "official_company_product_page",
                "product_description": "Example Studio is our simulation software."}
        self.assertEqual(choose_best_evidence([label, full]), full)

    def test_canonical_name_cannot_switch_to_a_neighboring_model(self):
        self.assertTrue(canonical_model_identity_matches("X1600P", "Blaize Xplorer X1600P"))
        self.assertFalse(canonical_model_identity_matches("CM5162P", "CM5162E"))
        self.assertFalse(canonical_model_identity_matches("NXE:3400C", "NXE:3400"))

    def test_network_failure_is_retryable_but_real_insufficient_evidence_is_not(self):
        self.assertTrue(retryable_llm_failure({"llm_reason": "LLM request failed."}))
        self.assertTrue(retryable_llm_failure({"llm_reason": "LLM response missing candidate."}))
        self.assertFalse(retryable_llm_failure({"llm_reason": "Official source does not establish ownership."}))

    def test_page_selection_spreads_across_uncovered_companies(self):
        rows = [{"ticker": "A", "source_url": "/1"}, {"ticker": "A", "source_url": "/2"},
                {"ticker": "B", "source_url": "/1"}, {"ticker": "C", "source_url": "/1"}]
        result = prioritize_product_pages(rows, {"A": 8, "B": 0, "C": 0})
        self.assertEqual([r["ticker"] for r in result], ["B", "C", "A", "A"])

    def test_product_link_requires_exact_model_and_same_owner_domain(self):
        html = '''<main><a href="/products/controllers/ax1200">AX1200</a>
        <a href="/products/controllers/ax1200">AX120</a>
        <a href="https://partner.example/products/bx2000">BX2000</a>
        <a href="/news/cx3000">CX3000</a></main>'''
        rows = extract_structured_products(html, "https://owner.example/products/controllers")
        self.assertEqual([r["product_name"] for r in rows], ["AX1200"])
        self.assertEqual(rows[0]["product_detail_url"], "https://owner.example/products/controllers/ax1200")

    def test_model_column_does_not_admit_specs_or_package_ids(self):
        html = '''<table><tr><th>Part Number</th><th>Package</th><th>Interface</th></tr>
        <tr><td>AX1200<br>AX1201</td><td>D2PAK</td><td>PCIe 5.0</td></tr></table>'''
        rows = extract_structured_products(html, "https://owner.example/products/power")
        self.assertEqual({r["product_name"] for r in rows}, {"AX1200", "AX1201"})

    def test_compatibility_context_and_partner_page_do_not_prove_ownership(self):
        html = '<div>Compatible with <a href="/products/ax1200">AX1200</a></div>'
        self.assertEqual(extract_structured_products(html, "https://owner.example/products"), [])
        html = '<a href="/products/ax1200">AX1200</a>'
        self.assertEqual(extract_structured_products(html, "https://owner.example/partners"), [])

    def test_trademark_and_substring_matching(self):
        self.assertTrue(exact_product_phrase("OmniTrack", "Our OmniTrack\u00ae product"))
        self.assertFalse(exact_product_phrase("AX120", "AX1200"))

    def test_family_membership_is_not_itself_a_model_rejection(self):
        row = {"ticker": "TEST", "product_name": "AX1201", "entity_type": "model_or_sku",
               "official_text_exact_match": "true", "ownership_evidence": "official_catalog_model_column"}
        result = {"llm_canonical_product_name": "AX1201", "llm_result_aligned": "true",
                  "llm_decision": "exact_product_or_model", "llm_product_description": "AX1201 is a controller within the AX family."}
        self.assertTrue(hard_identity_guard_passes(row, result))
        result["llm_product_description"] = "AX1201 is a family of controllers."
        self.assertFalse(hard_identity_guard_passes(row, result))


if __name__ == "__main__":
    unittest.main()
