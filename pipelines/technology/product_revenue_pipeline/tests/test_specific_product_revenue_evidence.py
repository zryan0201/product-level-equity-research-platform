import csv
import json
from pathlib import Path
import tempfile
import unittest

from bs4 import BeautifulSoup

from product_revenue.specific_product_revenue_evidence import (
    build_specific_revenue_evidence, claim_period_verified, consolidate, digest,
    expand_comparative_facts, filing_display_date, filing_fiscal_label, historical_total, narrative_claims, replay_xbrl_fact,
    valid_period, validate_unit_asp_pair, write_csv, write_json, official_results_section,
)


def scope(name="MI308"):
    return {"scope_id": "AMD:mi308", "ticker": "AMD", "product_name": name,
            "granularity": "specific_model", "aliases": [name], "narrative_aliases": [name]}


def filing():
    contexts, values = [], []
    for year in [2024, 2025]:
        for kind, amount in [("total", "1,000"), ("product", "250")]:
            member = '<xbrli:segment><xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">test:MI308Member</xbrldi:explicitMember></xbrli:segment>' if kind == "product" else ""
            contexts.append(f'<xbrli:context id="{kind}{year}"><xbrli:entity><xbrli:identifier>1</xbrli:identifier>{member}</xbrli:entity><xbrli:period><xbrli:startDate>{year}-01-01</xbrli:startDate><xbrli:endDate>{year}-12-31</xbrli:endDate></xbrli:period></xbrli:context>')
            values.append(f'<tr><td>MI308</td><td><ix:nonFraction name="us-gaap:Revenues" contextRef="{kind}{year}" unitRef="usd" scale="3">{amount}</ix:nonFraction></td></tr>')
    return '<html><xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>' + ''.join(contexts) + '<table>' + ''.join(values) + '</table></html>'


def fact(path):
    return {"ticker": "AMD", "source_local_path": str(path), "source_url": "https://www.sec.gov/Archives/edgar/data/1/report.htm",
            "sec_cik": "0000000001", "period_start": "2025-01-01", "period_end": "2025-12-31", "period_type": "FY",
            "context_id": "product2025", "axis_name": "srt:ProductOrServiceAxis", "member_name": "test:MI308Member",
            "member_label": "MI308", "dimension_type": "product_or_service", "revenue_amount": "250000",
            "company_total_revenue": "1000000", "xbrl_concept": "Revenues", "filing_date": "2026-02-01"}


