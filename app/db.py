"""SQLite connection helper (read-only serving)."""

import os
import sqlite3
from pathlib import Path

# Default: the prebuilt DB baked next to the app (image ships with each release).
# Override with the DB_PATH env var to point at a mounted persistent disk
# (e.g. /data/product_intel.db on Render/Fly) without rebuilding the image.
DB_PATH = Path(os.environ.get(
    "DB_PATH", Path(__file__).resolve().parent.parent / "product_intel.db"))


def get_db():
    con = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        yield con
    finally:
        con.close()


def rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]
