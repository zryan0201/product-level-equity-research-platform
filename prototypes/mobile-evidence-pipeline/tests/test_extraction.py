import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

from scripts import build_company_anchor as anchor, source_fetcher
from scripts.industry_router import route_company_profile
from scripts.keyword_matching import keyword_matches
from scripts.sec_filing_loader import discover_recent_filings
from scripts.source_discovery import build_prompt_profile, is_allowed_url
from scripts.utils_io import write_json


class SourceDiscoveryTests(unittest.TestCase):
    def test_prompt_requests_filings_and_product_sources(self):
        profile = build_prompt_profile("Collect 10-K filings and product pages")
        self.assertIn("sec_filing_10k", profile["requested_source_types"])
        self.assertIn("product_page", profile["requested_source_types"])

    def test_official_subdomain_and_unrelated_domain(self):
        self.assertTrue(is_allowed_url("https://investor.example.com/filing", ["example.com"]))
        self.assertFalse(is_allowed_url("https://example.com.unrelated.test/filing", ["example.com"]))

    @patch("scripts.sec_filing_loader.fetch_company_submissions")
    @patch("scripts.sec_filing_loader.resolve_cik_from_ticker", return_value=("0000000042", "Example"))
    def test_filing_discovery_uses_the_primary_document(self, _resolve, submissions):
        submissions.return_value = {"filings": {"recent": {
            "form": ["8-K", "10-K", "10-K"],
            "accessionNumber": ["42-26-11", "42-26-10", "42-25-10"],
            "filingDate": ["2026-02-01", "2026-01-20", "2025-01-20"],
            "primaryDocument": ["current.htm", "annual.htm", "annual-previous.htm"],
        }}}
        filings = discover_recent_filings("EX", form_types=("10-K",), limit_per_form=1)
        self.assertEqual(len(filings), 1)
        self.assertEqual(
            filings[0]["filing_url"], "https://www.sec.gov/Archives/edgar/data/42/422610/annual.htm",
        )


class SourceFetcherTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            "source_id": "product", "url": "https://example.com/current",
            "type": "product_page", "title": "Current", "fetch_strategy": "direct_html",
        }
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)

    def test_changed_url_forces_refetch(self):
        write_json(self.cache / "product.json", {
            "source_url": "https://example.com/old", "source_type": "product_page", "text": "Old",
        })
        with patch.object(source_fetcher, "_fetch_direct_html", return_value={"text": "New"}) as fetch:
            self.assertEqual(source_fetcher.fetch_source_document(self.source, cache_dir=self.cache)["text"], "New")
            fetch.assert_called_once()

    def test_soft_404_uses_fallback_then_caches(self):
        with (
            patch.object(source_fetcher, "_fetch_direct_html", return_value={
                "title": "Page Not Found", "text": "Cookie policy and homepage",
            }) as direct,
            patch.object(source_fetcher, "_fetch_proxy_markdown", return_value={"text": "Actual product"}) as proxy,
        ):
            first = source_fetcher.fetch_source_document(self.source, cache_dir=self.cache)
            second = source_fetcher.fetch_source_document(self.source, cache_dir=self.cache)
        self.assertEqual(first, second)
        self.assertEqual(first["text"], "Actual product")
        self.assertTrue(first["fetch_errors"])
        direct.assert_called_once()
        proxy.assert_called_once()

    @patch.object(source_fetcher, "fetch_source_document", side_effect=ValueError("No body"))
    def test_optional_failure_is_visible_and_required_failure_stops(self, _fetch):
        documents = source_fetcher.fetch_all_sources([self.source], cache_dir=self.cache)
        annotated = source_fetcher.annotate_source_inventory([self.source], documents)
        self.assertEqual(annotated[0]["fetch_status"], "unavailable")
        self.assertIn("No body", annotated[0]["fetch_error"])
        with self.assertRaisesRegex(RuntimeError, "No body"):
            source_fetcher.fetch_all_sources([{**self.source, "required": True}], cache_dir=self.cache)


