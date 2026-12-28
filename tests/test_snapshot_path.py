import sqlite3

import pytest

from app import db


def test_readonly_database_with_uri_characters(tmp_path, monkeypatch):
    path = tmp_path / "research #1 50%.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE demo(name TEXT)")
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    reader = db.get_db()
    try:
        con = next(reader)
        assert con.execute("SELECT count(*) FROM demo").fetchone()[0] == 0
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            con.execute("INSERT INTO demo VALUES ('change')")
    finally:
        reader.close()
