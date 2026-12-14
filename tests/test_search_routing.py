from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def search(q, **kwargs):
    response = client.get("/search", params={"q": q, **kwargs})
    assert response.status_code == 200
    return response.json()["results"]


def test_ticker_and_product_name_collision():
    hits = search("  aiP  ", limit=2)
    assert hits[0]["ticker"] == "AIP" and hits[0]["kind"] == "company"
    assert hits[1]["ticker"] == "PLTR" and hits[1]["offering_id"] == "PLTR:aip"
    assert search("Microsoft", limit=1)[0]["kind"] == "company"
    assert search("Azure", kind="product")[0]["offering_id"] == "MSFT:azure_platform"
    assert search("   ") == []


def test_product_targets_resolve_to_same_issuer():
    for query, ticker in [("Blue Planet", "CIEN"), ("iPhone", "AAPL")]:
        hit = search(query, kind="product")[0]
        assert hit["ticker"] == ticker
        offerings = client.get(f"/companies/{ticker}/information").json()["offerings"]
        assert any(o["id"] == hit["offering_id"] and o["name"] == query for o in offerings)
    assert "offering_id" not in search("WaveLogic")[0]


def test_no_cross_link_to_ambiguous_names(monkeypatch):
    from app.routers import search as router

    duplicate = {"company_name": "Ciena", "offerings": [
        {"name": "Blue Planet", "id": "one"}, {"name": "Blue Planet", "id": "two"},
    ]}
    monkeypatch.setattr(router, "optional_snapshot", lambda: ({"companies": {"CIEN": duplicate}}, {}))
    assert "offering_id" not in search("Blue Planet")[0]
    monkeypatch.setattr(router, "optional_snapshot", lambda: (None, None))
    assert search("Foundry")[0]["offering_id"] == "PLTR:foundry"
    assert "offering_id" not in search("WaveLogic")[0]
