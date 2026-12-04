from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Any


SEC_HEADERS = {
    "User-Agent": os.environ.get("SEC_USER_AGENT", "ciena-mvp-product-revenue-pipeline capstone@example.com"),
    "Accept-Encoding": "identity",
}


def get_companyfacts(cik: str, cache_dir: str | Path = "data/raw/sec_companyfacts") -> dict[str, Any]:
    cik_padded = cik.zfill(10)
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json"
    return fetch_json_with_cache(url, Path(cache_dir) / f"CIK{cik_padded}.json")


def get_submissions(cik: str, cache_dir: str | Path = "data/raw/sec_submissions") -> dict[str, Any]:
    cik_padded = cik.zfill(10)
    url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
    return fetch_json_with_cache(url, Path(cache_dir) / f"CIK{cik_padded}.json")


def download_recent_10k_10q(cik: str, ticker: str, cache_dir: str | Path = "data/raw/filings_text") -> list[Path]:
    """Placeholder for future filing text download.

    The MVP uses existing source-backed tables and does not require fresh filing
    text downloads. This function keeps the interface ready for expansion.
    """
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    return []


def fetch_json_with_cache(url: str, cache_path: Path) -> dict[str, Any]:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))
    request = urllib.request.Request(url, headers=SEC_HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = response.read().decode("utf-8")
    cache_path.write_text(payload, encoding="utf-8")
    time.sleep(0.12)
    return json.loads(payload)
