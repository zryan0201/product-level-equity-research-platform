import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

from etl.build_database import build


def write_snapshot(path: Path, label: str) -> None:
    with closing(sqlite3.connect(path)) as con:
        con.execute("CREATE TABLE snapshot (label TEXT)")
        con.execute("INSERT INTO snapshot VALUES (?)", (label,))
        con.commit()


def read_label(path: Path) -> str:
    with closing(sqlite3.connect(path)) as con:
        return con.execute("SELECT label FROM snapshot").fetchone()[0]


def test_build_does_not_replace_readable_snapshot_after_failure(tmp_path):
    published = tmp_path / "current.db"
    write_snapshot(published, "previous")

    def fail_after_writes(_release_dir, candidate):
        write_snapshot(candidate, "partial")
        raise RuntimeError("growth build failed")

    with (
        patch("etl.build_database.build_snapshot", side_effect=fail_after_writes),
        pytest.raises(RuntimeError, match="growth build failed"),
    ):
        build(tmp_path, published)
    assert read_label(published) == "previous"
    assert list(tmp_path.iterdir()) == [published]


def test_build_replaces_snapshot_only_on_success(tmp_path):
    published = tmp_path / "current.db"
    write_snapshot(published, "previous")

    def successful_build(_release_dir, candidate):
        assert read_label(published) == "previous"
        write_snapshot(candidate, "new")

    with patch("etl.build_database.build_snapshot", side_effect=successful_build):
        build(tmp_path, published)
    assert read_label(published) == "new"
