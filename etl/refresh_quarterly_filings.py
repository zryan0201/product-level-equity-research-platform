"""Build a company-level quarterly SEC overlay without changing historical snapshots."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import gzip
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from threading import Event, Lock
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
CONCEPTS = (
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    ("us-gaap", "Revenues"),
    ("us-gaap", "SalesRevenueNet"),
    ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
    ("ifrs-full", "Revenue"),
    ("ifrs-full", "RevenueFromContractsWithCustomers"),
)
PERIODIC_FORMS = {"10-Q", "10-K", "20-F", "40-F", "6-K"}


def dates_for_quarter(label):
    if not re.fullmatch(r"20\d\dQ[1-4]", label):
        raise ValueError("Quarter must look like 2026Q3")
    year, quarter = int(label[:4]), int(label[-1])
    return date(year, 3 * quarter - 2, 1), date(year, 3 * quarter, (31, 30, 30, 31)[quarter - 1])


def _facts(payload, as_of):
    facts = payload.get("facts", {})
    for rank, (taxonomy, concept) in enumerate(CONCEPTS):
        series = facts.get(taxonomy, {}).get(concept, {}).get("units", {})
        for currency, values in series.items():
            if not re.fullmatch(r"[A-Z]{3}", currency):
                continue
            for row in values:
                try:
                    start, end, filed = (date.fromisoformat(row[field]) for field in ("start", "end", "filed"))
                except (TypeError, ValueError, KeyError):
                    continue
                accession, form, value = row.get("accn"), row.get("form"), row.get("val")
                if (
                    not 75 <= (end - start).days + 1 <= 105 or not end <= filed <= as_of
                    or not isinstance(accession, str) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession)
                    or not isinstance(form, str) or form.removesuffix("/A") not in PERIODIC_FORMS
                    or type(value) not in {int, float} or not math.isfinite(value) or value < 0
                ):
                    continue
                yield {
                    "rank": rank, "concept": concept, "taxonomy": taxonomy, "currency": currency,
                    "start": start.isoformat(), "end": end.isoformat(), "filed": filed.isoformat(),
                    "form": form, "accession": accession, "value": value,
                }


def select_quarter(payload, cik, start, end, as_of):
    """Select the latest eligible quarter in the window, never an annual/YTD amount."""
    if int(payload.get("cik", 0)) != cik:
        return "issuer_mismatch", None
    current = [row for row in _facts(payload, as_of) if start.isoformat() <= row["end"] <= end.isoformat()]
    if not current:
        return "no_eligible_quarter", None
    latest_period = max(row["end"] for row in current)
    latest = [row for row in current if row["end"] == latest_period]
    regular = [row for row in latest if row["form"].removesuffix("/A") != "6-K"]
    if regular:
        latest = regular
    latest_filed = max(row["filed"] for row in latest)
    latest = [row for row in latest if row["filed"] == latest_filed]
    best_rank = min(row["rank"] for row in latest)
    latest = [row for row in latest if row["rank"] == best_rank]
    if len({(row["start"], row["currency"], row["value"]) for row in latest}) != 1:
        return "conflicting_facts", None
    picked = dict(min(latest, key=lambda row: row["accession"]))
    picked.pop("rank")
    accession = picked["accession"]
    picked["source_url"] = (
        f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.htm"
    )
    return "verified", picked


class EdgarClient:
    def __init__(self, user_agent, delay=0.26):
        self.user_agent = user_agent
        self.delay = delay
        self.gate = Lock()
        self.stopped = Event()
        self.next_request = 0

    def __call__(self, cik):
        request = Request(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
            headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip", "Accept": "application/json"},
        )
        for attempt in range(2):
            with self.gate:
                sleep(max(0, self.next_request - monotonic()))
                if self.stopped.is_set():
                    raise RuntimeError("SEC limited the request stream; stop rather than retry against a rate limit")
                self.next_request = monotonic() + self.delay
            try:
                with urlopen(request, timeout=18) as response:
                    stream = gzip.GzipFile(fileobj=response) if response.headers.get("Content-Encoding") == "gzip" else response
                    raw = stream.read(64 * 1024**2 + 1)
                    if len(raw) > 64 * 1024**2:
                        raise ValueError("Company Facts response exceeds size limit")
                    return json.loads(raw)
            except HTTPError as exc:
                if exc.code == 404:
                    return None
                if exc.code in {403, 429}:
                    self.stopped.set()
                    raise RuntimeError(f"SEC restricted access ({exc.code}); no snapshot published") from exc
                if attempt or exc.code < 500:
                    raise
            except (URLError, TimeoutError):
                if attempt:
                    raise
            sleep(0.6)


def build_snapshot(issuers, quarter, as_of, fetch):
    start, end = dates_for_quarter(quarter)
    if as_of < end:
        raise ValueError("As-of date must be on or after the calendar quarter end")

    def resolve(issuer):
        ticker, cik = issuer
        if not cik:
            return ticker, {"cik": None, "status": "no_cik"}
        try:
            payload = fetch(cik)
            status, fact = select_quarter(payload, cik, start, end, as_of) if payload else ("no_sec_facts", None)
        except (OSError, URLError, ValueError, TypeError):
            status, fact = "source_error", None
        return ticker, {"cik": cik, "status": status, **({"fact": fact} if fact else {})}

    with ThreadPoolExecutor(max_workers=6) as pool:
        records = {}
        for i, (ticker, row) in enumerate(pool.map(resolve, issuers), start=1):
            records[ticker] = row
            if i % 100 == 0:
                print(f"Checked {i} issuers", flush=True)
    failures = sum(row["status"] in {"source_error", "issuer_mismatch"} for row in records.values())
    if not records or not any(row["status"] == "verified" for row in records.values()) or failures > max(1, len(records) * 0.05):
        raise ValueError("SEC refresh incomplete; previous snapshot preserved")
    return {
        "schema_version": 1, "quarter": quarter, "as_of": as_of.isoformat(),
        "window_start": start.isoformat(), "window_end": end.isoformat(),
        "companies": records,
    }


def add_reviewed_exhibits(snapshot, exhibits):
    """Fill Company Facts gaps with separately reviewed SEC earnings exhibits."""
    for exhibit in exhibits:
        if exhibit["quarter"] != snapshot["quarter"] or exhibit["filed"] > snapshot["as_of"]:
            continue
        ticker = exhibit["ticker"]
        row = snapshot["companies"].get(ticker, {})
        if row.get("cik") != exhibit["cik"]:
            raise ValueError(f"{ticker}: reviewed exhibit does not match issuer identity")
        if row["status"] != "no_eligible_quarter":
            continue
        start, end, filed = (date.fromisoformat(exhibit[key]) for key in ("start", "end", "filed"))
        if (
            not snapshot["window_start"] <= end.isoformat() <= snapshot["window_end"]
            or not 75 <= (end - start).days + 1 <= 105 or filed < end
            or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", exhibit["accession"])
            or not re.fullmatch(r"[a-zA-Z0-9_.-]+\.htm", exhibit["document"])
            or not re.fullmatch(r"[A-Z]{3}", exhibit["currency"])
            or type(exhibit["value"]) is not int or exhibit["value"] < 0
        ):
            raise ValueError(f"{ticker}: invalid reviewed exhibit")
        accession = exhibit["accession"]
        fact = {key: exhibit[key] for key in ("start", "end", "filed", "accession", "currency", "value", "line_item")}
        fact.update(form="8-K EX-99.1", method="reviewed_sec_exhibit",
                    source_url=f"https://www.sec.gov/Archives/edgar/data/{row['cik']}/{accession.replace('-', '')}/{exhibit['document']}")
        row.update(status="verified", fact=fact)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quarter", required=True)
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--db", type=Path, default=ROOT / "product_intel.db")
    parser.add_argument("--out", type=Path, default=ROOT / "data/quarterly_filings.json")
    parser.add_argument("--reviewed-exhibits", type=Path, default=ROOT / "data/quarterly_filing_exhibits.json")
    parser.add_argument("--base-snapshot", type=Path, help="Reuse the exact same release when applying reviewed exhibits")
    args = parser.parse_args()
    user_agent = os.environ.get("SEC_USER_AGENT", "")
    if not args.base_snapshot and "@" not in user_agent:
        parser.error("Set SEC_USER_AGENT to your organization and contact email (SEC fair access)")
    with sqlite3.connect(f"{args.db.resolve().as_uri()}?mode=ro", uri=True) as db:
        issuers = db.execute("SELECT ticker, sec_cik FROM companies ORDER BY ticker").fetchall()
    if args.base_snapshot:
        result = json.loads(args.base_snapshot.read_text(encoding="utf-8"))
        if (result["quarter"] != args.quarter or result["as_of"] != args.as_of.isoformat()
                or {ticker: row["cik"] for ticker, row in result["companies"].items()} != dict(issuers)):
            parser.error("Base snapshot quarter, cutoff and issuer registry must match")
    else:
        result = build_snapshot(issuers, args.quarter, args.as_of, EdgarClient(user_agent))
    if args.reviewed_exhibits.exists():
        add_reviewed_exhibits(result, json.loads(args.reviewed_exhibits.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out.parent, delete=False) as file:
        output = Path(file.name)
        json.dump(result, file, sort_keys=True, separators=(",", ":"), allow_nan=False)
        file.write("\n")
    output.replace(args.out)
    print(f"Published {sum(row['status'] == 'verified' for row in result['companies'].values())}/{len(issuers)} issuer quarters")


if __name__ == "__main__":
    main()
