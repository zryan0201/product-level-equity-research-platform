from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


def read_csv(path: str | Path) -> list[dict[str, str]]:
    target = Path(path)
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: str | Path, rows: Iterable[dict[str, Any]], fieldnames: list[str]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: str | Path, payload: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def normalize_name(value: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", value or "")
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned.lower()).strip()
    return re.sub(r"\s+", " ", cleaned)


def split_pipe(value: str) -> list[str]:
    parts = [part.strip() for part in (value or "").split("|")]
    return [part for part in parts if part]


def clean_source_name(value: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*$", "", value or "").strip()


def parse_percent(value: str) -> float | None:
    match = re.search(r"[-+]?\d+(?:\.\d+)?", value or "")
    if not match:
        return None
    return float(match.group(0))


def parse_revenue_amount(value: str) -> float | None:
    """Parse a revenue string into USD units.

    The parser is intentionally conservative. Percent-only strings return None
    because text such as "25.2% of revenue" is not a disclosed dollar amount.
    """
    raw = (value or "").strip()
    if not raw:
        return None
    lowered = raw.lower()
    if "not separately" in lowered or "not applicable" in lowered:
        return None
    if "%" in raw and not re.search(r"\b(?:million|billion|thousand|usd|\$)\b", lowered):
        return None
    match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", raw)
    if not match:
        return None
    number = float(match.group(0).replace(",", ""))
    if "billion" in lowered:
        return number * 1_000_000_000
    if "million" in lowered:
        return number * 1_000_000
    if "thousand" in lowered:
        return number * 1_000
    return number


def safe_float(value: Any) -> float | None:
    if value in {None, ""}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def average(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def group_by(rows: Iterable[dict[str, Any]], *keys: str) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[tuple(row.get(key, "") for key in keys)].append(row)
    return groups


def first_non_empty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""
