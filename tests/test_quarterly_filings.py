import json
from datetime import date
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app
from etl.refresh_quarterly_filings import ROOT, add_reviewed_exhibits, build_snapshot, dates_for_quarter, select_quarter


START, END = dates_for_quarter("2026Q3")
AS_OF = date(2026, 12, 10)
ACCESSION = "0000000001-26-000001"


def fact(**overrides):
    return {**dict(start="2026-07-01", end="2026-09-30", filed="2026-11-04",
                   form="10-Q", val=500, accn=ACCESSION), **overrides}


def payload(*rows, cik=1):
    return {"cik": cik, "facts": {"us-gaap": {"Revenues": {"units": {"USD": rows}}}}}


def test_q3_selects_standalone_fiscal_quarter_and_cutoff():
    data = payload(
        fact(start="2026-01-01", val=1300),  # year-to-date
        fact(start="2026-07-27", end="2026-10-25", filed="2026-11-05", val=700),
        fact(start="2026-04-27", end="2026-07-26", val=415),
        fact(start="2026-04-27", end="2026-07-26", filed="2026-12-11", val=400),
    )
    status, row = select_quarter(data, 1, START, END, AS_OF)
    assert status == "verified"
    assert (row["value"], row["end"]) == (415, "2026-07-26")
    assert row["source_url"].endswith(f"/{ACCESSION}-index.htm")


def test_quarter_rejects_ambiguity_and_wrong_issuer():
    assert select_quarter(payload(fact(), fact(val=501)), 1, START, END, AS_OF) == ("conflicting_facts", None)
    assert select_quarter(payload(fact(), cik=2), 1, START, END, AS_OF) == ("issuer_mismatch", None)
    assert select_quarter(payload(fact(val=True), fact(accn="invalid")), 1, START, END, AS_OF) == ("no_eligible_quarter", None)
    assert select_quarter(payload(fact(), fact(form="6-K", val=222, filed="2026-11-06")), 1, START, END, AS_OF)[1]["value"] == 500


def test_refresh_requires_some_verified_facts_and_preserves_gaps():
    with pytest.raises(ValueError, match="previous snapshot preserved"):
        build_snapshot([("NOTAG", 1)], "2026Q3", AS_OF, lambda _: None)
    result = build_snapshot([("A", 1), ("B", 2), ("C", None)], "2026Q3", AS_OF,
                            lambda cik: payload(fact()) if cik == 1 else payload(cik=2))
    assert [r["status"] for r in result["companies"].values()] == ["verified", "no_eligible_quarter", "no_cik"]


def test_reviewed_source_only_fills_matching_quarter_gap():
    release = json.loads((ROOT / "data/quarterly_filings.json").read_text())
    exhibit, = json.loads((ROOT / "data/quarterly_filing_exhibits.json").read_text())
    apple = release["companies"]["AAPL"]
    already_verified = dict(apple)
    add_reviewed_exhibits(release, [{**exhibit, "value": 1}])
    assert apple == already_verified
    apple.pop("fact")
    apple["status"] = "no_eligible_quarter"
    add_reviewed_exhibits(release, [{**exhibit, "filed": "2026-12-11"}])
    assert apple["status"] == "no_eligible_quarter"
    with pytest.raises(ValueError, match="issuer identity"):
        add_reviewed_exhibits(release, [{**exhibit, "cik": 1}])
    add_reviewed_exhibits(release, [exhibit])
    assert apple == already_verified


def test_committed_q3_facts_and_real_api():
    client = TestClient(app)
    meta = client.get("/quarterly-updates").json()
    assert meta["quarter"] == "2026Q3"
    assert meta["as_of"] == "2026-12-10"
    assert meta["companies"] == sum(meta["counts"].values()) == 768
    assert meta["counts"]["verified"] >= 500
    assert meta["scope"] == "consolidated_company_revenue"
    snapshot = json.loads((ROOT / "data/quarterly_filings.json").read_text())
    db = get_db()
    connection = next(db)
    try:
        assert {ticker: r["cik"] for ticker, r in snapshot["companies"].items()} == {
            row["ticker"]: row["sec_cik"] for row in connection.execute("SELECT ticker, sec_cik FROM companies")
        }
    finally:
        db.close()
    for ticker, row in snapshot["companies"].items():
        if row["status"] != "verified":
            assert "fact" not in row, ticker
            continue
        value = row["fact"]
        assert snapshot["window_start"] <= value["end"] <= snapshot["window_end"]
        assert value["start"] < value["end"] <= value["filed"] <= snapshot["as_of"]
        location = urlsplit(value["source_url"])
        assert location.scheme == "https" and location.netloc == "www.sec.gov"
        assert location.path.startswith(f"/Archives/edgar/data/{row['cik']}/{value['accession'].replace('-', '')}/")
    for ticker, end, amount in [
        ("PLTR", "2026-09-30", 2313411000), ("MSFT", "2026-09-30", 92279000000),
        ("NVDA", "2026-07-26", 96221000000), ("AAPL", "2026-09-26", 114477000000),
    ]:
        row = client.get(f"/companies/{ticker.lower()}/quarterly-update").json()
        assert row["ticker"] == ticker
        assert row["status"] == "verified"
        assert (row["fact"]["end"], row["fact"]["value"]) == (end, amount)
    assert client.get("/companies/NOPE123/quarterly-update").status_code == 404


def test_quarterly_snapshot_failure_does_not_break_historical_api(monkeypatch, tmp_path):
    path = tmp_path / "quarterly.json"
    monkeypatch.setenv("QUARTERLY_FILINGS_PATH", str(path))
    client = TestClient(app)
    assert client.get("/companies/PLTR/quarterly-update").status_code == 503
    assert client.get("/quarterly-updates").status_code == 503
    assert client.get("/companies/PLTR").status_code == 200
    invalid = json.loads((ROOT / "data/quarterly_filings.json").read_text())
    invalid["companies"]["PLTR"]["fact"]["source_url"] = "https://example.com/fake-filing"
    path.write_text(json.dumps(invalid))
    assert client.get("/companies/PLTR/quarterly-update").status_code == 503
    assert client.get("/companies/PLTR").status_code == 200
