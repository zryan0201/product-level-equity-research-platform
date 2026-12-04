import unittest

from product_revenue.revenue_discovery import discover_scopes, discover_ir_links, build_identity_links, version_rows
from product_revenue.specific_product_revenue_evidence import narrative_claims


class RevenueDiscoveryTests(unittest.TestCase):
    def fact(self, name="Agentforce Apps", kind="product_or_service", ticker="CRM"):
        return {"ticker": ticker, "member_label": name, "dimension_type": kind, "source_url": "https://www.sec.gov/Archives/test"}

    def product(self, name="Agentforce Apps", ticker="CRM", identity="p1"):
        return {"ticker": ticker, "product_name": name, "verified_product_id": identity, "official_source_verified": "yes", "aliases": "[]"}

    def test_exact_strict_product_can_nominate_scope(self):
        scopes, rows = discover_scopes([self.fact()], [self.product()], [], [], [])
        self.assertEqual(len(scopes), 1)
        self.assertEqual(scopes[0]["granularity"], "named_reporting_scope")
        self.assertIn("pending_source_replay", rows[0]["decision"])

    def test_generic_and_segment_never_auto_promote(self):
        for name, kind in [("Software", "product_or_service"), ("Agentforce Apps", "segment")]:
            scopes, _ = discover_scopes([self.fact(name, kind)], [self.product(name)], [], [], [])
            self.assertFalse(scopes)

    def test_ticker_scoped_identity(self):
        scopes, _ = discover_scopes([self.fact()], [self.product(ticker="OTHER")], [], [], [])
        self.assertFalse(scopes)

    def test_ambiguous_alias_stays_review(self):
        scopes, rows = discover_scopes([self.fact()], [self.product(), self.product(identity="p2")], [], [], [])
        self.assertFalse(scopes)
        self.assertEqual(rows[0]["decision"], "ambiguous_identity_review")

    def test_legacy_exact_is_not_auto_verified(self):
        legacy = {"ticker": "CRM", "entity_name": "Agentforce Apps", "entity_cleaning_decision": "keep"}
        scopes, rows = discover_scopes([self.fact()], [], [legacy], [], [])
        self.assertFalse(scopes)
        self.assertIn("requires_grain", rows[0]["decision"])

    def test_observed_official_links_only(self):
        html = '<a href="/earnings/2026">Financial results</a><a href="https://evil.test/earnings">Results</a><a href="javascript:alert(1)">earnings</a>'
        self.assertEqual(len(discover_ir_links(html, "https://ir.example.com/", "X")), 1)

    def test_source_version_id_distinguishes_filings(self):
        rows = version_rows([{**self.fact(), "accession": "a"}, {**self.fact(), "accession": "b"}])
        self.assertNotEqual(rows[0]["source_fact_version_id"], rows[1]["source_fact_version_id"])

    def test_family_does_not_link_child(self):
        links = build_identity_links([{"scope_id":"s", "observation_id":"o", "ticker":"CRM"}],
            [{"scope_id":"s", "product_name":"Agentforce Apps", "aliases":[]}], [self.product("Agentforce Sales")], [])
        self.assertFalse(links)

    def test_azure_lower_bound_not_point(self):
        result = narrative_claims("This year, Azure surpassed $75 billion in revenue.", {"narrative_aliases": ["Azure"]})
        self.assertEqual(result[0]["reported_lower_bound"], 75e9)
        self.assertEqual(result[0]["revenue_amount"], "")

    def test_forecast_not_revenue(self):
        self.assertFalse(narrative_claims("Azure is expected to surpass $75 billion in revenue.", {"narrative_aliases": ["Azure"]}))


if __name__ == "__main__":
    unittest.main()
