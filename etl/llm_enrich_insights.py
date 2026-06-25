"""Optional LLM enrichment of deterministic insights.

Reads OPENAI_API_KEY / OPENAI_MODEL from (in order):
  1. app_backend/.env
  2. ../Technology Full Pipeline/.env   (existing project key)
  3. process environment

The LLM only REWRITES facts produced by the deterministic engine — the prompt
forbids introducing numbers or claims not present in the fact pack, and the
deterministic caveats are preserved verbatim. If anything fails (no key, no
network, bad response), the deterministic insight stays in place; this module
never degrades the table.

Usage:
    python3 -m etl.llm_enrich_insights --limit 20            # top-N by mkt cap
    python3 -m etl.llm_enrich_insights --tickers NVDA,CIEN
"""

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path

import requests

from etl.insight_engine import INSIGHTS_SCHEMA, _facts_for, compose_insight

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "product_intel.db"
ENV_PATHS = [
    BASE / ".env",
    BASE.parent / "Technology Full Pipeline" / ".env",
]
API_URL = "https://api.openai.com/v1/chat/completions"

SYSTEM_PROMPT = """\
You are an equity research editor. You receive a JSON fact pack about one
company, extracted from SEC filings and a validated product-intelligence
pipeline. Rewrite it as a crisp investor insight.

HARD RULES:
- Use ONLY facts present in the fact pack. Never add numbers, products,
  competitors, or claims that are not in it. No price targets, no buy/sell.
- Neutral, analytical tone. Plain language a retail investor understands.
- Return STRICT JSON: {"headline": str (<= 120 chars),
  "summary": str (2-3 sentences),
  "bullets": [{"point": str, "basis": str}, ...]}  (3-5 bullets)
- Keep each bullet's "basis" copied unchanged from the matching input fact."""


def load_env() -> dict:
    cfg = {}
    for p in ENV_PATHS:
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip())
    import os
    for k in ("OPENAI_API_KEY", "OPENAI_MODEL"):
        if k in os.environ:
            cfg[k] = os.environ[k]
    return cfg


def fact_pack(con, ticker: str) -> dict | None:
    f = _facts_for(con, ticker)
    if not f:
        return None
    det = compose_insight(f)
    return {
        "ticker": ticker,
        "company": f["c"]["name"],
        "subsector": f["c"]["subsector_label"],
        "market_cap_usd": f["c"]["market_cap_usd"],
        "deterministic_headline": det["headline"],
        "facts": json.loads(det["bullets"]),
        "caveats": json.loads(det["caveats"]),
    }


def call_llm(cfg: dict, pack: dict, timeout: int = 60) -> dict:
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {cfg['OPENAI_API_KEY']}"},
        json={
            "model": cfg.get("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(pack, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": 600,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return json.loads(resp.json()["choices"][0]["message"]["content"])


def enrich(tickers: list[str] | None, limit: int) -> dict:
    cfg = load_env()
    if not cfg.get("OPENAI_API_KEY") or "REPLACE" in cfg.get("OPENAI_API_KEY", ""):
        return {"status": "skipped", "reason": "no OPENAI_API_KEY configured"}

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(INSIGHTS_SCHEMA)

    if tickers:
        targets = [t.upper() for t in tickers]
    else:
        targets = [r[0] for r in con.execute(
            """SELECT ticker FROM companies
               ORDER BY market_cap_usd DESC LIMIT ?""", (limit,))]

    stats = {"status": "ok", "enriched": 0, "failed": 0, "model":
             cfg.get("OPENAI_MODEL", "gpt-4o-mini")}
    for t in targets:
        pack = fact_pack(con, t)
        if not pack:
            continue
        try:
            out = call_llm(cfg, pack)
            assert out.get("headline") and out.get("summary") and out.get("bullets")
        except Exception as exc:  # noqa: BLE001 - keep deterministic fallback
            print(f"  {t}: enrich failed ({type(exc).__name__}: {exc}); "
                  "deterministic insight kept")
            stats["failed"] += 1
            continue
        con.execute(
            """UPDATE insights SET headline=?, summary=?, bullets=?,
               method=?, generated_at=? WHERE ticker=?""",
            (str(out["headline"])[:200], str(out["summary"]),
             json.dumps(out["bullets"], ensure_ascii=False),
             f"llm_enriched:{stats['model']}", date.today().isoformat(), t))
        con.commit()
        stats["enriched"] += 1
        print(f"  {t}: enriched")
    con.close()
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--tickers", type=str, default=None)
    args = ap.parse_args()
    res = enrich(args.tickers.split(",") if args.tickers else None, args.limit)
    print(res)
