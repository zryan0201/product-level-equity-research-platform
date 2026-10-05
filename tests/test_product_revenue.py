import hashlib
import json

from fastapi.testclient import TestClient

from app.main import app
from app.revenue_store import snapshot

client = TestClient(app)


def test_all_universe_companies_have_explicit_coverage_and_working_endpoint():
    response = client.get("/product-revenue/coverage")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 768
    assert sum(data["summary"].values()) == 768
    assert len({c["ticker"] for c in data["companies"]}) == 768
    for row in data["companies"]:
        result = client.get(f'/companies/{row["ticker"]}/product-revenue')
        assert result.status_code == 200, row["ticker"]
        body = result.json()
        assert body["ticker"] == row["ticker"]
        assert body["policies"]["numeric_inheritance"] == "forbidden"
        assert not body["policies"]["missing_revenue_is_zero"]


def test_nvidia_partial_model_revenue_keeps_scope():
    body = client.get("/companies/NVDA/product-revenue").json()
    h20 = next(s for s in body["named_scopes"] if s["scope_id"] == "NVDA:h20")
    row = h20["observations"][0]
    assert row["revenue_amount"] == 650e6
    assert row["customer_scope"] == "one_customer_only"
    assert not row["is_global_product_total"]
    assert not row["forecast_eligible"]


def test_lower_bound_is_not_a_point():
    body = client.get("/companies/MSFT/product-revenue").json()
    row = next(s for s in body["named_scopes"] if s["scope_id"] == "MSFT:azure")["observations"][0]
    assert row["revenue_amount"] is None and row["lower_bound"] == 75e9


def test_broader_context_never_claims_sku_revenue():
    body, _ = snapshot()
    for company in body["companies"].values():
        for scope in company["reported_context"]:
            assert scope["granularity"] in {"segment", "product_service_category", "customer", "geography", "end_market"}
            assert all(not r["is_global_product_total"] and not r["inherit_numeric_to_children"] for r in scope["observations"])


def test_reference_company_not_reclassified():
    body = client.get("/companies/VTIX/product-revenue").json()
    assert body["company_scope_status"] == "reclassify_out_of_current_subsector"


def test_public_payload_has_no_local_paths_or_nonfinite_numbers():
    body, _ = snapshot()
    text = json.dumps(body, allow_nan=False)
    assert "/Users/" not in text and "source_local_path" not in text
    for c in body["companies"].values():
        for scope in c["named_scopes"] + c["reported_context"] + c.get("derived_scopes", []):
            for row in scope["observations"]:
                assert row["source_url"].startswith("https://")
                assert row["source_quote"] and len(row["source_sha256"]) == 64


def test_official_share_derivations_are_not_reported_points():
    body = client.get("/companies/U/product-revenue").json()
    assert body["derived_observation_count"] == 3
    assert body["named_observation_count"] == sum(len(s["observations"]) for s in body["named_scopes"])
    assert not body["policies"]["derived_is_direct_reported"]
    row = next(s for s in body["derived_scopes"] if s["name"] == "Unity Vector")["observations"][0]
    assert row["revenue_amount"] is None and row["lower_bound"] is None
    assert row["estimated_revenue_mid"] == 189280000
    assert row["estimated_revenue_low"] == 187312500 and row["estimated_revenue_high"] == 191252500
    assert row["calculation"]["reported_share_percent"] == 56
    assert row["period_start"] == "2025-10-01" and row["period_end"] == "2025-12-31"
    assert row["source_filed_date"] == "2026-02-11"
    assert not row["forecast_eligible"] and not row["inherit_numeric_to_children"]
    network = next(s for s in body["derived_scopes"] if s["name"] == "Unity Ad Network")["observations"]
    assert len(network) == 1 and network[0]["calculation"]["reported_share_percent"] == 49
    assert network[0]["period_end"] == "2025-06-30"


def test_micron_hbm_family_remains_a_bound_not_model_revenue():
    body = client.get("/companies/MU/product-revenue").json()
    scope = next(s for s in body["named_scopes"] if s["scope_id"] == "MU:hbm_family")
    assert scope["granularity"] == "product_family"
    row = scope["observations"][0]
    assert row["lower_bound"] == 1e9 and row["revenue_amount"] is None
    assert row["period_end"] == "2025-02-27"


def test_unknown_ticker_is_404():
    assert client.get("/companies/NOTREAL123/product-revenue").status_code == 404


def test_missing_supplement_does_not_break_old_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("PRODUCT_REVENUE_DIR", str(tmp_path))
    assert client.get("/companies/NVDA/product-revenue").status_code == 503
    assert client.get("/companies/NVDA").status_code == 200


def test_corrupt_or_traversing_bundle_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("PRODUCT_REVENUE_DIR", str(tmp_path))
    pointer = {"schema_version":1, "file":"../product_intel.db", "sha256":"x", "release_id":"x", "built_at":"now"}
    (tmp_path / "current.json").write_text(json.dumps(pointer))
    assert client.get("/product-revenue/coverage").status_code == 503
    pointer["file"] = "revenue-" + "a" * 20 + ".json"
    (tmp_path / pointer["file"]).write_text('{}')
    (tmp_path / "current.json").write_text(json.dumps(pointer))
    assert client.get("/product-revenue/coverage").status_code == 503


def test_manifest_update_is_visible_without_restart(monkeypatch, tmp_path):
    monkeypatch.setenv("PRODUCT_REVENUE_DIR", str(tmp_path))
    for digit in ["a", "b"]:
        filename = "revenue-" + digit * 20 + ".json"
        data = json.dumps({"schema_version":1,"companies":{},"coverage":[]}).encode()
        (tmp_path / filename).write_bytes(data)
        (tmp_path / "current.json").write_text(json.dumps({"schema_version":1,"file":filename,
            "sha256":hashlib.sha256(data).hexdigest(),"release_id":digit,"built_at":"now"}))
        assert client.get("/product-revenue/coverage").json()["release"]["release_id"] == digit
