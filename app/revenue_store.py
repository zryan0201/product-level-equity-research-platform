"""Versioned, hash-checked revenue supplement; no writes to the serving database."""

from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re


def bundle_root():
    return Path(os.environ.get("PRODUCT_REVENUE_DIR", Path(__file__).resolve().parents[1] / "data/product_revenue"))


@lru_cache(maxsize=2)
def _load(path, expected_sha, modified_ns, size):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError("Revenue snapshot checksum failed")
    def invalid_constant(value):
        raise ValueError("Non-finite value in revenue snapshot")
    body = json.loads(raw, parse_constant=invalid_constant)
    if body.get("schema_version") != 1 or not isinstance(body.get("companies"), dict) or not isinstance(body.get("coverage"), list):
        raise ValueError("Unsupported revenue snapshot schema")
    if len(body["coverage"]) != len(body["companies"]) or {r["ticker"] for r in body["coverage"]} != set(body["companies"]):
        raise ValueError("Revenue company coverage mismatch")
    return body


def snapshot():
    root = bundle_root().resolve()
    pointer = json.loads((root / "current.json").read_text())
    filename = pointer.get("file", "")
    if not re.fullmatch(r"revenue-[a-f0-9]{20}\.json", filename):
        raise ValueError("Invalid revenue snapshot filename")
    path = (root / filename).resolve()
    if path.parent != root or pointer.get("schema_version") != 1:
        raise ValueError("Invalid revenue snapshot pointer")
    stat = path.stat()
    body = _load(str(path), pointer["sha256"], stat.st_mtime_ns, stat.st_size)
    metadata = {"release_id": pointer["release_id"], "built_at": pointer["built_at"], "schema_version": 1}
    return body, metadata
