import hashlib
import json
import sqlite3

from fastapi.testclient import TestClient
from app.main import app
from app.db import DB_PATH
from app.comparison_library import build_library

client = TestClient(app)


def library(ticker):
    response = client.get(f"/companies/{ticker}/comparison-library")
    assert response.status_code == 200, response.text
    return response.json()


def test_pltr_history_accessible_without_releasing_quarantine():
    data = library("pltr")
    assert data["summary"]["legacy_company_records"] == 8
    assert data["summary"]["legacy_product_records"] == 21
    records = [r for g in data["groups"] for r in g["records"]]
    legacy = [r for r in records if r["origin"] == "legacy"]
    assert len(legacy) == 29 and all(r["status"] == "quarantined" for r in legacy)
    assert sum(r["status"] == "editorial_inference" for r in records) == 3
    assert client.get("/companies/PLTR/peers").json()["peers"] == []
    assert client.get("/companies/PLTR/comparables").json()["matches"] == []


def test_all_company_records_conserved_without_source_mutation():
    before = hashlib.sha256(DB_PATH.read_bytes()).hexdigest()
    totals = [0, 0]
    with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as db:
        for (ticker,) in db.execute("SELECT ticker FROM companies"):
            data = library(ticker)
            records = [r for g in data["groups"] for r in g["records"]]
            assert len(records) == data["summary"]["all_records"]
            assert len({r["id"] for r in records}) == len(records)
            for idx, table in enumerate(["peers", "product_matches"]):
                expected = {f"{table}:{r[0]}" for r in db.execute(f"SELECT id FROM {table} WHERE ticker=?", (ticker,))}
                actual = {r["id"] for r in records if r["id"].startswith(table + ":")}
                assert actual == expected, ticker
                totals[idx] += len(actual)
    assert totals == [4481, 14235]
    assert hashlib.sha256(DB_PATH.read_bytes()).hexdigest() == before


def test_company_review_not_inherited_and_scores_not_probabilities():
    data = library("NVDA")
    assert not data["policy"]["company_review_inherited_by_products"]
    assert not data["policy"]["scores_are_probabilities"]
    assert not data["policy"]["revenue_allocation"]
    for g in data["groups"]:
        for r in g["records"]:
            if r["level"] == "company":
                assert r["offering_ids"] == [] and r["peer_product"] is None
            if r["id"].startswith("product_matches:") and r["recorded_review"] == "legacy_human_review":
                assert r["tier"] == "human_validated_product_peer"
            if r["origin"] == "legacy":
                assert not r["sources"]


def test_modern_sources_and_ecosystem_preserved():
    acn = library("ACN")
    partner = next(r for g in acn["groups"] for r in g["records"] if r["status"] == "ecosystem")
    assert partner["peer_ticker"] == "NVDA" and partner["sources"]
    assert "not a competitor" in partner["restriction"]
    private = next(g for g in library("PLTR")["groups"] if g["peer_company"] == "Databricks")
    assert private["peer_ticker"] is None and not private["peer_in_universe"]
    assert private["records"][0]["score"] is None


def test_exact_duplicates_keep_conflicting_judgments():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""CREATE TABLE companies(ticker TEXT, name TEXT);
        CREATE TABLE listings(id INTEGER, product_lane_label TEXT, subsector_code TEXT);
        CREATE TABLE peers(id INTEGER,ticker TEXT,peer_ticker TEXT,tier TEXT,score REAL,source TEXT,note TEXT);
        CREATE TABLE product_matches(id INTEGER, listing_id INTEGER, ticker TEXT, level TEXT, anchor_product TEXT,
            peer_ticker TEXT, peer_product TEXT, tier TEXT, score REAL, description TEXT);
        INSERT INTO companies VALUES ('A','Alpha'),('B','Beta');
        INSERT INTO peers VALUES (1,'A','B','core_peer',0.9,'nlp','candidate'),(2,'A','B','reject',0.1,'human','wrong scope');
        INSERT INTO product_matches VALUES (1,1,'A','entity','Alpha','B','Beta','core_entity_peer',0.9,'test'),
            (2,2,'A','entity','Alpha','B','Beta','partial_entity_peer',0.7,'test');""")
    data = build_library(db, "A", None, None, {}, [])
    assert data["summary"]["all_records"] == 4 and len(data["groups"]) == 2
    company = next(g for g in data["groups"] if g["level"] == "company")
    assert company["audit_only"] and company["mixed_judgments"]
    assert {r["score"] for r in company["records"]} == {0.9, 0.1}
    product = next(g for g in data["groups"] if g["level"] == "entity")
    assert product["mixed_judgments"] and len(product["records"]) == 2
    db.close()


def test_missing_policy_fails_closed_and_missing_evidence_is_explicit(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPANY_INFORMATION_DIR", str(tmp_path))
    data = library("PLTR")
    assert data["status"] == "partial" and data["unavailable"] == ["machine_identity_evidence"]
    assert data["policy"]["legacy_quarantined"]
    monkeypatch.setenv("OFFERING_PROFILE_DIR", str(tmp_path))
    assert client.get("/companies/PLTR/comparison-library").status_code == 503
    (tmp_path / "current.json").write_text(json.dumps({"schema_version": 1, "file": "../nope"}))
    assert client.get("/companies/PLTR/comparison-library").status_code == 503


def test_unknown_company_returns_404():
    assert client.get("/companies/NOTREAL/comparison-library").status_code == 404
