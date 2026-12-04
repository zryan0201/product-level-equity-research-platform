from copy import deepcopy
from pathlib import Path
import sys
import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import company_information_evidence as ev
from build_company_information_universe import add_metrics, validate

SOURCE = {"id":"s1", "url":"https://www.sec.gov/Archives/edgar/data/123/000000000000000001/",
          "sha256":"a"*64, "filed_at":"2026-02-01"}


def fact(value="100", concept=ev.TOTAL_CONCEPTS[0], dims="", start="2025-01-01", end="2025-12-31", issuer="123", unit="USD", attributes=""):
    return BeautifulSoup(f'''<html><body>
      <xbrli:context id="c"><xbrli:entity><xbrli:identifier>{issuer}</xbrli:identifier>
      <xbrli:segment>{dims}</xbrli:segment></xbrli:entity><xbrli:period>
      <xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate></xbrli:period></xbrli:context>
      <xbrli:unit id="usd"><xbrli:measure>iso4217:{unit}</xbrli:measure></xbrli:unit>
      <table><tr><td>Revenue</td><td><ix:nonFraction name="{concept}" contextRef="c" unitRef="usd" scale="6" decimals="-6" {attributes}>{value}</ix:nonFraction></td></tr></table>
      </body></html>''', "lxml")


def extract(**kwargs):return ev.filing_facts(fact(**kwargs),SOURCE,"123","XYZ","2026-09-28")


def test_revenue_scale_and_negative_profit():
    rows,issues=extract(value="1,250")
    assert rows[0]["revenue_amount"] == 1_250_000_000 and not issues
    assert rows[0]["rounding_unit"] == 1_000_000
    rows,_=extract(value="10",concept="us-gaap:OperatingIncomeLoss",attributes='sign="-"')
    assert rows[0]["revenue_amount"] == -10_000_000
    assert extract(value="-10")[0] == []


@pytest.mark.parametrize("kwargs",[
    {"issuer":"456"},{"unit":"EUR"},{"start":"2025-01-01","end":"2025-06-30"},
    {"end":"2026-12-31","start":"2026-01-01"},{"attributes":'format="ixt:numcommadecimal"'},
    {"attributes":'xsi:nil="true"'},{"value":"-"},{"value":"about 100"},
    {"dims":'<xbrldi:typedMember dimension="x:OtherAxis">a</xbrldi:typedMember>'},
    {"dims":'<xbrldi:explicitMember dimension="x:CountryAxis">x:USMember</xbrldi:explicitMember><xbrldi:explicitMember dimension="x:BusinessAxis">x:AMember</xbrldi:explicitMember>'},
    {"dims":'<xbrldi:explicitMember dimension="srt:ConsolidationItemsAxis">us-gaap:OperatingSegmentsMember</xbrldi:explicitMember>'}
])
def test_unsafe_facts_not_promoted(kwargs):
    assert extract(**kwargs)[0] == []


def test_wrong_identity_quarantines_whole_document():
    soup = fact()
    bad = fact(issuer="456")
    bad.find("xbrli:context")["id"]="wrong"
    bad.find("ix:nonfraction")["contextref"]="wrong"
    soup.body.append(bad.body)
    rows,issues=ev.filing_facts(soup,SOURCE,"123","XYZ","2026-09-28")
    assert rows == [] and "issuer_mismatch" in issues


def sample_partition():
    total=extract()[0][0]
    axis="us-gaap:StatementBusinessSegmentsAxis"
    children=[dict(total,scope_id="a",name="A",dimension="segment",xbrl_axis=axis,xbrl_member="x:AMember",revenue_amount=60e6),
              dict(total,scope_id="b",name="B",dimension="segment",xbrl_axis=axis,xbrl_member="x:BMember",revenue_amount=40e6)]
    return [total,*children]


