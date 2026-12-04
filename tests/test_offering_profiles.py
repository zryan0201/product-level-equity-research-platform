import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.revenue_store import snapshot as revenue_snapshot

client=TestClient(app)


def test_profile_and_original_company_remain_available():
    profile=client.get("/companies/PLTR/offerings").json()
    assert profile["status"]=="available" and len(profile["offerings"])==4
    assert len(profile["revenue_observations"])==39
    assert client.get("/companies/PLTR").json()["counts"]["products"]==4
    assert client.get("/companies/AMD/offerings").json()["status"]=="not_curated"
    assert client.get("/companies/NOTREAL/offerings").status_code==404


def test_products_and_search_use_official_canonical_names():
    p=client.get("/companies/PLTR/products").json()
    assert {r["name"] for r in p["products"]}=={"AIP","Foundry","Apollo","Gotham"}
    assert all(r["name_class"]=="named_product_line" for r in p["products"])
    assert client.get("/companies/PLTR/products?name_class=product_category").json()["count"]==0
    results=client.get("/search?q=AIP&kind=product&exclude_categories=true").json()["results"]
    assert any(r["ticker"]=="PLTR" and r["name"]=="AIP" for r in results)
    assert not any(r["ticker"]=="PLTR" and r["name"]=="foundry services" for r in client.get("/search?q=foundry").json()["results"])
    assert all(r["kind"]=="product" for r in client.get("/search?q=PLTR&kind=product").json()["results"])


def test_legacy_candidates_not_promoted_and_insight_consistent():
    assert client.get("/companies/PLTR/comparables").json()["matches"]==[]
    assert client.get("/companies/PLTR/peers").json()["peers"]==[]
    result=client.get("/companies/PLTR/insight").json()
    assert "does not disclose a numeric split" not in result["summary"]
    assert "standalone platform revenue" in result["summary"]


def test_graph_does_not_reintroduce_quarantined_legacy_edges():
    graph=client.get("/graph?ticker=PLTR").json()
    assert graph["node_count"]==1 and graph["edge_count"]==0
    assert graph["nodes"][0]["ticker"]=="PLTR"


def test_revenue_overlay_does_not_mutate_any_other_company():
    original,_=revenue_snapshot()
    from app.offering_store import enrich_revenue
    baseline=json.dumps(original,sort_keys=True)
    updated,_=enrich_revenue(original,{})
    for ticker,row in original["companies"].items():
        if ticker not in {"PLTR","NVDA","MSFT","ACN"}:assert row==updated["companies"][ticker],ticker
    assert json.dumps(original,sort_keys=True)==baseline
    p=client.get("/companies/PLTR/product-revenue").json()
    assert p["verified_product_count"]==4 and p["reported_context_count"]==25
    assert p["named_scope_count"]==0 and p["named_observation_count"]==0
    assert p["status"]=="broader_revenue_only"
    assert not p["policies"]["product_forecasts_available"]
    assert all(not v["same_scope_ids"] for v in p["products"])
    coverage=client.get("/product-revenue/coverage").json()
    c=next(r for r in coverage["companies"] if r["ticker"]=="PLTR")
    assert c["verified_product_count"]==4 and c["reported_context_count"]==25


def test_incremental_profiles_retain_existing_product_revenue_and_candidates():
    original,_=revenue_snapshot()
    from app.offering_store import enrich_revenue
    updated,_=enrich_revenue(original,{})
    for ticker in ["NVDA","MSFT","ACN"]:
        before=original["companies"][ticker];after=updated["companies"][ticker]
        assert all(p in after["products"] for p in before["products"])
        for field in ["named_scopes","derived_scopes","reported_context"]:
            assert before.get(field)==after.get(field)
        assert client.get(f"/companies/{ticker}/offerings").json()["status"]=="available"
        assert client.get(f"/companies/{ticker}/insight").status_code==200
        assert "quarantined" not in client.get(f"/companies/{ticker}/peers").json().get("status","")
    assert client.get("/graph?ticker=NVDA").json()["edge_count"]>0
    assert any(r["ticker"]=="NVDA" and r["name"]=="CUDA" for r in client.get("/search?q=CUDA&kind=product&limit=50").json()["results"])


def test_selected_offering_references_preserve_bounds_and_partner_relation():
    microsoft=client.get("/companies/MSFT/offerings").json()
    azure=next(o for o in microsoft["offerings"] if o["id"]=="MSFT:azure_platform")
    fact=azure["revenue"]["reference_scopes"][0]["observations"][0]
    assert fact["value_qualifier"]=="strict_lower_bound" and fact["revenue_amount"] is None
    assert fact["lower_bound"]==75e9
    acn=client.get("/companies/ACN/offerings").json()
    assert acn["ecosystem_relationships"][0]["peer_ticker"]=="NVDA"
    assert not any(c["peer_ticker"]=="NVDA" for c in acn["comparables"])


def test_missing_or_corrupt_optional_profile_keeps_base_endpoints(monkeypatch,tmp_path):
    monkeypatch.setenv("OFFERING_PROFILE_DIR",str(tmp_path))
    assert client.get("/companies/PLTR/offerings").json()["status"]=="not_curated"
    assert client.get("/companies/PLTR").status_code==200
    (tmp_path/"current.json").write_text(json.dumps({"schema_version":1,"file":"../product_intel.db"}))
    assert client.get("/companies/PLTR/offerings").status_code==503
    assert client.get("/companies/PLTR").status_code==200
    assert client.get("/companies/PLTR/product-revenue").status_code==200


@pytest.mark.parametrize("manifest", [None, "[]", '{"schema_version":1,"file":"../incorrect.json"}'])
def test_unavailable_comparison_policy_fails_closed_on_all_peer_routes(monkeypatch, tmp_path, manifest):
    monkeypatch.setenv("OFFERING_PROFILE_DIR", str(tmp_path))
    if manifest is not None:
        (tmp_path / "current.json").write_text(manifest)
    for route in (
        "/companies/PLTR/peers", "/companies/PLTR/comparables",
        "/companies/PLTR/comparison-library", "/graph?ticker=PLTR",
    ):
        response = client.get(route)
        assert response.status_code == 503, (route, response.text)
        assert "Comparison policy unavailable" in response.json()["detail"]
    assert client.get("/companies/PLTR").status_code == 200


def test_profile_public_payload_has_no_private_paths_or_numeric_product_claims():
    profile=client.get("/companies/PLTR/offerings").json()
    assert "/Users/" not in json.dumps(profile,allow_nan=False)
    assert all(len(s["sha256"])==64 and s["url"].startswith("https://") for s in profile["sources"])
    assert all(c["similarity_score"] is None and c["substitutability"]=="Not validated" for c in profile["comparables"])
    assert all(all(o["revenue"][k] is None for k in ["amount","estimate","forecast"]) for o in profile["offerings"])
