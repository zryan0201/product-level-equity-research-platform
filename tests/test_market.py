from datetime import date
import unittest

from etl.refresh_market import build_market, registry


TODAY = date(2026, 12, 28)
BASE = {"as_of": "2026-12-10", "quarter": "2026Q3", "companies": {"ABC": {"cik": 42}}}
INDEX = b"""42|A|10-Q|2026-12-23|edgar/data/42/0000000042-26-000023.txt
42|A|8-K|2026-12-22|edgar/data/42/0000000042-26-000022.txt
42|A|10-Q|2026-12-24|edgar/data/99/0000000042-26-000024.txt
42|A|10-Q|2026-12-29|edgar/data/42/0000000042-26-000025.txt
42|A|10-Q|2026-12-23|edgar/data/42/untrusted.txt
54|B|8-K|2026-12-23|edgar/data/54/0000000054-26-000056.txt"""
ROWS = {"fields": ["cik", "name", "ticker", "exchange"],
        "data": [[42, "A", "ABC", "Nasdaq"], [54, "B", "BBB", "NYSE"], [70, "C", "CCC", "OTC"]]}


def facts(cik, start="2026-09-01"):
    fact = {"start": start, "end": "2026-11-30", "filed": "2026-12-23", "val": 123,
            "accn": "0000000042-26-000023", "form": "10-Q"}
    return {"cik": cik, "facts": {"us-gaap": {"Revenues": {"units": {"USD": [fact]}}}}}


class MarketTest(unittest.TestCase):
    def feed(self, fetch=facts, prior=None):
        return build_market(TODAY, registry(ROWS, [], TODAY), [INDEX, INDEX], BASE, prior or {}, fetch)

    def test_listing_first_seen_and_delisting(self):
        initial = registry(ROWS, [], TODAY)
        self.assertEqual(set(initial), {"ABC", "BBB"})
        self.assertNotIn("firstSeen", initial["ABC"])
        old = [{"ticker": "ABC", "cik": 41}, initial["BBB"], {"ticker": "DEL", "cik": 21}]
        refreshed = registry(ROWS, old, TODAY)
        self.assertEqual(refreshed["ABC"]["firstSeen"], TODAY.isoformat())
        self.assertNotIn("firstSeen", refreshed["BBB"])
        self.assertNotIn("DEL", refreshed)

    def test_validated_links_and_latest_quarter(self):
        result = self.feed()
        self.assertEqual([f["form"] for f in result["filings"]["42"]], ["10-Q", "8-K"])
        self.assertEqual(result["updates"]["ABC"]["quarter"], "2026Q4")
        self.assertNotIn("BBB", result["updates"])

    def test_no_misattribution(self):
        for fetch in (lambda _: facts(54), lambda _: facts(42, "2026-01-01"), lambda _: None):
            result = self.feed(fetch)
            self.assertFalse(result["updates"])
            self.assertIn("42", result["filings"])
        recycled = registry(ROWS, [], TODAY)
        recycled["ABC"]["cik"] = 54
        result = build_market(TODAY, recycled, [INDEX], BASE, {}, self.fail)
        self.assertFalse(result["updates"])

    def test_refuse_rollback_and_keep_verified_amount(self):
        with self.assertRaises(ValueError):
            self.feed(prior={"through": "2026-12-26"})
        prior = self.feed()
        self.assertEqual(self.feed(self.fail, prior)["updates"], prior["updates"])
