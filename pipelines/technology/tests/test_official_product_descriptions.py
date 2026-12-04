from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from official_product_descriptions import parse_official_html, parse_official_pdf, same_official_host, substantive_description
from enrich_official_product_descriptions import coverage_tables, confirmed_mapping, OfficialSourceCache
from unittest.mock import patch


class OfficialDescriptionTests(unittest.TestCase):
    def test_named_description_is_exact_source_text(self):
        quote = "AX1200 is a programmable digital controller for industrial automation."
        result = parse_official_html(f"<h1>AX1200</h1><p>{quote}</p>", "AX1200", "https://owner.example/ax1200")
        self.assertEqual(result["best"]["functional_description"], quote)
        self.assertEqual(result["best"]["description_evidence_fragments"], [quote])

    def test_scoped_heading_and_lifecycle_do_not_imply_sales(self):
        result = parse_official_html("<h1>AX1200</h1><h2>100V GaN Enhancement-mode Power Transistor</h2><p>Status: Engineering Evaluation</p>", "AX1200", "https://owner.example/ax1200")
        self.assertEqual(result["lifecycle_status"], "engineering_evaluation")
        self.assertEqual(result["best"]["description_identity_context"], "AX1200")

    def test_neighboring_model_is_not_borrowed(self):
        result = parse_official_html("<h1>AX1200</h1><h2>BX9900</h2><p>A high voltage controller for industrial applications.</p>", "AX1200", "https://owner.example/ax1200")
        self.assertFalse(result["best"])

    def test_sidebar_related_and_generic_page_are_not_model_evidence(self):
        html = "<h1>Products</h1><nav>AX1200 is a programmable controller for industrial automation.</nav>"
        self.assertFalse(parse_official_html(html, "AX1200", "https://owner.example/products")["best"])
        html = "<h1>AX1200</h1><section class='related-products'><p>AX1200 is a digital controller for industrial automation.</p></section>"
        self.assertFalse(parse_official_html(html, "AX1200", "https://owner.example/products")["best"])

    def test_exact_model_column_ignores_neighbor_and_substring(self):
        html = "<table><tr><th>Part Number</th><th>Description</th></tr><tr><td>AX1200</td><td>A low power digital controller for industrial automation.</td></tr><tr><td>AX120</td><td>Request a quote</td></tr></table>"
        self.assertFalse(parse_official_html(html, "AX120", "https://owner.example/products")["best"])
        self.assertEqual(parse_official_html(html, "AX1200", "https://owner.example/products")["best"]["description_method"], "official_exact_model_description_column")

    def test_identity_only_is_not_functional_description(self):
        self.assertFalse(substantive_description("AX1200 is listed in our official product catalog.", "AX1200"))
        self.assertFalse(substantive_description("AX1200 controller", "AX1200"))

    def test_pdf_links_must_be_exact_product_and_same_official_domain(self):
        html = "<h1>AX1200</h1><a href='/AX1200.pdf'>Datasheet</a><a href='/AX12001.pdf'>Other</a><a href='https://external.example/AX1200.pdf'>AX1200</a>"
        self.assertEqual(len(parse_official_html(html, "AX1200", "https://owner.example/products")["pdf_links"]), 1)
        self.assertFalse(same_official_host("https://owner.example.evil.example/AX1200", "https://owner.example/"))
        self.assertFalse(same_official_host("https://x:secret@owner.example/AX1200", "https://owner.example/"))

    def test_compatibility_does_not_prove_this_product_function(self):
        html = "<h1>AX1200</h1><p>BX9900 is a digital controller for industrial automation compatible with AX1200.</p>"
        self.assertFalse(parse_official_html(html, "AX1200", "https://owner.example/ax1200")["best"])

    def test_faq_manual_and_marketing_are_not_functional_evidence(self):
        for quote in ["Does AX1200 support sensor processing?",
                      "Complete owner's manual covering system administration for AX1200.",
                      "They also represent a digital transformation for OEMs and their platforms.",
                      "See AX1200 in action. Our solutions engineers will configure a system for your requirements.",
                      "Block Diagram for the AX1200 Ultra-Low Power SoC"]:
            html = f"<h1>AX1200</h1><p>{quote}</p>"
            self.assertFalse(parse_official_html(html, "AX1200", "https://owner.example/ax1200")["best"])

    def test_structured_description_uses_exact_product_not_related_object(self):
        import json
        data = {"props": {"pageProps": {"contentResponse": {"entity_type": "product", "content": {
            "label": "AX1200", "description": "<p>100V GaN Enhancement-mode Power Transistor</p>"}}}}}
        html = f'<h1>AX1200</h1><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
        result = parse_official_html(html, "AX1200", "https://owner.example/ax1200")
        self.assertEqual(result["best"]["functional_description"], "AX1200: 100V GaN Enhancement-mode Power Transistor")
        self.assertFalse(parse_official_html(html, "AX120", "https://owner.example/ax1200")["best"])

    def test_truncated_meta_tail_is_removed_not_invented(self):
        html = '<title>AX1200</title><meta name="description" content="AX1200 is a programmable sensor for low-power industrial monitoring. A dependable tool, the...">'
        result = parse_official_html(html, "AX1200", "https://owner.example/ax1200")
        self.assertEqual(result["best"]["functional_description"], "AX1200 is a programmable sensor for low-power industrial monitoring.")

    def test_display_typography_repairs_punctuation_without_changing_raw_quote(self):
        quote = "AX1200 is a digital controller \u00e2\u0080\u0094 for industrial automation."
        result = parse_official_html(f"<h1>AX1200</h1><p>{quote}</p>", "AX1200", "https://owner.example/ax1200")
        self.assertIn("\u2014", result["best"]["functional_description"])
        self.assertEqual(result["best"]["description_evidence_quote"], quote)

    def test_longer_named_variant_is_not_base_model(self):
        html = "<h1>Apollo2 Thin</h1><p>The Apollo2 Thin SoC is an ultra-low power integrated processor for battery-powered devices.</p>"
        result = parse_official_html(html, "Apollo2", "https://owner.example/apollo2-thin", ("Apollo2", "Apollo2 Thin"))
        self.assertFalse(result["best"])

    def test_unconfirmed_mappings_do_not_meet_revenue_lane_target(self):
        products = [{"verified_product_id": str(i), "ticker": "T", "display_description_status": "functional_evidence_available",
                     "description_diversity_fingerprint": str(i)} for i in range(6)]
        mappings = [{"verified_product_id": str(i), "mapped_revenue_lane_rank": "1",
                     "automation_decision": "auto_accepted_direct" if i < 2 else "human_exception_required"} for i in range(6)]
        company, lanes = coverage_tables(products, mappings, [{"ticker": "T", "lane_rank": "1", "lane_name": "Devices"}],
                                        [{"ticker": "T"}, {"ticker": "UNSEEN"}])
        self.assertEqual(lanes[0]["functional_description_count"], 2)
        self.assertEqual(lanes[0]["unconfirmed_mapping_count"], 4)
        self.assertEqual(lanes[0]["minimum_gap"], 1)
        self.assertEqual(company[1]["description_gap"], 3)

    def test_duplicate_descriptions_are_not_diverse_products_for_target(self):
        products = [{"verified_product_id": str(i), "ticker": "T", "display_description_status": "functional_evidence_available",
                     "description_diversity_fingerprint": "same_text"} for i in range(3)]
        mappings = [{"verified_product_id": str(i), "mapped_revenue_lane_rank": "1", "automation_decision": "auto_accepted_direct"} for i in range(3)]
        _, lanes = coverage_tables(products, mappings, [{"ticker": "T", "lane_rank": "1", "lane_name": "Devices"}], [{"ticker": "T"}])
        self.assertEqual(lanes[0]["minimum_gap"], 2)

    def test_network_private_addresses_are_blocked(self):
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
            with self.assertRaises(ValueError):
                OfficialSourceCache.validate_public_url("https://owner.example/model", "https://owner.example/")
            with self.assertRaises(ValueError):
                OfficialSourceCache.validate_public_url("https://owner.example/model", "https://owner.example/", True)

    def test_synthetic_proxy_dns_requires_explicit_opt_in(self):
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("198.18.0.19", 443)),
                                                      (10, 1, 6, "", ("::ffff:0:c612:13", 443))]):
            with self.assertRaises(ValueError):
                OfficialSourceCache.validate_public_url("https://owner.example/model", "https://owner.example/")
            OfficialSourceCache.validate_public_url("https://owner.example/model", "https://owner.example/", True)

    def test_cache_reuses_valid_local_content_and_rejects_tampering(self):
        from continuous_intelligence_common import sha256_file, write_csv
        from enrich_official_product_descriptions import MANIFEST_FIELDS
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            html = path / "model.html"
            html.write_text("<h1>AX1200</h1>", encoding="utf-8")
            url = "https://owner.example/AX1200"
            write_csv(path / "source_manifest.csv", [{"source_url": url, "status": "ok", "local_path": str(html),
                                                     "sha256": sha256_file(html)}], MANIFEST_FIELDS)
            with patch("enrich_official_product_descriptions.read_json", return_value={}):
                cache = OfficialSourceCache(path, path)
            self.assertTrue(cache.get(url, url, "T"))
            self.assertEqual(cache.requests, 0)
            html.write_text("tampered", encoding="utf-8")
            self.assertFalse(cache.get(url, url, "T"))

    def test_pdf_columns_preserve_exact_paragraph_evidence(self):
        import fitz
        from official_product_structure import product_text
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "AX1200.pdf"
            with fitz.open() as doc:
                page = doc.new_page()
                page.insert_text((40, 35), "AX1200")
                page.insert_textbox(fitz.Rect(40, 60, 260, 260), "AX1200 is a digital controller for industrial automation and voltage monitoring in complex manufacturing systems.")
                page.insert_textbox(fitz.Rect(290, 60, 520, 260), "Features\nUnrelated features in an adjacent column must not split the source paragraph.")
                doc.save(path)
            result = parse_official_pdf(path, "AX1200")
            self.assertTrue(result["best"])
            self.assertIn(product_text(result["best"]["description_evidence_quote"]), product_text(result["text"]))

    def test_integrated_stage_is_offline_repeatable_and_preserves_original_fields(self):
        from contextlib import ExitStack
        from continuous_intelligence_common import write_csv, read_csv, sha256_file
        from enrich_official_product_descriptions import MANIFEST_FIELDS, build_description_enrichment
        import build_continuous_intelligence_v2 as orchestrator
        with tempfile.TemporaryDirectory() as temp:
            shadow = Path(temp)
            output = shadow / "description_enrichment"
            revenue = shadow / "revenue"
            html = shadow / "AX1200.html"
            html.write_text("<h1>AX1200</h1><p>AX1200 is a digital controller for industrial automation.</p>")
            product = {"verified_product_id": "P", "ticker": "T", "company_name": "Test", "product_name": "AX1200",
                       "source_url": "https://owner.example/AX1200", "product_detail_url": "https://owner.example/AX1200",
                       "description": "AX1200 is listed in the product catalog.",
                       "description_status": "catalog_identity_only_requires_detail_page"}
            source_path = shadow / "verified_specific_product_registry_llm_guarded.csv"
            write_csv(source_path, [product], list(product))
            original_hash = sha256_file(source_path)
            write_csv(output / "source_manifest.csv", [{"source_url": product["source_url"], "status": "ok",
                       "content_type": "text/html", "local_path": str(html), "sha256": sha256_file(html)}], MANIFEST_FIELDS)
            write_csv(revenue / "canonical_company_universe.csv", [{"ticker": "T"}], ["ticker"])
            with ExitStack() as stack:
                for name in ["build_incremental_source_registry", "build_canonical_product_registry", "build_verified_specific_product_layer",
                             "build_new_comparable_discovery", "build_hybrid_comparable_engine_v2", "build_protected_manifest"]:
                    stack.enter_context(patch.object(orchestrator, name, return_value={}))
                stack.enter_context(patch.object(orchestrator, "audit_continuous_intelligence_upgrade", return_value={"required_fail_count": 0}))
                stack.enter_context(patch("requests.Session.get", side_effect=AssertionError("Network forbidden in offline stage")))
                summary = orchestrator.build_continuous_intelligence_v2(output_dir=shadow, db_path=shadow / "unused.db",
                                                                       product_revenue_output_dir=revenue, cache_only_llm=True)
                self.assertEqual(summary["status"], "pass")
                self.assertEqual(summary["official_product_description_enrichment"]["new_functional_descriptions"], 1)
                first_hash = sha256_file(output / "enriched_product_registry.csv")
                build_description_enrichment(shadow_dir=shadow, revenue_dir=revenue)
            self.assertEqual(first_hash, sha256_file(output / "enriched_product_registry.csv"))
            self.assertEqual(original_hash, sha256_file(source_path))
            self.assertEqual(read_csv(output / "enriched_product_registry.csv")[0]["description"], product["description"])


if __name__ == "__main__":
    unittest.main()
