"""Daily SEC listings and filing overlay. Never write to the reviewed product dataset."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from etl.refresh_quarterly_filings import ROOT, EdgarClient, dates_for_quarter, select_quarter

EXCHANGES = {"Nasdaq", "NYSE", "NYSE American", "CBOE", "Cboe", "BATS"}
STATEMENTS = {"10-Q", "10-K", "20-F", "40-F", "6-K"}
FORMS = STATEMENTS | {"8-K", "S-1", "F-1", "8-A12B", "424B4"}
FILE = re.compile(r"edgar/data/(\d+)/(\d{10}-\d{2}-\d{6})\.txt")


def download(path, agent):
    sleep(0.35)
    request = Request("https://www.sec.gov/" + path, headers={"User-Agent": agent})
    print(f"Downloading SEC source: {request.full_url}", flush=True)
    try:
        with urlopen(request, timeout=60) as response:
            data = response.read(128 * 1024**2)
            if not data or len(data) == 128 * 1024**2:
                raise ValueError("Invalid SEC file size")
            return data
    except HTTPError as exc:
        # Log the public source, never the contact header. Access denials stay fatal.
        print(f"SEC source failed: HTTP {exc.code} for {request.full_url}", flush=True)
        raise


def registry(source, prior, today):
    existing = {(row["ticker"], row["cik"]): row for row in prior}
    listings = {}
    for record in source["data"]:
        row = dict(zip(source["fields"], record, strict=True))
        ticker, cik, name = row["ticker"], row["cik"], row["name"]
        if row["exchange"] not in EXCHANGES or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", ticker or ""):
            continue
        if type(cik) is not int or cik <= 0 or not name or not name.strip():
            raise ValueError("Invalid listing identity")
        if ticker in listings and listings[ticker]["cik"] != cik:
            raise ValueError("Ambiguous listing identity")
        item = {"ticker": ticker, "name": name.strip(), "cik": cik, "exchange": row["exchange"]}
        old = existing.get((ticker, cik))
        if old and old.get("firstSeen"):
            item["firstSeen"] = old["firstSeen"]
        elif prior and not old:
            item["firstSeen"] = today.isoformat()
        listings[ticker] = item
    return listings


def parse_index(raw, eligible, today):
    for line in raw.decode("latin-1").splitlines():
        parts = line.rsplit("|", 3)
        if len(parts) != 4:
            continue
        prefix, form, filed, path = parts
        issuer = prefix.partition("|")[0]
        if not issuer.isdigit() or int(issuer) not in eligible or form.removesuffix("/A") not in FORMS:
            continue
        match = FILE.fullmatch(path)
        if not match or int(match[1]) != int(issuer) or date.fromisoformat(filed) > today:
            continue
        yield int(issuer), {"form": form, "date": filed, "accession": match[2]}


def quarter(day):
    return f"{day.year}Q{(day.month - 1) // 3 + 1}"


def index_date(raw):
    """Reject error pages and obtain the index's actual publication coverage date."""
    header = raw[:8192].decode("latin-1")
    received = re.search(r"(?m)^Last Data Received:[ \t]+([^\r\n]+)", header)
    if (not re.search(r"(?m)^Description:[ \t]+Master Index of EDGAR Dissemination Feed[ \t]*\r?$", header)
            or "CIK|Company Name|Form Type|Date Filed|Filename" not in header.splitlines()
            or not received):
        raise ValueError("Invalid SEC master index header")
    try:
        return datetime.strptime(received[1].strip(), "%B %d, %Y").date()
    except ValueError as exc:
        raise ValueError("Invalid SEC master index coverage date") from exc


def recent_indexes(today, agent):
    current = quarter(today)
    start, _ = dates_for_quarter(current)
    previous = quarter(start - timedelta(days=1))
    # SEC's rolling index can still cover the previous quarter over a holiday.
    # Ask for the published aggregate instead of guessing a new-quarter URL.
    # https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
    paths = (
        f"Archives/edgar/full-index/{previous[:4]}/QTR{previous[-1]}/master.idx",
        "Archives/edgar/full-index/master.idx",
    )
    for path in paths:
        raw = download(path, agent)
        received = index_date(raw)
        if received > today:
            raise ValueError(f"SEC index coverage is in the future: {path}")
        if path == paths[0]:
            if quarter(received) != previous:
                raise ValueError(f"SEC historical index has the wrong quarter: {path}")
        elif ((today - received).days > 7 or
              (quarter(received) != current and
               not (quarter(received) == previous and (today - start).days <= 5))):
            raise ValueError(f"SEC rolling index stale: last data received {received}")
        print(f"SEC index checked: {path}; last data received {received}", flush=True)
        yield raw


