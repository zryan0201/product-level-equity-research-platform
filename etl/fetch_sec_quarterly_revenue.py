"""Deterministic SEC XBRL quarterly-revenue fetcher (run on your own machine).

Covers every ticker in data/sec_ext/targets.csv using the free SEC
companyconcept API (no key). Respects SEC fair-access guidance
(<=8 req/s; declares a User-Agent). Output rows are written to
data/sec_ext/extracted_local.csv and picked up by etl.build_growth on the
next DB rebuild — they override agent-extracted rows for the same ticker
(deterministic source wins).

Usage:
    pip install requests
    python3 -m etl.fetch_sec_quarterly_revenue [--limit N] [--tickers AAA,BBB]
"""

import argparse
import csv
import json
import re
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TARGETS = BASE / "data" / "sec_ext" / "targets.csv"
OUT = BASE / "data" / "sec_ext" / "extracted_local.csv"

TAGS = [
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    ("us-gaap", "Revenues"),
    ("us-gaap", "SalesRevenueNet"),
    ("ifrs-full", "Revenue"),
]
FRAME_Q = re.compile(r"^CY\d{4}Q[1-4]$")
FRAME_Y = re.compile(r"^CY\d{4}$")
HEADERS = {"User-Agent": "ADS Capstone research z.ryan0201@gmail.com"}
MIN_END = "2019-01-01"


def extract(units: dict) -> list[tuple]:
    """(end, frame, val, unit) for framed quarterly + annual entries."""
    rows = []
    for unit, entries in units.items():
        if unit not in ("USD", "EUR", "JPY", "TWD", "KRW", "CAD", "GBP", "ILS"):
            continue
        for e in entries:
            frame = e.get("frame", "")
            if not frame or e.get("end", "") < MIN_END:
                continue
            if FRAME_Q.match(frame) or FRAME_Y.match(frame):
                rows.append((e["end"], frame, e["val"], unit))
    return rows


def fetch_ticker(session, ticker: str, cik: int) -> list[tuple]:
    for taxonomy, tag in TAGS:
        url = (f"https://data.sec.gov/api/xbrl/companyconcept/"
               f"CIK{cik:010d}/{taxonomy}/{tag}.json")
        resp = session.get(url, headers=HEADERS, timeout=30)
        time.sleep(0.15)
        if resp.status_code != 200:
            continue
        rows = extract(json.loads(resp.text).get("units", {}))
        quarterly = [r for r in rows if FRAME_Q.match(r[1])]
        if len(quarterly) >= 4:
            return [(ticker, *r, f"{taxonomy}:{tag}") for r in rows]
    return []


def main(limit: int | None, tickers: list[str] | None):
    import requests

    targets = list(csv.DictReader(open(TARGETS)))
    if tickers:
        wanted = {t.upper() for t in tickers}
        targets = [t for t in targets if t["ticker"] in wanted]
    if limit:
        targets = targets[:limit]

    session = requests.Session()
    done, empty = 0, []
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker", "period_end", "frame", "value", "unit", "tag"])
        for t in targets:
            rows = fetch_ticker(session, t["ticker"], int(t["cik"]))
            if rows:
                w.writerows(rows)
                done += 1
            else:
                empty.append(t["ticker"])
            if (done + len(empty)) % 25 == 0:
                print(f"  {done + len(empty)}/{len(targets)} done")
    print(f"covered {done}/{len(targets)}; no data for: {empty}")
    print(f"-> {OUT}\nNow rebuild: python3 -m etl.build_database")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--tickers", type=str, default=None)
    a = ap.parse_args()
    main(a.limit, a.tickers.split(",") if a.tickers else None)
