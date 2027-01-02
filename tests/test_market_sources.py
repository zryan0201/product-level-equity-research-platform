"""Regression coverage for SEC publication delays and source integrity."""
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from etl import refresh_market as market


AGENT = "ProductIntel tests test@example.com"
ROLLING = "Archives/edgar/full-index/master.idx"
PREVIOUS = "Archives/edgar/full-index/2026/QTR4/master.idx"
BASE = {"as_of": "2026-12-10", "quarter": "2026Q3", "companies": {"ABC": {"cik": 42}}}
LISTINGS = {"ABC": {"ticker": "ABC", "name": "Example", "cik": 42, "exchange": "Nasdaq"}}


def filing(day, serial=1):
    accession = f"0000000042-{day.year % 100:02d}-{serial:06d}"
    return f"42|Example|8-K|{day.isoformat()}|edgar/data/42/{accession}.txt"


def master(received, *rows):
    header = (
        "Description:           Master Index of EDGAR Dissemination Feed\n"
        f"Last Data Received:    {received.strftime('%B %d, %Y')}\n"
        "Comments:              webmaster@sec.gov\n\n"
        "CIK|Company Name|Form Type|Date Filed|Filename\n"
        "--------------------------------------------------------------------------------\n"
    )
    return (header + "\n".join(rows) + "\n").encode("ascii")


