"""Field parsers for the 210-column wide table.

All multi-value fields in the release CSV use ' | ' as separator.
Structured strings handled here:
  - comparable matches:  'Anchor -> TICKER Product (0.9800,high,tier)'
  - nlp candidates:      'TICKER(tier,0.5276,method)'
  - entity descriptions: 'EntityName: description | EntityName2: ...'
  - revenue text:        'USD 193,479 millions'
  - sec source id:       'src_sec_ibm_10_k_20260224_000005114326000010'
"""

import re

import pandas as pd

SEP = " | "

MATCH_RE = re.compile(r"^(.*?)\s*->\s*(.*?)\s*\(([\d.]+),([\w-]+),([\w-]+)\)$")
NLP_CAND_RE = re.compile(r"^([A-Z][A-Z0-9.\-]*)\((\w+),([\d.]+),(\w+)\)$")
REVENUE_RE = re.compile(r"USD\s*([\d,\.]+)\s*million", re.I)
ACCESSION_RE = re.compile(r"(\d{18})$")
USD_SUFFIX_RE = re.compile(r"\s*\(USD[^)]*\)\s*")


def is_blank(value) -> bool:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return True
    return str(value).strip() in ("", "nan")


def split_pipe(value) -> list[str]:
    if is_blank(value):
        return []
    return [p.strip() for p in str(value).split(SEP) if p.strip()]


def parse_float(value):
    try:
        v = float(value)
        return None if pd.isna(v) else v
    except (TypeError, ValueError):
        return None


def parse_revenue_millions(text):
    """'USD 193,479 millions' -> 193479.0; None when not numeric."""
    if is_blank(text):
        return None
    m = REVENUE_RE.search(str(text))
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def strip_usd_suffix(name: str) -> str:
    """'Compute & Networking (USD 193,479 millions)' -> 'Compute & Networking'."""
    return USD_SUFFIX_RE.sub(" ", str(name)).strip()


def parse_matches(value):
    """Yield (anchor, peer_ticker, peer_product, score, confidence, tier)."""
    out = []
    for item in split_pipe(value):
        m = MATCH_RE.match(item)
        if not m:
            continue
        anchor, target, score, conf, tier = m.groups()
        parts = target.split(None, 1)
        if parts and parts[0].isupper() and len(parts) > 1:
            peer_ticker, peer_product = parts[0], parts[1]
        else:
            peer_ticker, peer_product = None, target
        out.append((anchor, peer_ticker, peer_product, float(score), conf, tier))
    return out


def parse_nlp_candidates(value):
    """Yield (ticker, tier, score, method)."""
    out = []
    for item in split_pipe(value):
        m = NLP_CAND_RE.match(item.strip())
        if m:
            t, tier, score, method = m.groups()
            out.append((t, tier, float(score), method))
    return out


def parse_entity_descriptions(value, entity_names):
    """Split 'Name: desc | Name2: desc2' using known entity names as anchors.

    Longest-name-first matching avoids prefix collisions
    (e.g. 'AI Data Platform' vs 'AI Data Platform for Enterprise').
    """
    descs = {}
    if is_blank(value):
        return descs
    names = sorted(entity_names, key=len, reverse=True)
    for chunk in split_pipe(value):
        for n in names:
            if chunk.startswith(n + ":"):
                d = chunk[len(n) + 1:].strip()
                if n not in descs or len(d) > len(descs[n]):
                    descs[n] = d
                break
    return descs


def sec_edgar_url(cik, source_id):
    """Derive (accession, EDGAR archive URL) from cik + filing source id."""
    if not cik or is_blank(source_id):
        return None, None
    m = ACCESSION_RE.search(str(source_id))
    if not m:
        return None, None
    acc = m.group(1)
    return acc, f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}"
