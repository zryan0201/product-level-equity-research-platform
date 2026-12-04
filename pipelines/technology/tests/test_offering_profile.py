"""Offline contract tests for the Palantir deep-profile pilot."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from build_offering_profile import build, encode, validate_profile, validate_revenue, publish, build_revenue_trees


@pytest.fixture(scope="module")
def profile():
    if not (ROOT / "data/raw").is_dir():
        pytest.skip("Original public-document cache is not shipped with the source bundle.")
    return build(json.loads((ROOT/"technology/inputs/offering_profiles/PLTR.json").read_text()))


def test_cached_replay_is_deterministic(profile):
    second=build(json.loads((ROOT/"technology/inputs/offering_profiles/PLTR.json").read_text()))
    assert encode(profile)==encode(second)


def test_platforms_are_not_categories_or_duplicates(profile):
    assert {o["name"] for o in profile["offerings"]}=={"AIP","Foundry","Apollo","Gotham"}
    assert sum(len(o["components"]) for o in profile["offerings"])==10
    assert all(o["offering_type"]=="software_platform" for o in profile["offerings"])


def test_customer_and_geography_reconcile_independently(profile):
    rows=[r for r in profile["revenue_observations"] if r["value_qualifier"]=="reported_exact"]
    validate_revenue(rows,{"Government","Commercial"},{"United States","United Kingdom","Rest of world"})
    assert len(rows)==30
    values={r["name"]:r["revenue_amount"] for r in rows if r["period_end"]=="2026-03-31"}
    assert values["Total revenue"]==1632583000
    assert values["United States"]==1282066000
    assert values["Government"]==858410000


def test_commercial_xbrl_tag_rename_is_explicitly_normalized(profile):
    rows=[r for r in profile["revenue_observations"] if r["name"]=="Commercial"]
    assert {r["xbrl_member"] for r in rows}=={"pltr:CommercialMember","pltr:CommercialOperatingSegmentMember"}
    assert len(rows)==5


def test_international_is_a_calculated_subtotal(profile):
    row=next(r for r in profile["revenue_observations"] if r["dimension"]=="geography_rollup" and r["period_end"]=="2026-03-31")
    assert row["revenue_amount"]==350517000
    assert row["method"]=="sum_disclosed_geographies" and row["xbrl_member"] is None
    assert len(row["input_scope_ids"])==2


def test_rounded_cross_scopes_are_not_exact_or_international_guesses(profile):
    rows=[r for r in profile["revenue_observations"] if r["dimension"]=="customer_geography"]
    assert len(rows)==4
    assert all(r["value_qualifier"]=="reported_rounded" and r["geography"]=="United States" for r in rows)


def test_growth_contributions_add_only_within_partition(profile):
    rows=[r for r in profile["revenue_observations"] if r["period_end"]=="2026-03-31"]
    total=next(r for r in rows if r["dimension"]=="company")
    for dimension in ["customer_segment","geography"]:
        assert sum(r["yoy_growth_contribution_pp"] for r in rows if r["dimension"]==dimension)==pytest.approx(total["yoy_percent"])
    assert all(r["qoq_percent"] is None for r in rows)


def test_no_text_or_customer_revenue_inherited_by_platform(profile):
    assert all(all(o["revenue"][k] is None for k in ["amount","estimate","forecast"]) for o in profile["offerings"])
    corrupt=deepcopy(profile);corrupt["offerings"][0]["revenue"]["amount"]=100
    with pytest.raises(ValueError,match="numeric revenue"):validate_profile(corrupt)


def test_orphans_and_single_sided_comparables_fail(profile):
    corrupt=deepcopy(profile);corrupt["relationships"][0]["to"]="unknown"
    with pytest.raises(ValueError,match="Orphan"):validate_profile(corrupt)
    corrupt=deepcopy(profile);corrupt["comparables"][0]["source_ids"]=["aip"]
    with pytest.raises(ValueError,match="both sides"):validate_profile(corrupt)


def test_reconciliation_failure_is_fatal(profile):
    rows=deepcopy([r for r in profile["revenue_observations"] if r["value_qualifier"]=="reported_exact"])
    next(r for r in rows if r["name"]=="Commercial")["revenue_amount"]+=10000
    with pytest.raises(ValueError,match="reconcile"):
        validate_revenue(rows,{"Government","Commercial"},{"United States","United Kingdom","Rest of world"})


def test_publishing_preserves_other_profiles_and_is_idempotent(profile,tmp_path):
    other=deepcopy(profile);other["ticker"]="FIXTURE"
    publish(other,tmp_path)
    first=publish(profile,tmp_path);second=publish(profile,tmp_path)
    assert first==second
    body=json.loads((tmp_path/second["file"]).read_text())
    assert body["companies"]["FIXTURE"]==other


def tree_spec():
    return json.loads((ROOT/"technology/inputs/offering_profiles/PLTR.json").read_text())["revenue_tree_config"]


def test_us_customer_children_use_parent_denominator_and_rounding(profile):
    tree=next(t for t in profile["revenue_trees"] if t["period_end"]=="2026-03-31")
    us, international=tree["root"]["children"]
    assert tree["root"]["reconciliation"]=="exact"
    assert us["reconciliation"]=="within_reported_rounding"
    assert us["child_sum_difference"]==-66000
    assert us["rounding_tolerance"]==1e6
    assert us["children"][0]["share_of_parent_percent"]==pytest.approx(687e6/1282066000*100)
    assert international["children"]==[] and international["unavailable_note"]


def test_no_quarter_children_reused_for_annual_period(profile):
    tree=next(t for t in profile["revenue_trees"] if t["period_end"]=="2025-12-31")
    us=tree["root"]["children"][0]
    assert us["children"]==[] and us["reconciliation"]=="not_disclosed"


def test_bad_cross_scope_sum_is_not_adjusted(profile):
    rows=deepcopy(profile["revenue_observations"])
    next(r for r in rows if r["name"]=="U.S. Government")["revenue_amount"]+=2e6
    with pytest.raises(ValueError,match="reconcile"):
        build_revenue_trees(rows,tree_spec())


def test_hierarchy_rejects_cycles_and_repeated_nodes(profile):
    spec=tree_spec(); spec["children"][spec["root"]].append(spec["root"])
    with pytest.raises(ValueError,match="cycle"):
        build_revenue_trees(profile["revenue_observations"],spec)
    spec=tree_spec(); spec["children"][spec["root"]].append(spec["children"][spec["root"]][0])
    with pytest.raises(ValueError,match="repeated"):
        build_revenue_trees(profile["revenue_observations"],spec)


def test_hierarchy_rejects_partial_child_disclosures(profile):
    rows=[r for r in profile["revenue_observations"] if not (r["name"]=="U.S. Commercial" and r["period_end"]=="2026-03-31")]
    with pytest.raises(ValueError,match="Partially"):
        build_revenue_trees(rows,tree_spec())