class MarketSourcesTest(unittest.TestCase):
    def feed(self, today, sources, prior=None):
        with patch.object(market, "download", side_effect=sources):
            return market.build_market(
                today, LISTINGS, market.recent_indexes(today, AGENT),
                BASE, prior or {}, self.fail,
            )

    def test_year_rollover_uses_published_index_without_duplicate_filings(self):
        last = date(2026, 12, 31)
        raw = master(last, filing(last))
        with patch.object(market, "download", side_effect=[raw, raw]) as download:
            result = market.build_market(
                date(2027, 1, 1), LISTINGS,
                market.recent_indexes(date(2027, 1, 1), AGENT),
                BASE, {}, self.fail,
            )
        self.assertEqual([call.args[0] for call in download.call_args_list], [PREVIOUS, ROLLING])
        self.assertEqual(result["asOf"], "2027-01-01")
        self.assertEqual(result["through"], "2026-12-31")
        self.assertEqual(len(result["filings"]["42"]), 1)

    def test_rolling_index_adds_new_quarter_filings(self):
        old, new = date(2026, 12, 31), date(2027, 1, 4)
        result = self.feed(date(2027, 1, 5), [master(old, filing(old)), master(new, filing(new))])
        self.assertEqual(result["through"], "2027-01-04")
        self.assertEqual([row["date"] for row in result["filings"]["42"]], ["2027-01-04", "2026-12-31"])

    def test_april_rollover_also_uses_latest_published_index(self):
        last = date(2027, 3, 31)
        raw = master(last, filing(last))
        with patch.object(market, "download", side_effect=[raw, raw]) as download:
            sources = list(market.recent_indexes(date(2027, 4, 1), AGENT))
        self.assertEqual(len(sources), 2)
        self.assertEqual([call.args[0] for call in download.call_args_list], [
            "Archives/edgar/full-index/2027/QTR1/master.idx", ROLLING,
        ])

    def test_http_failures_from_either_source_are_not_ignored(self):
        valid = master(date(2026, 12, 31), filing(date(2026, 12, 31)))
        for status in (403, 404, 429):
            for source in ("historical", "rolling"):
                with self.subTest(status=status, source=source):
                    error = HTTPError("https://www.sec.gov/" + ROLLING, status, "unavailable", {}, None)
                    responses = [error] if source == "historical" else [valid, error]
                    with patch.object(market, "download", side_effect=responses):
                        with self.assertRaises(HTTPError) as caught:
                            list(market.recent_indexes(date(2027, 1, 1), AGENT))
                    self.assertEqual(caught.exception.code, status)

    def test_success_status_with_invalid_index_cannot_hide_missing_source(self):
        valid = master(date(2026, 12, 31), filing(date(2026, 12, 31)))
        invalid = [
            b"", b"<html>Request denied</html>",
            valid.replace(b"Master Index of EDGAR Dissemination Feed", b"Company Index"),
            valid.replace(b"CIK|Company Name|Form Type|Date Filed|Filename", b"unexpected columns"),
            valid.replace(b"Last Data Received:", b"Missing Date:"),
            valid.replace(b"December 31, 2026", b"February 30, 2027"),
        ]
        for raw in invalid:
            for position in (0, 1):
                with self.subTest(payload=raw[:70], position=position):
                    sources = [raw, valid] if position == 0 else [valid, raw]
                    with patch.object(market, "download", side_effect=sources):
                        with self.assertRaises(ValueError):
                            list(market.recent_indexes(date(2027, 1, 1), AGENT))

    def test_real_header_accepts_standard_line_endings(self):
        received = date(2026, 12, 31)
        raw = master(received, filing(received))
        self.assertEqual(market.index_date(raw), received)
        self.assertEqual(market.index_date(raw.replace(b"\n", b"\r\n")), received)

    def test_previous_quarter_rollover_grace_has_an_end(self):
        last = date(2026, 12, 31)
        raw = master(last, filing(last))
        self.assertEqual(self.feed(date(2027, 1, 6), [raw, raw])["through"], "2026-12-31")
        with self.assertRaises(ValueError):
            self.feed(date(2027, 1, 7), [raw, raw])

    def test_future_and_stale_rolling_headers_fail(self):
        old = date(2026, 12, 31)
        cases = [
            (date(2027, 1, 5), date(2027, 1, 6)),
            (date(2027, 2, 10), date(2027, 2, 2)),
        ]
        for today, received in cases:
            with self.subTest(today=today, received=received):
                with self.assertRaises(ValueError):
                    self.feed(today, [master(old, filing(old)), master(received, filing(received))])

    def test_historical_index_must_match_the_requested_quarter(self):
        wrong = date(2026, 9, 30)
        latest = date(2026, 12, 31)
        with self.assertRaises(ValueError):
            self.feed(date(2027, 1, 1), [master(wrong, filing(wrong)), master(latest, filing(latest))])

    def test_recent_source_header_does_not_override_stale_filing_dates(self):
        previous, today = date(2026, 12, 31), date(2027, 1, 10)
        with self.assertRaises(ValueError):
            self.feed(today, [
                master(previous, filing(previous)),
                master(today, filing(date(2027, 1, 1))),
            ])

    def test_recent_source_header_does_not_allow_coverage_regression(self):
        previous, today = date(2026, 12, 31), date(2027, 1, 10)
        prior = {"asOf": "2027-01-06", "through": "2027-01-06"}
        with self.assertRaises(ValueError):
            self.feed(today, [
                master(previous, filing(previous)),
                master(today, filing(date(2027, 1, 5))),
            ], prior)

    def test_failed_source_leaves_the_published_file_unchanged(self):
        source = {"fields": ["cik", "name", "ticker", "exchange"], "data": [
            [i + 1, f"Issuer {i}", f"T{i}", "Nasdaq"] for i in range(4000)
        ]}
        old_bytes = b'{"asOf":"2026-12-31","through":"2026-12-30","listings":[]}\n'
        responses = [
            json.dumps(source).encode("ascii"),
            master(date(2026, 12, 31), filing(date(2026, 12, 31))),
            HTTPError("https://www.sec.gov/" + ROLLING, 403, "Forbidden", {}, None),
        ]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "data").mkdir()
            (root / "data/quarterly_filings.json").write_text(json.dumps(BASE), encoding="utf-8")
            output = root / "market.json"
            output.write_bytes(old_bytes)
            with (
                patch.object(market, "ROOT", root),
                patch.dict(os.environ, {"SEC_USER_AGENT": AGENT}),
                patch.object(sys, "argv", ["refresh_market", str(output)]),
                patch.object(market, "datetime", wraps=datetime) as clock,
                patch.object(market, "download", side_effect=responses),
            ):
                clock.now.return_value = datetime(2027, 1, 1, tzinfo=timezone.utc)
                with self.assertRaises(HTTPError):
                    market.main()
            self.assertEqual(output.read_bytes(), old_bytes)
            self.assertEqual(sorted(path.name for path in root.iterdir()), ["data", "market.json"])
