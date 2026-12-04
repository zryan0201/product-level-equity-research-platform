from copy import deepcopy
import hashlib
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import company_information_store as store
from app.revenue_store import snapshot as revenue_snapshot
from app.offering_store import snapshot as offering_snapshot

client=TestClient(app)


def test_whole_universe_information_endpoints_and_cross_references():
    body,_=store.snapshot()
    base,_=revenue_snapshot()
    assert len(body["companies"]) == 768
    assert set(body["companies"]) == set(base["companies"])
    for ticker,p in body["companies"].items():
        response=client.get(f"/companies/{ticker}/information")
        assert response.status_code == 200,ticker
        public=response.json()
        assert public["ticker"] == ticker and not public["full_chain_reviewed"]
        assert "/Users/" not in json.dumps(public)
        ids={o["id"] for o in p["offerings"]}
        assert all(not o["numeric_inheritance"] for o in p["offerings"])
        for c in p["comparable_candidates"]:
            assert c["anchor_offering_id"] in ids
            assert c["peer_offering_id"] in {o["id"] for o in body["companies"][c["peer_ticker"]]["offerings"]}
    assert client.get("/companies/not-real/information").status_code == 404


def test_missing_and_corrupt_information_is_optional(monkeypatch,tmp_path):
    monkeypatch.setenv("COMPANY_INFORMATION_DIR",str(tmp_path))
    assert client.get("/companies/AAPL/information").json()["status"] == "unavailable"
    assert client.get("/companies/AAPL").status_code == 200
    (tmp_path/"current.json").write_text(json.dumps({"schema_version":1,"file":"../product_intel.db"}))
    assert client.get("/company-information/coverage").json()["status"] == "unavailable"
    assert client.get("/companies/AAPL/product-revenue").status_code == 200


def test_hash_and_allocation_claim_rejected(tmp_path):
    body,_=store.snapshot()
    p=deepcopy(body["companies"]["ADBE"])
    p["offerings"][0]["numeric_inheritance"]=True
    sample={"schema_version":1,"companies":{"ADBE":p},"coverage":[{"ticker":"ADBE"}]}
    raw=json.dumps(sample).encode();path=tmp_path/"bad.json";path.write_bytes(raw)
    with pytest.raises(ValueError,match="checksum"):
        store._load(str(path),"a"*64,0,len(raw))
    with pytest.raises(ValueError,match="offering evidence"):
        store._load(str(path),hashlib.sha256(raw).hexdigest(),0,len(raw))


def test_curated_profiles_and_original_revenue_are_unchanged():
    curated,_=offering_snapshot()
    assert set(curated) == {"PLTR","NVDA","MSFT","ACN"}
    for ticker in curated:
        assert client.get(f"/companies/{ticker}/offerings").json()["status"] == "available"
    body,_=store.snapshot()
    backend_root = Path(__file__).resolve().parents[1]
    for path,digest in body["summary"]["protected_input_sha256"].items():
        resolved = store.protected_input_path(backend_root, path)
        assert hashlib.sha256(resolved.read_bytes()).hexdigest() == digest, resolved


def test_protected_inputs_resolve_within_any_checkout(tmp_path):
    expected = tmp_path / "data" / "product_revenue" / "current.json"
    assert store.protected_input_path(tmp_path, "data/product_revenue/current.json") == expected
    assert store.protected_input_path(
        tmp_path, "/previous/machine/app_backend/data/product_revenue/current.json",
    ) == expected
    with pytest.raises(ValueError, match="escapes"):
        store.protected_input_path(tmp_path, "../unrelated.json")


def test_coverage_and_reconciliation_contract():
    result=client.get("/company-information/coverage").json()
    assert result["status"] == "available" and len(result["companies"]) == 768
    assert result["summary"]["required_fail"] == 0
    assert "/Users/" not in json.dumps(result)
    body,_=store.snapshot()
    for p in body["companies"].values():
        for split in p["revenue_partitions"]:
            rows={r["scope_id"]:r for r in p["revenue_observations"] if r["period_start"] == split["period_start"] and r["period_end"] == split["period_end"] and r["source_id"] == split["source_id"]}
            total=rows[split["total_scope_id"]]
            children=[rows[x] for x in split["child_scope_ids"]]
            assert abs(sum(r["revenue_amount"] for r in children)-total["revenue_amount"]) <= max(1,split["rounding_tolerance"])
            assert len({r["xbrl_axis"] for r in children}) == 1
            assert len({r["table_index"] for r in children}) == 1


def test_exact_named_revenue_references_do_not_allocate_or_mutate():
    base,_=revenue_snapshot()
    original=json.dumps(base,sort_keys=True)
    result=client.get("/companies/AAPL/information").json()
    iphone=next(o for o in result["offerings"] if o["name"] == "iPhone")
    scopes=iphone["reported_revenue_references"]
    assert scopes and scopes[0]["name"] == "iPhone"
    assert scopes[0] in base["companies"]["AAPL"]["named_scopes"]
    assert not iphone["numeric_inheritance"] and "revenue_amount" not in iphone
    vision=next(o for o in result["offerings"] if o["name"] == "Apple Vision Pro")
    assert not vision["reported_revenue_references"]
    assert json.dumps(base,sort_keys=True) == original