class SpecificRevenueEvidenceTests(unittest.TestCase):
    def test_mi308_actual_china_sales_not_inventory_reserve(self):
        text = "We released $360 million of inventory reserves. Fourth quarter MI308 revenue to China was approximately $390 million."
        rows = narrative_claims(text, scope())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["revenue_amount"], 390_000_000)
        self.assertEqual(rows[0]["geography"], "China")
        self.assertEqual(rows[0]["is_global_product_total"], "no")
        self.assertTrue(rows[0]["source_quote"].startswith("Fourth"))

    def test_first_sentence_quote_is_not_truncated(self):
        text = "MI308 revenue was $390 million."
        self.assertEqual(narrative_claims(text, scope())[0]["source_quote"], text)

    def test_h20_customer_subset_not_global_or_inventory_income(self):
        text = "NVIDIA benefited from a $180 million release of previously reserved H20 inventory, from approximately $650 million in unrestricted H20 sales to a customer outside of China."
        row = narrative_claims(text, scope("H20"))[0]
        self.assertEqual(row["revenue_amount"], 650_000_000)
        self.assertEqual(row["customer_scope"], "one_customer_only")
        self.assertEqual(row["geography"], "outside_China")
        self.assertEqual(row["is_global_product_total"], "no")

    def test_instinct_lower_bound_has_no_point_estimate(self):
        row = narrative_claims("We delivered more than $5 billion of AMD Instinct accelerator revenue.", scope("AMD Instinct accelerator"))[0]
        self.assertEqual(row["revenue_amount"], "")
        self.assertEqual(row["reported_lower_bound"], 5_000_000_000)

    def test_blackwell_is_family_not_child_sku(self):
        text = "We delivered $11.0 billion of Blackwell architecture revenue in the fourth quarter of fiscal 2025."
        self.assertEqual(narrative_claims(text, scope("Blackwell architecture"))[0]["revenue_amount"], 11_000_000_000)
        self.assertEqual(narrative_claims(text, scope("GB200")), [])

    def test_projections_and_nonrevenue_metrics_do_not_create_actuals(self):
        for text in ["We expect MI308 revenue of $100 million.", "MI308 revenue of $100 million is expected next quarter.",
                     "MI308 revenue was $100 million in the forecast.", "MI308 revenue was $100 million, not actual sales.",
                     "MI308 inventory charges were $100 million.", "MI308 annual recurring revenue was $100 million.",
                     "MI308 backlog was $100 million.", "MI308 revenue declined by $100 million."]:
            with self.subTest(text=text):
                self.assertEqual(narrative_claims(text, scope()), [])

    def test_cumulative_claims_not_forced_into_quarter(self):
        self.assertEqual(narrative_claims("MI308 revenue was $50 million to date.", scope()), [])

    def test_unrecognized_restricted_geography_not_promoted_to_worldwide(self):
        row = narrative_claims("We recorded $100 million of MI308 sales in Japan.", scope())[0]
        self.assertEqual(row["is_global_product_total"], "no")

    def test_customer_cohort_not_promoted_to_all_customers(self):
        row = narrative_claims("We recorded $100 million of MI308 sales to two customers.", scope())[0]
        self.assertEqual(row["customer_scope"], "specified_customer_subset")
        self.assertEqual(row["is_global_product_total"], "no")

    def test_model_name_boundaries(self):
        self.assertEqual(narrative_claims("XMI308 revenue was $100 million.", scope()), [])
        self.assertEqual(narrative_claims("MI308X revenue was $100 million.", scope()), [])

    def test_multiword_alias_whitespace(self):
        self.assertEqual(len(narrative_claims("AMD  Instinct revenue was $5 billion.", scope("AMD Instinct"))), 1)

    def test_periods_reject_ytd_and_invalid_dates(self):
        self.assertTrue(valid_period("2025-01-01", "2025-03-31", "Q"))
        self.assertFalse(valid_period("2025-01-01", "2025-06-30", "Q"))
        self.assertFalse(valid_period("bad", "2025-06-30", "Q"))

    def test_dei_formatted_date_keeps_fiscal_label_tied_to_filing(self):
        self.assertEqual(str(filing_display_date("September 27, 2025")), "2025-09-27")
        self.assertEqual(str(filing_display_date("2025-09-27")), "2025-09-27")
        self.assertEqual(str(filing_display_date("September 27 , 2025")), "2025-09-27")
        with self.assertRaises(ValueError):
            filing_display_date("September 2025")

    def test_explicit_fiscal_heading_resolves_different_dei_convention(self):
        html = '<ix:nonNumeric name="dei:DocumentFiscalYearFocus">2025</ix:nonNumeric><ix:nonNumeric name="dei:DocumentPeriodEndDate">January 31 , 2026</ix:nonNumeric>'
        soup = BeautifulSoup(html, "html.parser")
        self.assertEqual(filing_fiscal_label(soup, "2026-01-31")[0], "")
        soup = BeautifulSoup(html + '<p>Highlights from Fiscal 2026</p>', "html.parser")
        self.assertEqual(filing_fiscal_label(soup, "2026-01-31")[0], "2026")
        self.assertEqual(filing_fiscal_label(soup, "2025-01-31")[0], "2025")

    def test_release_title_not_enough_for_claim_period(self):
        source = {"single_quarter_results_context": True}
        claim = {"source_quote": "H20 revenue was $100 million."}
        self.assertFalse(claim_period_verified(source, claim["source_quote"], claim))
        self.assertTrue(claim_period_verified(source, "There were no H20 sales to China in the second quarter. " + claim["source_quote"], claim))
        self.assertFalse(claim_period_verified(source, "second quarter", {"source_quote": "H20 revenue was $100 million last year."}))

    def test_xbrl_replays_scale_context_and_issuer(self):
        row = replay_xbrl_fact(fact("unused"), BeautifulSoup(filing(), "html.parser"))
        self.assertIn("250", row["source_quote"])
        self.assertIn("2025-12-31", row["source_period_evidence"])

    def test_xbrl_rejects_wrong_amount_issuer_dimension_and_unit(self):
        soup = BeautifulSoup(filing(), "html.parser")
        for field, value in [("revenue_amount", "250"), ("sec_cik", "2"), ("member_name", "test:OtherMember"),
                             ("period_end", "2024-12-31"), ("company_total_revenue", "100")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                replay_xbrl_fact({**fact("unused"), field: value}, soup)
        with self.assertRaises(ValueError):
            replay_xbrl_fact(fact("unused"), BeautifulSoup(filing().replace("iso4217:USD", "iso4217:EUR"), "html.parser"))

    def test_comparative_years_keep_actual_context_dates(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "filing.htm"
            path.write_text(filing())
            rows, _ = expand_comparative_facts([fact(path)], {("AMD", "mi308"): scope()})
        self.assertEqual({r["period_end"] for r in rows}, {"2024-12-31", "2025-12-31"})
        self.assertEqual(len(rows), 2)

    def test_quarter_comparatives_are_opt_in_and_exclude_ytd(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "quarter.htm"
            path.write_text(filing().replace("-12-31", "-03-31"))
            row = {**fact(path), "period_end": "2025-03-31", "period_type": "Q"}
            rows, _ = expand_comparative_facts([row], {("AMD", "mi308"): scope()}, include_quarters=True)
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(r["period_type"] == "Q" for r in rows))
            rows, _ = expand_comparative_facts([row], {("AMD", "mi308"): scope()})
            self.assertEqual(len(rows), 1)
            path.write_text(filing().replace("-12-31", "-06-30"))
            rows, _ = expand_comparative_facts([row], {("AMD", "mi308"): scope()}, include_quarters=True)
            self.assertEqual(len(rows), 1)

    def test_explicit_results_section_does_not_capture_outlook(self):
        soup = BeautifulSoup('<p><b>Second Quarter 2026 Financial Highlights:</b></p><ul><li>MI308 revenue was $100 million.</li></ul><p>Outlook</p><ul><li>MI308 revenue will reach $500 million.</li></ul>', "html.parser")
        rows = official_results_section(soup, "Second Quarter 2026 Financial Highlights")
        self.assertEqual(len(rows), 1)
        self.assertNotIn("500", rows[0]["text"])

    def test_typed_dimensions_cannot_be_ignored(self):
        extra = '<xbrldi:typedMember dimension="test:CustomerAxis"><test:Customer>one</test:Customer></xbrldi:typedMember>'
        html = filing().replace('</xbrli:segment>', extra + '</xbrli:segment>')
        with self.assertRaises(ValueError):
            replay_xbrl_fact(fact("unused"), BeautifulSoup(html, "html.parser"))

    def test_conflicting_official_values_are_quarantined(self):
        row = {"scope_id": "AMD:mi308", "ticker": "AMD", "source_url": "https://example.org", "revenue_amount": 100}
        rows, issues = consolidate([row, {**row, "revenue_amount": 200}])
        self.assertFalse(rows)
        self.assertEqual(len(issues), 1)

    def test_corroborating_copy_is_not_double_counted(self):
        row = {"scope_id": "AMD:mi308", "ticker": "AMD", "source_url": "https://example.org/a", "revenue_amount": 100}
        rows, issues = consolidate([row, {**row, "source_url": "https://example.org/b"}])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["corroborating_source_count"], 2)
        self.assertFalse(issues)

    def test_parent_total_uses_reported_end_date_not_filings_focus_year(self):
        source = {"ticker": "NVDA", "period_end": "2025-01-26", "period_type": "Q"}
        row = {"ticker": "NVDA", "period_end": "2025-01-26", "fiscal_year": "2026", "revenue_total_unit": "USD",
               "strict_source_rank": "A_sec_reported_quarter", "continuous_slot_status": "source_backed",
               "source_url": "https://www.sec.gov/Archives/report.htm", "revenue_total": "100"}
        self.assertEqual(historical_total(source, [row, row])["total_revenue"], "100")
        self.assertEqual(historical_total(source, [{**row, "strict_source_rank": "D_third_party_fallback"}]), {})

    def test_unit_asp_requires_exact_product_period_and_realized_measurements(self):
        common = {"scope_id": "A:x", "period_start": "2025-01-01", "period_end": "2025-03-31", "geography": "global", "source_validated": True}
        units = {**common, "metric": "units_sold", "measurement_basis": "realized_units_sold", "value": 100}
        asp = {**common, "metric": "realized_net_asp", "measurement_basis": "realized_net_selling_price", "currency": "USD", "value": 20}
        row = validate_unit_asp_pair(units, asp)
        self.assertEqual(row["estimated_revenue_mid"], 2000)
        self.assertEqual(row["safe_for_core_numeric_display"], "no")
        for changes in [{"period_end": "2025-06-30"}, {"measurement_basis": "list_price"}, {"source_validated": False}, {"value": "NaN"}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_unit_asp_pair(units, {**asp, **changes})
        interval = validate_unit_asp_pair({**units, "value_low": 90, "value_high": 110}, {**asp, "value_low": 18, "value_high": 22})
        self.assertEqual(interval["estimated_revenue_low"], 1620)
        self.assertEqual(interval["estimated_revenue_high"], 2420)

    def test_cached_end_to_end_is_repeatable_and_never_inherits_to_child(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = root / "filing.htm"
            raw.write_text(filing())
            row = fact(raw)
            write_csv(root / "official_dimensional_revenue_facts.csv", [row], list(row))
            write_csv(root / "canonical_company_universe.csv", [{"ticker": "AMD", "company_name": "AMD"}], ["ticker", "company_name"])
            products = [{"ticker": "AMD", "verified_product_id": "parent", "product_name": "MI308"},
                        {"ticker": "AMD", "verified_product_id": "child", "product_name": "MI308 Variant"}]
            strict = root / "strict.csv"
            write_csv(strict, products, list(products[0]))
            write_json(root / "scopes.json", {"scopes": [scope()]})
            write_json(root / "sources.json", {"sources": []})
            kwargs = dict(revenue_dir=root, strict_path=strict, scope_config=root / "scopes.json", source_config=root / "sources.json", quarter_panel=None)
            before = digest(strict)
            summary = build_specific_revenue_evidence(**kwargs)
            output = root / "specific_product_revenue_evidence"
            hashes = {p.name: digest(p) for p in output.glob("*.csv")}
            second = build_specific_revenue_evidence(**kwargs)
            self.assertEqual(hashes, {p.name: digest(p) for p in output.glob("*.csv")})
            self.assertEqual(summary["observation_count"], 2)
            self.assertEqual(second["required_failures"], 0)
            self.assertEqual(summary["distinct_existing_product_ids_linked"], 1)
            self.assertEqual(digest(strict), before)
            self.assertEqual(summary["paid_llm_calls"], 0)


if __name__ == "__main__":
    unittest.main()
