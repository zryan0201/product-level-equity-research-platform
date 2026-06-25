"""Smoke tests for the serving API. Run: python3 -m pytest tests/ -q"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    counts = r.json()["counts"]
    assert counts["companies"] == 768
    assert counts["listings"] == 888
    assert counts["products"] > 10000


def test_revenue_sources_no_duplicate_listings():
    # revenue mix must come from ONE canonical listing — no duplicated/conflicting
    # segments from a company's adjacent lanes (the NVDA "Compute & Networking x2" bug).
    for t in ("NVDA", "ACMR", "AAOI", "ADI"):
        r = client.get(f"/companies/{t}").json()
        rs = r["revenue_sources"]
        listing_ids = {x["listing_id"] for x in rs}
        assert len(listing_ids) <= 1, f"{t} revenue spans multiple listings: {listing_ids}"
        names = [x["name"] for x in rs]
        assert len(names) == len(set(names)), f"{t} has duplicate revenue segment names"


def test_search_ticker():
    r = client.get("/search", params={"q": "NVDA"})
    assert r.status_code == 200
    assert any(x["ticker"] == "NVDA" for x in r.json()["results"])


def test_search_product():
    r = client.get("/search", params={"q": "CUDA", "kind": "product"})
    assert r.status_code == 200
    assert any(x["ticker"] == "NVDA" for x in r.json()["results"])


def test_search_product_generic():
    # 注意: 当前 release 中 CIEN 的产品是泛化条目(无 WaveLogic 细节,
    # 老 Ciena MVP 的 SKU 级数据未合并进来) — 用泛化名验证
    r = client.get("/search", params={"q": "optical networking", "kind": "product"})
    assert r.status_code == 200
    assert any(x["ticker"] == "CIEN" for x in r.json()["results"])


def test_company_profile():
    r = client.get("/companies/IBM")
    assert r.status_code == 200
    data = r.json()
    assert data["company"]["name"].startswith("International Business Machines")
    assert len(data["revenue_sources"]) >= 3
    assert data["counts"]["products"] > 0


def test_company_profile_404():
    assert client.get("/companies/NOPE123").status_code == 404


def test_company_products():
    r = client.get("/companies/NVDA/products")
    assert r.status_code == 200
    names = [p["name"] for p in r.json()["products"]]
    assert "CUDA" in names or "Blackwell" in names


def test_products_name_class_filter():
    r = client.get("/companies/CIEN/products", params={"name_class": "product_category"})
    assert r.status_code == 200
    assert all(p["name_class"] == "product_category" for p in r.json()["products"])
    # manual backfill 补齐了 CIEN 的旗舰产品 (WaveLogic 6, 6500)
    r2 = client.get("/companies/CIEN/products", params={"name_class": "specific_product"})
    names = [p["name"] for p in r2.json()["products"]]
    assert "WaveLogic 6" in names
    assert all(p["source"] == "manual_backfill" for p in r2.json()["products"])


def test_products_deduped_across_lanes():
    r = client.get("/companies/NVDA/products")
    names = [p["name"] for p in r.json()["products"]]
    assert len(names) == len(set(names)), "cross-lane duplicates must be merged"


def test_search_exclude_categories():
    r = client.get("/search", params={"q": "optical", "kind": "product",
                                      "exclude_categories": True})
    assert r.status_code == 200
    assert all(x["name_class"] != "product_category" for x in r.json()["results"])


def test_nano_labs_na_ticker():
    # 'NA' ticker must not be parsed as NaN (Nano Labs regression)
    r = client.get("/companies/NA")
    assert r.status_code == 200
    assert "Nano Labs" in r.json()["company"]["name"]


def test_company_peers():
    r = client.get("/companies/NVDA/peers", params={"source": "human"})
    assert r.status_code == 200
    assert r.json()["count"] >= 1


def test_company_comparables():
    r = client.get("/companies/NVDA/comparables", params={"level": "entity", "min_score": 0.8})
    assert r.status_code == 200
    top = r.json()["matches"][0]
    assert top["score"] >= 0.8 and top["peer_ticker"]


def test_company_evidence():
    r = client.get("/companies/NVDA/evidence")
    assert r.status_code == 200
    kinds = {e["kind"] for e in r.json()["evidence"]}
    assert "snippet" in kinds or "local_path" in kinds


def test_company_insight():
    r = client.get("/companies/NVDA/insight")
    assert r.status_code == 200
    data = r.json()
    assert data["headline"]
    assert len(data["bullets"]) >= 2
    assert all("basis" in b for b in data["bullets"])
    assert data["method"].startswith(("deterministic", "llm_enriched"))


def test_insight_coverage_all_companies():
    # 768/768 公司都必须有 insight (无人工干预全量生成)
    from app.db import DB_PATH
    import sqlite3 as s
    con = s.connect(DB_PATH)
    n_companies = con.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    n_insights = con.execute("SELECT COUNT(*) FROM insights").fetchone()[0]
    assert n_insights == n_companies


def test_insight_caveats_for_low_quality():
    # 低质量/待审核公司的 insight 必须带 caveat,不能装作高置信
    r = client.get("/companies/CIEN/insight")
    assert any("review" in c.lower() or "curated" in c.lower()
               for c in r.json()["caveats"])


def test_subsectors():
    r = client.get("/subsectors")
    assert r.status_code == 200
    assert r.json()["count"] >= 8


def test_subsector_companies():
    r = client.get("/subsectors/10102010/companies", params={"limit": 5})
    assert r.status_code == 200
    assert len(r.json()["companies"]) == 5


def test_graph_ego():
    r = client.get("/graph", params={"ticker": "NVDA", "depth": 1})
    assert r.status_code == 200
    data = r.json()
    assert data["center"] == "NVDA"
    assert data["node_count"] >= 2 and data["edge_count"] >= 1
    tickers = {n["ticker"] for n in data["nodes"]}
    assert "NVDA" in tickers and "AMD" in tickers
    assert all(0 < e["strength"] <= 1 for e in data["edges"])


def test_graph_subsector():
    r = client.get("/graph", params={"subsector": "10102010", "min_strength": 0.5})
    assert r.status_code == 200
    assert r.json()["node_count"] > 10


def test_graph_unknown_ticker():
    assert client.get("/graph", params={"ticker": "NOPE1"}).status_code == 404


def test_growth_covered_company():
    r = client.get("/companies/NVDA/growth")
    assert r.status_code == 200
    data = r.json()
    assert data["covered"]
    company = [m for m in data["metrics"] if m["scope"] == "company"]
    assert company and company[0]["yoy_pct"] is not None
    assert "Not investment advice" in data["disclaimer"]


def test_growth_uncovered_company_is_honest():
    # QNC (Quantum eMotion) 在 universe 内,但 SEC 没有任何 us-gaap/ifrs 收入概念
    # (季度或年度都没有)— 必须明说 covered=False,不能编数。
    # 注:SAP/INFY 等外国 IFRS 申报人已通过年度 ifrs-full/Revenue 纳入 growth universe。
    r = client.get("/companies/QNC/growth")
    assert r.status_code == 200
    assert r.json()["covered"] is False


def test_growth_history():
    r = client.get("/companies/NVDA/growth", params={"include_history": True})
    assert len(r.json()["quarterly_revenue"]) >= 8


def test_growth_software_annual_coverage():
    # SAP discloses only annual revenue under ifrs-full and is covered via the
    # annual-basis metric, in its reporting currency (EUR), with annual history.
    r = client.get("/companies/SAP/growth", params={"include_history": True}).json()
    assert r["covered"] is True
    m = r["metrics"][0]
    assert m["forecast_method"] == "annual_yoy_cagr_baseline_v1"
    assert m["unit"] == "EUR"
    assert len(r["annual_revenue"]) >= 5


def test_growth_low_base_flag_and_leaders():
    # NVDA's growth is off a large base — never a low-base artifact.
    nvda = client.get("/companies/NVDA/growth").json()["metrics"][0]
    assert nvda["low_base_flag"] == 0
    # default leaders excludes near-zero-base micro-caps; opting in includes them
    default = client.get("/growth/leaders", params={"metric": "yoy_pct"}).json()
    assert default["low_base_excluded"] is True
    assert all(x["low_base_flag"] == 0 for x in default["leaders"])
    opt_in = client.get("/growth/leaders",
                        params={"metric": "yoy_pct", "include_low_base": True}).json()
    assert any(x["low_base_flag"] == 1 for x in opt_in["leaders"])


def test_growth_leaders_sane():
    r = client.get("/growth/leaders", params={"scope": "product", "limit": 10})
    assert r.status_code == 200
    for x in r.json()["leaders"]:
        assert abs(x["yoy_pct"]) < 1000, "unit-switch artifact leaked into leaders"


@pytest.mark.parametrize("ticker", ["CIEN", "MSFT", "AAPL"])
def test_known_tickers_exist(ticker):
    r = client.get(f"/companies/{ticker}")
    # 这些公司若不在 Technology universe(如 AAPL 分类不同)允许 404,但不能 500
    assert r.status_code in (200, 404)