def newer_fact(ticker, cik, source, baseline, old, today):
    start, _ = dates_for_quarter(baseline["quarter"])
    status, fact = select_quarter(source, cik, start, today, today)
    previous = (old or baseline["companies"][ticker]).get("fact")
    if status != "verified" or fact["filed"] <= baseline["as_of"]:
        return old
    if previous and (fact["end"], fact["filed"]) <= (previous["end"], previous["filed"]):
        return old
    label = quarter(date.fromisoformat(fact["end"]))
    start, end = dates_for_quarter(label)
    return {"ticker": ticker, "cik": cik, "quarter": label, "as_of": today.isoformat(),
            "window_start": start.isoformat(), "window_end": end.isoformat(),
            "scope": "consolidated_company_revenue", "status": status, "fact": fact}


def build_market(today, listings, indexes, baseline, prior, fetch):
    core = {t: row["cik"] for t, row in baseline["companies"].items()}
    eligible = {row["cik"] for row in listings.values()}
    rows = {}
    for raw in indexes:
        for cik, row in parse_index(raw, eligible, today):
            rows.setdefault(cik, {})[row["accession"]] = row
    filings = {str(cik): sorted(group.values(), key=lambda x: (x["date"], x["accession"]), reverse=True)
               for cik, group in rows.items()}
    through = max(group[0]["date"] for group in filings.values())
    if through < prior.get("through", "") or today.isoformat() < prior.get("asOf", ""):
        raise ValueError("SEC feed would regress")
    if (today - date.fromisoformat(through)).days > 7:
        raise ValueError(f"SEC index stale: latest filing {through}")

    updates = {}
    for ticker, cik in core.items():
        if not cik or listings.get(ticker, {}).get("cik") != cik:
            continue
        old = prior.get("updates", {}).get(ticker)
        if old and (old["cik"] != cik or old["fact"]["filed"] <= baseline["as_of"]):
            old = None
        cutoff = old["fact"]["filed"] if old else baseline["as_of"]
        if any(f["date"] > cutoff and f["form"].removesuffix("/A") in STATEMENTS
               for f in filings.get(str(cik), [])):
            try:
                source = fetch(cik)
                if source:
                    old = newer_fact(ticker, cik, source, baseline, old, today)
            except (URLError, TimeoutError, ValueError):
                # Index links are useful even when an individual Facts response is delayed.
                print(f"Keeping previous company amount for {ticker}")
        if old:
            updates[ticker] = old
    return {"version": 1, "asOf": today.isoformat(), "through": through, "core": core,
            "listings": sorted(listings.values(), key=lambda row: row["ticker"]),
            "filings": {cik: group[:8] for cik, group in filings.items()}, "updates": updates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    agent = os.environ.get("SEC_USER_AGENT", "")
    if not re.fullmatch(r"[^\r\n]+ [^@\s]+@[^@\s]+\.[^@\s]+", agent):
        raise SystemExit("Set SEC_USER_AGENT to a project name and monitored contact address")
    today = datetime.now(timezone.utc).date()
    prior = json.loads(output.read_bytes()) if output.exists() else {}
    baseline = json.loads((ROOT / "data/quarterly_filings.json").read_bytes())
    source = json.loads(download("files/company_tickers_exchange.json", agent))
    previous = prior.get("listings", [])
    listings = registry(source, previous, today)
    if len(listings) < max(4000, len(previous) * 0.90):
        raise ValueError("Unexpected loss of exchange listings")
    feed = build_market(today, listings, recent_indexes(today, agent), baseline, prior, EdgarClient(agent))
    if len(feed["filings"]) < 1500:
        raise ValueError("Incomplete SEC filing index")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=output.parent, delete=False, encoding="utf-8") as tmp:
        json.dump(feed, tmp, separators=(",", ":"), sort_keys=True, allow_nan=False)
        tmp.write("\n")
    Path(tmp.name).replace(output)
    print(f'{len(listings)} listings; {len(feed["filings"])} issuers with filings through {feed["through"]}; '
          f'{len(feed["updates"])} newer company revenue facts')


if __name__ == "__main__":
    main()