def test_partitions_never_mix_periods_sources_axes_concepts_or_inherit():
    rows=sample_partition()
    assert len(ev.revenue_partitions(rows)[0]) == 1
    assert not ev.revenue_partitions(rows)[0][0]["inherit_numeric_to_offerings"]
    for field,value in [("source_sha256","b"*64),("period_end","2024-12-31"),("table_index",3),
                        ("xbrl_concept","us-gaap:SalesRevenueGoodsNet"),("xbrl_axis","srt:CountryAxis")]:
        changed=deepcopy(rows);changed[1][field]=value
        assert ev.revenue_partitions(changed)[0] == [], field
    rows[1]["revenue_amount"]=80e6
    assert ev.revenue_partitions(rows)[0] == []


def test_conflicting_historical_vintages_are_withheld():
    row=extract()[0][0]
    chosen,conflicts=ev.select_facts([row,dict(row,revenue_amount=101e6,source_id="s2")])
    assert not chosen and conflicts


def test_growth_requires_same_vintage_and_standalone_period():
    current=extract()[0][0]
    previous=dict(current,period_start="2024-01-01",period_end="2024-12-31",revenue_amount=80e6)
    add_metrics([current],[current,previous])
    assert current["yoy_percent"] == 25 and current["qoq_percent"] is None
    previous["source_sha256"]="b"*64
    add_metrics([current],[current,previous]);assert current["yoy_percent"] is None


@pytest.mark.parametrize("name",["Government","Subscription and support","Prioritized engineering services","The Company","Professional Services","Creative & Marketing Professionals Operating Systems"])
def test_generic_categories_are_not_products(name):
    assert not ev.product_name_eligible(name,"Test Inc.")


def test_first_party_product_definition_and_third_party_rejection():
    assert ev.product_name_eligible("iPhone","Apple Inc.")
    assert ev.owned_definition("AtlasX", "Our AtlasX platform provides data management tools for industrial customers.")
    assert not ev.owned_definition("AtlasX", "Our system is compatible with AtlasX and provides data management tools.")
    assert not ev.owned_definition("AtlasX", "Competitors provide AtlasX software and our tools offer similar capabilities.")
    rows=ev.filing_offerings([], ["iPhone is the Company's line of smartphones based on its iOS operating system."],SOURCE,{"ticker":"AAPL","company_name":"Apple Inc."})
    assert rows[0]["name"] == "iPhone" and rows[0]["numeric_inheritance"] is False


@pytest.mark.parametrize("name,sentence",[
    ("Intel", "Our ability to innovate beyond the x86 instruction set controlled by Intel depends partially on Microsoft designing operating systems to support our products."),
    ("Bin Tan", "Bin Tan is our Chief Operating Officer, responsible for the overall operation of our Internet platform."),
    ("David Gee", "David Gee is our Chief Marketing Officer and brings more than 25 years of technology sales experience."),
    ("Liquidity", "Liquidity is our ability to generate funds to support our current and future operations."),
    ("Employer Services", "Based on our retention levels, our client retention is estimated at 13 years in Employer Services."),
    ("ACM Shanghai", "ACM Shanghai is our subsidiary which provides software and semiconductor equipment.")])
def test_real_false_positive_definitions_are_rejected(name,sentence):
    assert not ev.owned_definition(name,sentence)


def test_empty_company_is_accounted_for_without_fabrication():
    profile={"sources":[],"offerings":[],"revenue_observations":[],"financial_highlights":[],"comparable_candidates":[]}
    assert validate({"XYZ":profile},{"XYZ":{}}) == []
    assert validate({"XYZ":profile},{"XYZ":{},"ABC":{}}) == ["universe_mismatch"]


def test_inline_brand_spans_do_not_invent_product_name_spaces():
    soup=BeautifulSoup("<p><span>MongoD</span><span>B Atlas</span> is our cloud platform for managing application data.</p>","lxml")
    sentences=ev.evidence_sentences(soup)
    assert sentences == ["MongoDB Atlas is our cloud platform for managing application data."]
    for name in ["Spares","Public Cloud","Chemical Metrology","Banking","Corporate Payments","Pay-in"]:
        assert not ev.product_name_eligible(name,"Test Company")
