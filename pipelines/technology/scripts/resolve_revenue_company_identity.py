"""Fill missing CIKs only when two cached official SEC identity records agree."""

from pathlib import Path
import json
import re


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def resolve_identities(companies, sec_root):
    from product_revenue.specific_product_revenue_evidence import digest
    ticker_path = Path(sec_root) / "company_tickers.json"
    index = json.loads(ticker_path.read_text()) if ticker_path.exists() else {}
    official = {r["ticker"]: r for r in index.values() if isinstance(r, dict) and "ticker" in r}
    resolved, evidence = [], []
    for original in companies:
        company = dict(original)
        if not company.get("sec_cik"):
            record = official.get(company["ticker"], {})
            cik = str(record.get("cik_str", "")).zfill(10)
            path = Path(sec_root) / "submissions" / f"CIK{cik}.json"
            if record and path.exists():
                submission = json.loads(path.read_text())
                names = {normalized(company["company_name"]), normalized(record.get("title", "")), normalized(submission.get("name", ""))}
                if (len(names) == 1 and "" not in names and company["ticker"] in submission.get("tickers", [])
                        and str(submission.get("cik", "")).zfill(10) == cik):
                    company["sec_cik"] = cik
                    evidence.append({"ticker": company["ticker"], "sec_cik": cik,
                        "method": "exact_name_and_ticker_in_two_official_sec_identity_records",
                        "ticker_source_path": str(ticker_path), "ticker_source_sha256": digest(ticker_path),
                        "submissions_path": str(path), "submissions_sha256": digest(path),
                        "source_url": f"https://data.sec.gov/submissions/CIK{cik}.json"})
        resolved.append(company)
    return resolved, evidence
