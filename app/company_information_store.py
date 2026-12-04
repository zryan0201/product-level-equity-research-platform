"""Optional additive company evidence release. The legacy database is never modified."""
from functools import lru_cache
import hashlib
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re

LOG = logging.getLogger(__name__)


def protected_input_path(backend_root: Path, recorded_path: str) -> Path:
    """Map old publisher paths and current relative manifest keys into this checkout."""
    path = PurePosixPath(recorded_path)
    if path.is_absolute():
        _, marker, relative = recorded_path.rpartition("/app_backend/")
        if not marker:
            raise ValueError("Unrecognized absolute protected input path")
        path = PurePosixPath(relative)
    backend_root = backend_root.resolve()
    target = (backend_root / path).resolve()
    if not target.is_relative_to(backend_root) or target == backend_root:
        raise ValueError("Protected input escapes the backend checkout")
    return target


def root():
    return Path(os.environ.get("COMPANY_INFORMATION_DIR", Path(__file__).resolve().parents[1] / "data/company_information"))


@lru_cache(maxsize=2)
def _load(path, digest, modified_ns, size):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:raise ValueError("Company information checksum mismatch")
    def invalid(value):raise ValueError("Nonfinite company information")
    body = json.loads(raw, parse_constant=invalid)
    companies = body.get("companies")
    if body.get("schema_version") != 1 or not isinstance(companies, dict):raise ValueError("Invalid information schema")
    if {c["ticker"] for c in body["coverage"]} != set(companies) or len(body["coverage"]) != len(companies):
        raise ValueError("Incomplete information coverage")
    for ticker, p in companies.items():
        if p["ticker"] != ticker or p["full_chain_reviewed"] or p["review_status"] != "machine_evidence_checked":
            raise ValueError("Unsupported information identity/review state")
        sources = {s["id"] for s in p["sources"]}
        ids = {o["id"] for o in p["offerings"]}
        if len(ids) != len(p["offerings"]):raise ValueError("Duplicate offering identity")
        for o in p["offerings"]:
            if o["numeric_inheritance"] or o["source_id"] not in sources or not o["source_quote"]:
                raise ValueError("Unsupported offering evidence")
        for r in p["revenue_observations"] + p["financial_highlights"]:
            if r["source_id"] not in sources or r["inherit_numeric_to_children"] or r["forecast_eligible"]:
                raise ValueError("Unsupported financial claim")
    return body


def snapshot():
    directory = root().resolve()
    pointer = json.loads((directory / "current.json").read_text())
    filename = pointer.get("file", "")
    if pointer.get("schema_version") != 1 or not re.fullmatch(r"information-[a-f0-9]{20}\.json", filename):
        raise ValueError("Invalid information release pointer")
    path = (directory / filename).resolve()
    if path.parent != directory:raise ValueError("Information path escapes directory")
    stat = path.stat()
    return _load(str(path), pointer["sha256"], stat.st_mtime_ns, stat.st_size), {
        "release_id": pointer["release_id"], "as_of": pointer["as_of"], "schema_version": 1}


def optional_snapshot():
    try:return snapshot()
    except (OSError, ValueError, KeyError, TypeError):
        LOG.warning("Company information supplement unavailable; legacy data remains available")
        return None, None
