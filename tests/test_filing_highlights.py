from copy import deepcopy
from datetime import date
import json
from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.filing_highlights import build, rejection, prior_year
from app.revenue_store import snapshot
from app.offering_store import snapshot as offerings

client = TestClient(app)
AS_OF = date(2026, 9, 28)


def fixture():
    body, _ = snapshot()
    return deepcopy(body["companies"]["NVDA"])


def test_all_companies_have_a_valid_explicit_highlight_state():
    body, _ = snapshot(); profiles, _ = offerings()
    original = json.dumps(body, sort_keys=True)
    for ticker, company in body["companies"].items():
        result = build(company, profiles.get(ticker), as_of=AS_OF)
        assert result["status"] in {"available", "needs_source_backfill"}
        assert bool(result["highlights"]) == (result["status"] == "available")
        assert bool(result["selected_offering_chain_reviewed"]) == (ticker in profiles)
        assert not result["full_offering_chain_reviewed"]
        assert len({h["id"] for h in result["highlights"]}) == len(result["highlights"])
        assert all(h["period_key"] in {p["key"] for p in result["periods"]} for h in result["highlights"])
        json.dumps(result, allow_nan=False)
    assert json.dumps(body, sort_keys=True) == original


def test_all_universe_company_highlight_endpoints_respond():
    body, _ = snapshot()
    for ticker in body["companies"]:
        response = client.get(f"/companies/{ticker}/filing-highlights")
        assert response.status_code == 200, ticker
        assert response.json()["ticker"] == ticker


def test_palantir_total_and_calculated_international_are_distinct():
    result = client.get("/companies/PLTR/filing-highlights").json()
    current = [h for h in result["highlights"] if h["period_key"] == result["periods"][0]["key"]]
    total = next(h for h in current if h["scope_kind"] == "company")
    international = next(h for h in current if h["scope_kind"] == "geography_rollup")
    assert total["amount"] == 1632583000
    assert total["yoy_percent"] == pytest.approx((1632583000/883855000-1)*100)
    assert international["amount"] == 350517000 and international["basis"] == "calculated_subtotal"
    assert not any(h["label"] in {"AIP", "Gotham", "Apollo", "Foundry"} for h in current)


def test_partial_product_scope_cannot_become_global():
    result = build(fixture(), as_of=AS_OF)
    h20 = next(h for h in result["highlights"] if h["label"] == "NVIDIA H20")
    assert not h20["is_global_product_total"]
    assert h20["geography"] == "outside_China" and h20["customer_scope"] == "one_customer_only"
    assert not result["full_offering_chain_reviewed"]


@pytest.mark.parametrize("mutation,reason", [
    ({"revenue_amount": float("nan")}, "invalid_amount"),
    ({"revenue_amount": -1}, "invalid_amount"),
    ({"value_qualifier": "strict_lower_bound"}, "non_point_value_or_unknown_precision"),
    ({"source_url": "javascript:alert(1)"}, "invalid_source_url"),
    ({"source_sha256": ""}, "missing_source_trace"),
    ({"source_filed_date": "2030-01-01"}, "invalid_period_or_future_source"),
    ({"period_type": "Q", "period_start": "2024-01-01"}, "invalid_period_or_future_source"),
    ({"method": "segment_allocated"}, "unsupported_method"),
])
def test_unsafe_fact_not_promoted(mutation, reason):
    row = fixture()["named_scopes"][0]["observations"][0]
    assert rejection(dict(row, **mutation), AS_OF) == reason


def test_comparison_does_not_mix_currency_scope_vintage_or_ytd():
    row = fixture()["named_scopes"][0]["observations"][0]
    row.update(scope_id="fixture", period_start="2025-01-01", period_end="2025-03-31", revenue_amount=110)
    previous = dict(row, period_start="2024-01-01", period_end="2024-03-31", revenue_amount=100)
    assert prior_year(row, [previous]) == previous
    for change in [{"currency": "EUR"}, {"source_sha256": "b"*64}, {"scope_id": "other"}, {"sales_scope": "subset"}, {"period_type": "FY"}]:
        assert prior_year(row, [dict(previous, **change)]) is None


def test_conflicting_and_future_facts_are_withheld():
    company = fixture(); scope = company["named_scopes"][0]
    scope["observations"].append(dict(scope["observations"][0], revenue_amount=123))
    result = build(company, as_of=AS_OF)
    assert result["rejected_observations"]["conflicting_same_scope_period"] == 2
    assert not any(h["scope_id"] == scope["scope_id"] for h in result["highlights"])


def test_unreconciled_calculation_is_withheld():
    body, _ = snapshot(); profiles, _ = offerings()
    profile = deepcopy(profiles["PLTR"])
    next(r for r in profile["revenue_observations"] if r["dimension"] == "geography_rollup")["revenue_amount"] += 100
    result = build(body["companies"]["PLTR"], profile, as_of=AS_OF)
    assert result["rejected_observations"]["unreconciled_derived_subtotal"] == 1


def test_unknown_company_missing_data_and_corrupt_bundle(monkeypatch, tmp_path):
    assert client.get("/companies/NOTREAL/filing-highlights").status_code == 404
    body, _ = snapshot()
    ticker = next(t for t,c in body["companies"].items() if not c["named_scopes"] and not c["reported_context"] and t != "PLTR")
    r = client.get(f"/companies/{ticker}/filing-highlights")
    assert r.status_code == 200 and r.json()["status"] == "needs_source_backfill"
    monkeypatch.setenv("PRODUCT_REVENUE_DIR", str(tmp_path))
    assert client.get("/companies/NVDA/filing-highlights").status_code == 503
    assert client.get("/companies/NVDA").status_code == 200


def test_response_excludes_local_paths_and_preserves_source_dates():
    result = client.get("/companies/NVDA/filing-highlights").json()
    assert "/Users/" not in json.dumps(result)
    assert result["latest_filed_date"] <= result["evaluated_as_of"]
    assert all(h["evidence"][0]["source_sha256"] and h["evidence"][0]["source_filed_date"] for h in result["highlights"])


def test_supplement_retains_named_and_legacy_highlights_without_duplicate_xbrl_facts():
    body,_=snapshot(); profiles,_=offerings()
    for t in ["NVDA","MSFT","ACN"]:
        before=build(body["companies"][t],as_of=AS_OF)
        after=build(body["companies"][t],profiles[t],as_of=AS_OF)
        signature=lambda h:(h["evidence"][0]["source_sha256"],h["evidence"][0]["xbrl_context"],h["period_key"],h["amount"])
        assert {signature(h) for h in before["highlights"]}<={signature(h) for h in after["highlights"]}
        xbrl=[signature(h) for h in after["highlights"] if h["evidence"][0]["xbrl_context"]]
        assert len(set(xbrl))==len(xbrl)
        assert any(h["scope_kind"]=="company" for h in after["highlights"])
        assert not any(h["value_qualifier"]=="strict_lower_bound" for h in after["highlights"])