class ExtractionTests(unittest.TestCase):
    def test_item_one_business_beats_safe_harbor_and_table_of_contents(self):
        description = anchor.extract_company_description(
            company_name="Example Systems",
            ten_k_text=(
                "Item 1. Business 4 Item 1A. Risk Factors 12 "
                "Our statements reflect the industries in which we operate and the beliefs and assumptions of our management. "
                "Item 1. Business General Example designs and sells networking products and enterprise security software."
            ),
            source_inventory=[], source_documents={}, description_fallback="",
        )
        self.assertEqual(description, "Example designs and sells networking products and enterprise security software.")

    def test_latest_unavailable_filing_does_not_hide_an_older_one(self):
        inventory = [
            {"source_id": "new", "type": "sec_filing_10k", "date": "2026-02-02"},
            {"source_id": "old", "type": "sec_filing_10k", "date": "2025-02-02"},
        ]
        picked = anchor.select_latest_source(inventory, "sec_filing_10k", {"old": {"text": "filing"}})
        self.assertEqual(picked["source_id"], "old")

    def test_hints_use_product_copy_instead_of_unrelated_filing_copy(self):
        product, = anchor.build_products_from_hints(
            product_hints=[{
                "product_id": "optic", "product_name": "Optic", "source_ids": ["filing", "product"],
                "description_source_id": "product", "product_family": "Coherent Optics",
                "technology_tag_hints": ["Coherent"],
            }],
            source_documents={
                "filing": {"text": "Automation, consulting and unrelated analytics."},
                "product": {"product_description": "Coherent optical transmission."},
            },
            segments=[{"segment_id": "network"}],
            technology_keywords={"coherent": ["coherent"], "automation": ["automation"]},
            deployment_keywords={}, use_case_keywords={},
        )
        self.assertEqual(product["technology_tags"], ["Coherent"])
        self.assertEqual(product["sources"], ["product", "filing"])
        self.assertFalse(keyword_matches("maintenance", "ai"))
        self.assertTrue(keyword_matches("Coherent  Optics supports AI-driven uses", "coherent optics"))

    def test_usd_thousands_convert_from_latest_fiscal_year_column(self):
        html = """<p>Operating segment revenue (in thousands, except percentage data)</p>
        <table>
          <tr><th>Fiscal Year</th></tr>
          <tr><th>2025</th><th>%*</th><th>2024</th><th>%*</th></tr>
          <tr><td>Total Networking Platforms</td><td>$</td><td>3,676,377</td><td>77.1</td>
              <td>3,042,055</td><td>75.8</td></tr>
          <tr><td>Consolidated revenue</td><td>$</td><td>4,769,507</td><td>100.0</td>
              <td>4,014,955</td><td>100.0</td></tr>
        </table>"""
        result = source_fetcher.extract_operating_segment_revenue(BeautifulSoup(html, "html.parser"))
        self.assertEqual(result["total networking platforms"], [3_676_377_000, 77.1])
        unknown_units = html.replace("in thousands", "in millions")
        self.assertEqual(source_fetcher.extract_operating_segment_revenue(
            BeautifulSoup(unknown_units, "html.parser"),
        ), {})

    def test_segment_hints_do_not_publish_unreconciled_values(self):
        with self.assertRaisesRegex(ValueError, "do not reconcile"):
            anchor.build_segments(
                company_id="ciena", company_name="Ciena", profile_name="networking_telecom_infrastructure",
                bootstrap={"segment_hints": [{"segment_id": "a", "segment_name": "A"}]},
                ten_k_source={"source_id": "10k"}, ten_k_text="",
                operating_segment_revenue={"a": [100, 30], "consolidated revenue": [200, 100]},
            )

    def test_standard_route_and_generic_fallback(self):
        common_args = dict(company_name="Example", ten_k_text="", bootstrap={})
        route = route_company_profile(**common_args, official_classifications=[
            {"standard_name": "SIC", "code": "6211", "label": "Security Brokers, Dealers, and Flotation Companies"},
        ])
        self.assertEqual(route["profile_name"], "fintech_brokerage")
        self.assertEqual(route["routing_mode"], "standard_classification")
        self.assertEqual(
            route_company_profile(**common_args, official_classifications=[])["routing_mode"],
            "generic_fallback",
        )
