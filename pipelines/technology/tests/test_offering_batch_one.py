"""Offline replay and non-allocation gates for hardware, software and services."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from build_offering_profile import build, encode, validate_profile, publish_batch
from offering_filing_facts import select_consistent


@pytest.fixture(scope="module")
def batch():
    if not (ROOT / "data/raw").is_dir():
        pytest.skip("Original public-document cache is not shipped with the source bundle.")
    return {t:build(json.loads((ROOT/f"technology/inputs/offering_profiles/{t}.json").read_text())) for t in ["NVDA","MSFT","ACN"]}


def test_offline_replay_and_source_integrity(batch):
    for t,p in batch.items():
        assert encode(p)==encode(build(json.loads((ROOT/f"technology/inputs/offering_profiles/{t}.json").read_text())))
        assert all(len(s["sha256"])==64 for s in p["sources"])
        assert p["serving_policy"]["catalog_mode"]=="augment"


def test_period_unit_and_numeric_noninheritance(batch):
    for p in batch.values():
        for r in p["revenue_observations"]:
            days=(date.fromisoformat(r["period_end"])-date.fromisoformat(r["period_start"])).days+1
            assert (75<=days<=106) if r["period_type"]=="Q" else (350<=days<=381)
            assert r["currency"]=="USD" and not r["inherit_numeric_to_children"]
        assert all(o["revenue"]["amount"] is None and o["revenue"]["estimate"] is None for o in p["offerings"])
        assert all(not c["independent_revenue_verified"] for o in p["offerings"] for c in o["components"])


def test_reference_bounds_and_scope_are_not_reallocated(batch):
    azure=next(o for o in batch["MSFT"]["offerings"] if o["id"]=="MSFT:azure_platform")
    row=azure["revenue"]["reference_scopes"][0]["observations"][0]
    assert row["lower_bound"]==75e9 and row["revenue_amount"] is None
    assert row["value_qualifier"]=="strict_lower_bound"
    assert not next(o for o in batch["MSFT"]["offerings"] if o["id"]=="MSFT:m365_copilot")["revenue"].get("reference_scopes")
    blackwell=batch["NVDA"]["offerings"][0]["revenue"]["reference_scopes"][0]
    assert blackwell["scope_id"]=="NVDA:blackwell" and blackwell["observations"][0]["revenue_amount"]==11e9


def test_acn_service_hierarchy_and_partnership(batch):
    p=batch["ACN"]
    annual=next(t for t in p["revenue_trees"] if t["period_type"]=="FY" and t["period_end"]=="2025-08-31")
    assert {c["scope_id"] for c in annual["root"]["children"]}=={"ACN:consulting","ACN:managed"}
    quarter=next(t for t in p["revenue_trees"] if t["period_type"]=="Q")
    assert not quarter["root"]["children"] and quarter["root"]["unavailable_note"]
    assert p["ecosystem_relationships"][0]["peer_ticker"]=="NVDA"
    assert all(c["peer_ticker"]!="NVDA" for c in p["comparables"])
    assert p["offerings"][2]["offering_type"]=="professional_service"


def test_company_metrics_are_not_product_revenue(batch):
    for p in batch.values():
        assert p["financial_highlights"]
        for r in p["financial_highlights"]:
            assert "revenue_amount" not in r and not r["dimensions"]
            assert r["method"]=="direct_reported_company_metric"


def test_bad_references_and_conflicting_vintages_fail(batch):
    p=deepcopy(batch["ACN"]);p["offerings"][0]["revenue_context_scope_ids"]=["unknown"]
    with pytest.raises(ValueError,match="context"):validate_profile(p)
    r=batch["ACN"]["revenue_observations"][0]
    with pytest.raises(ValueError,match="Conflicting"):
        select_consistent([r,dict(r,revenue_amount=r["revenue_amount"]+1)],["scope_id","period_end"])


def test_batch_publication_is_atomic_and_idempotent(batch,tmp_path):
    first=publish_batch(list(batch.values()),tmp_path)
    assert first==publish_batch(list(batch.values()),tmp_path)
    assert set(json.loads((tmp_path/first["file"]).read_text())["companies"])==set(batch)
    invalid=deepcopy(batch["ACN"]);invalid["offerings"][0]["revenue"]["amount"]=1
    with pytest.raises(ValueError):publish_batch([invalid],tmp_path)
    assert json.loads((tmp_path/"current.json").read_text())==first
