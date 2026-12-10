"""Read the versioned, offline SEC quarterly update alongside the historical database."""

from collections import Counter
from datetime import date
from functools import lru_cache
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data/quarterly_filings.json"
SCOPE = "consolidated_company_revenue"
STATUSES = {"verified", "no_cik", "no_sec_facts", "no_eligible_quarter", "conflicting_facts",
            "source_error", "issuer_mismatch"}


@lru_cache(maxsize=2)
def _load(path, version):
    with path.open(encoding="utf-8") as file:
        snapshot = json.load(file)
    if snapshot["schema_version"] != 1 or not snapshot["companies"]:
        raise ValueError("Invalid quarterly update")
    header = {key: snapshot[key] for key in ("quarter", "as_of", "window_start", "window_end")}
    companies = snapshot["companies"]
    start, end, cutoff = (date.fromisoformat(header[key]) for key in ("window_start", "window_end", "as_of"))
    if not start <= end <= cutoff:
        raise ValueError("Invalid quarterly period")
    for row in companies.values():
        status, cik = row["status"], row["cik"]
        if status not in STATUSES or (cik is None and status != "no_cik"):
            raise ValueError("Invalid quarterly issuer record")
        if status == "verified":
            fact = row["fact"]
            fiscal_start, fiscal_end, filed = (date.fromisoformat(fact[key]) for key in ("start", "end", "filed"))
            source = urlsplit(fact["source_url"])
            if (
                not start <= fiscal_end <= end or not fiscal_end <= filed <= cutoff
                or not 75 <= (fiscal_end - fiscal_start).days + 1 <= 105
                or type(fact["value"]) not in {int, float} or not math.isfinite(fact["value"]) or fact["value"] < 0
                or source.scheme != "https" or source.netloc != "www.sec.gov"
                or not source.path.startswith(f"/Archives/edgar/data/{cik}/{fact['accession'].replace('-', '')}/")
            ):
                raise ValueError("Invalid quarterly revenue fact")
        elif "fact" in row:
            raise ValueError("Unverified issuer has a quarterly fact")
    return header, companies, dict(Counter(row["status"] for row in companies.values()))


def require_snapshot():
    path = Path(os.environ.get("QUARTERLY_FILINGS_PATH", DEFAULT_PATH))
    try:
        stat = path.stat()
        return _load(path.resolve(), (stat.st_mtime_ns, stat.st_size))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(503, "Quarterly filing snapshot unavailable") from exc
