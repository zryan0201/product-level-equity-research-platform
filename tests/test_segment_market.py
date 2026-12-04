import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.segment_market import market_breakdown, market_periods
from etl.build_segment_market import SCHEMA


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        conn.execute(
            "CREATE TABLE revenue_quarterly (ticker, period_end, revenue, source_status)",
        )
        yield conn


def fill_period(
    db, end, *, second="Services", amounts=(60, 40), currency="USD", total=100,
):
    db.executemany(
        """INSERT INTO segment_market_revenue (
               ticker, segment_name, period_end, revenue_usd_m, method, source_accession, currency
           ) VALUES ('EX', ?, ?, ?, 'disclosed', '0000001234-26-000001', ?)""",
        [(name, end, amount, currency) for name, amount in zip(("Products", second), amounts)],
    )
    if total is not None:
        db.execute(
            "INSERT INTO revenue_quarterly VALUES ('EX', ?, ?, 'reported_quarter')",
            (end, total * 1e6),
        )


def test_reconciled_four_quarters_use_company_denominator(db):
    for end in ("2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"):
        fill_period(db, end)
    periods, held = market_periods(db, "EX")
    rows, details = market_breakdown(periods)
    assert not held
    assert details["basis"] == "ttm"
    assert details["share_basis"] == "company_total"
    assert [row["percent"] for row in rows] == [60, 40]
    assert [row["revenue_usd_millions"] for row in rows] == [240, 160]


@pytest.mark.parametrize("gap,change_segment", [(True, False), (False, True)])
def test_ttm_requires_consecutive_quarters_with_comparable_segments(db, gap, change_segment):
    oldest = "2025-06-30" if gap else "2025-09-30"
    fill_period(db, oldest, second="Legacy Services" if change_segment else "Services")
    for end in ("2025-12-31", "2026-03-31", "2026-06-30"):
        fill_period(db, end)
    rows, details = market_breakdown(market_periods(db, "EX")[0])
    assert details["basis"] == "latest_quarter"
    assert details["period_end"] == "2026-06-30"
    assert rows[0]["revenue_usd_millions"] == 60


@pytest.mark.parametrize("currency,total", [("USD", None), ("EUR", 100)])
def test_unverified_company_denominator_does_not_become_total_share(db, currency, total):
    fill_period(db, "2026-06-30", currency=currency, total=total)
    rows, details = market_breakdown(market_periods(db, "EX")[0])
    assert details["share_basis"] == "listed_segments_only"
    assert rows[0]["percent"] is None
    assert rows[0]["share_of_disclosed_pct"] == 60


def test_conflict_holds_the_whole_period_not_just_largest_segment(db):
    fill_period(db, "2026-03-31")
    fill_period(db, "2026-06-30", amounts=(60, 55))
    periods, held = market_periods(db, "EX")
    assert held == [{"period_end": "2026-06-30", "reason": "does_not_reconcile_to_company_total"}]
    assert market_breakdown(periods)[1]["period_end"] == "2026-03-31"
    assert db.execute("SELECT count(*) FROM segment_market_revenue").fetchone()[0] == 4


def test_published_conflicts_are_not_used_in_profile_or_chart():
    client = TestClient(app)
    profile = client.get("/companies/RPAY").json()
    series = client.get("/companies/RPAY/segments").json()
    held = {
        row["period_end"] for row in profile["market_revenue_quality"]["excluded_periods"]
        if row["reason"] == "does_not_reconcile_to_company_total"
    }
    observed_periods = {
        row["period_end"] for segment in series["segments"] if segment["breakdown_type"] == "market_platform"
        for row in segment["quarterly"]
    }
    assert "2026-03-31" in held
    assert not (held & observed_periods)
    assert profile["market_revenue_quality"].get("period_end") not in held
