"""Fetch and cache source documents for the anchor-company pipeline."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import CIENA_FETCH_CACHE_DIR
from scripts.sec_filing_loader import DEFAULT_SEC_HEADERS
from scripts.utils_io import load_json, write_json

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

PROXY_KEEP_SHORT_HINTS = {
    "ai",
    "wan",
    "sd-wan",
    "routing",
    "router",
    "routers",
    "switching",
    "wireless",
    "optical",
    "network",
    "networking",
    "automation",
    "orchestration",
    "security",
    "software",
    "services",
    "brokerage",
    "trading",
    "crypto",
    "wallet",
}

PROXY_NOISE_PATTERNS = (
    re.compile(r"^(title|url source|markdown content|warning):", re.IGNORECASE),
    re.compile(r"^(skip to .+)$", re.IGNORECASE),
    re.compile(r"^(back|close|menu|search|home)$", re.IGNORECASE),
    re.compile(r"^(cookie preferences|preferences|reject all|accept all|always active)$", re.IGNORECASE),
    re.compile(r"^(page not found)$", re.IGNORECASE),
    re.compile(r"^(image \d+)$", re.IGNORECASE),
)

PROXY_NOISE_SNIPPETS = {
    "cookies on this website",
    "your preferences can be changed at any time",
    "necessary cookies",
    "optional cookies",
    "products and services home",
    "future-proof your network with our full-stack offer",
    "cisco security free trials",
    "choose cisco services",
    "worldwide phone numbers",
    "returns portal",
    "watch video view models",
}


def fetch_all_sources(
    source_inventory: list[dict[str, Any]],
    *,
    cache_dir: str | Path = CIENA_FETCH_CACHE_DIR,
    refresh: bool = False,
    fail_fast: bool = False,
) -> dict[str, dict[str, Any]]:
    """Fetch every source document in the inventory."""
    documents: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    for source in source_inventory:
        source_id = source["source_id"]
        try:
            documents[source_id] = fetch_source_document(
                source,
                cache_dir=cache_dir,
                refresh=refresh,
            )
        except Exception as exc:  # pragma: no cover - exercised through CLI
            message = f"{source_id}: {exc}"
            if fail_fast or source.get("required", False):
                raise RuntimeError(message) from exc
            errors.append(message)

    if errors:
        documents["_warnings"] = {"errors": errors}

    return documents


def annotate_source_inventory(source_inventory, documents):
    """Keep failed retrievals visible without presenting them as verified evidence."""
    errors = {
        message.split(": ", 1)[0]: message.split(": ", 1)[1]
        for message in documents.get("_warnings", {}).get("errors", [])
    }
    return [
        {
            **source,
            "fetch_status": "available" if source["source_id"] in documents else "unavailable",
            "fetch_error": errors.get(source["source_id"], ""),
        }
        for source in source_inventory
    ]


def fetch_source_document(
    source: dict[str, Any],
    *,
    cache_dir: str | Path = CIENA_FETCH_CACHE_DIR,
    refresh: bool = False,
) -> dict[str, Any]:
    """Fetch one source and cache the normalized document."""
    cache_root = Path(cache_dir)
    cache_path = cache_root / f"{source['source_id']}.json"
    if cache_path.exists() and not refresh:
        cached = load_json(cache_path)
        if (
            cached.get("source_url") == source["url"]
            and cached.get("source_type") == source["type"]
            and has_source_content(cached)
        ):
            return cached

    strategy = source.get("fetch_strategy", "auto")
    errors: list[str] = []
    methods = _resolve_fetch_methods(strategy)
    if _is_sec_source(source["url"]):
        methods = ["direct_html", "proxy_markdown"]
    document: dict[str, Any] | None = None

    for method_name in methods:
        try:
            if method_name == "direct_html":
                fetched = _fetch_direct_html(source)
            elif method_name == "proxy_markdown":
                fetched = _fetch_proxy_markdown(source)
            else:  # pragma: no cover - guarded by _resolve_fetch_methods
                raise ValueError(f"Unsupported fetch strategy: {method_name}")
            if not has_source_content(fetched):
                raise ValueError("source contains no extracted text")
            document = fetched
            break
        except Exception as exc:
            errors.append(f"{method_name}: {exc}")

    if document is None:
        raise RuntimeError("; ".join(errors))

    document["source_id"] = source["source_id"]
    document["source_url"] = source["url"]
    document["source_type"] = source["type"]
    document["source_title"] = source["title"]
    document["notes"] = source.get("notes", "")
    document["fetch_errors"] = errors

    write_json(cache_path, document)
    return document


def has_source_content(document: dict[str, Any]) -> bool:
    title = str(document.get("title") or "").strip()
    if re.search(r"\b(?:page not found|404 not found|access denied|request blocked)\b", title, re.I):
        return False
    return any(
        str(document.get(key) or "").strip()
        for key in ("text", "product_description", "meta_description")
    )


def _resolve_fetch_methods(strategy: str) -> list[str]:
    if strategy == "direct_html":
        return ["direct_html", "proxy_markdown"]
    if strategy == "proxy_markdown":
        return ["proxy_markdown", "direct_html"]
    if strategy == "auto":
        return ["direct_html", "proxy_markdown"]
    raise ValueError(f"Unknown fetch strategy: {strategy}")


def _fetch_direct_html(source: dict[str, Any]) -> dict[str, Any]:
    response = requests.get(
        source["url"],
        headers=_headers_for_url(source["url"]),
        timeout=(5, 20),
        allow_redirects=True,
    )
    response.raise_for_status()

    content_type = response.headers.get("content-type", "")
    if "html" not in content_type and "<html" not in response.text.lower():
        raise ValueError(f"Expected HTML but received {content_type or 'unknown content'}")

    soup = BeautifulSoup(response.text, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta_description = _extract_meta_description(soup)
    product_schema = _extract_product_schema(soup)
    headings = _collect_unique_text(
        node.get_text(" ", strip=True)
        for node in soup.select("main h1, main h2, main h3, article h1, article h2, article h3")
    )
    body_blocks = _collect_unique_text(
        node.get_text(" ", strip=True)
        for node in soup.select(
            "main p, main li, article p, article li, .rich-text p, .rich-text li"
        )
    )
    if not body_blocks and _is_sec_source(source["url"]):
        body_blocks = _collect_unique_text(
            node.get_text(" ", strip=True)
            for node in soup.select("body p, body li, body td, body div")
        )
        if not body_blocks:
            body_blocks = [soup.get_text(" ", strip=True)]
    text_parts = [
        title,
        meta_description,
        product_schema.get("name", ""),
        product_schema.get("description", ""),
        *headings,
        *body_blocks,
    ]
    text = "\n".join(part for part in text_parts if part).strip()

    return {
        "fetch_method": "direct_html",
        "final_url": response.url,
        "title": title,
        "meta_description": meta_description,
        "headings": headings,
        "product_name": product_schema.get("name", ""),
        "product_description": product_schema.get("description", ""),
        "operating_segment_revenue": extract_operating_segment_revenue(soup)
        if source["type"] == "sec_filing_10k" else {},
        "text": text,
    }


def extract_operating_segment_revenue(soup: BeautifulSoup) -> dict[str, list[int | float]]:
    """Read a reconciled fiscal-year operating-segment table in USD thousands."""
    for unit in soup.find_all(string=re.compile(r"in thousands,\s*except percentage data", re.I)):
        table = unit.find_next("table")
        if table is None:
            continue
        rows = [
            [cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)]
            for row in table.find_all("tr")
        ]
        rows = [[cell for cell in row if cell and cell != "$"] for row in rows]
        if not any(row and row[0].casefold() == "fiscal year" for row in rows):
            continue
        headers = next((row for row in rows if row and re.fullmatch(r"20\d{2}", row[0])), [])
        if len(headers) < 4 or not headers[1].startswith("%") or not headers[3].startswith("%"):
            continue
        if not re.fullmatch(r"20\d{2}", headers[2]) or int(headers[0]) <= int(headers[2]):
            continue
        metrics = {}
        for row in rows:
            if len(row) < 5:
                continue
            amount = row[1].removeprefix("$").strip().replace(",", "")
            share = row[2].removesuffix("%").strip()
            if amount.isdecimal() and re.fullmatch(r"\d+(?:\.\d+)?", share) and 0 <= float(share) <= 100:
                metrics[row[0].casefold()] = [int(amount) * 1000, float(share)]
        if metrics.get("consolidated revenue", [None, None])[1] == 100:
            return metrics
    return {}


def _fetch_proxy_markdown(source: dict[str, Any]) -> dict[str, Any]:
    proxy_url = _build_proxy_url(source["url"])
    response = requests.get(proxy_url, headers=_headers_for_url(source["url"]), timeout=(5, 60))
    response.raise_for_status()

    raw_text = response.text.strip()
    if not raw_text:
        raise ValueError("Proxy markdown response was empty")

    title = _extract_prefixed_value(raw_text, "Title:")
    text = _clean_proxy_markdown_text(
        raw_text,
        title=title,
        source_type=source.get("type", ""),
    )
    if not text:
        text = raw_text

    return {
        "fetch_method": "proxy_markdown",
        "final_url": proxy_url,
        "title": title,
        "meta_description": "",
        "headings": [],
        "product_name": "",
        "product_description": "",
        "raw_text": raw_text,
        "text": text,
    }


def _build_proxy_url(url: str) -> str:
    parsed = urlparse(url)
    stripped = f"{parsed.netloc}{parsed.path}"
    if parsed.query:
        stripped = f"{stripped}?{parsed.query}"
    return f"https://r.jina.ai/http://{stripped}"


def _extract_meta_description(soup: BeautifulSoup) -> str:
    tag = (
        soup.find("meta", attrs={"name": "description"})
        or soup.find("meta", attrs={"property": "og:description"})
        or soup.find("meta", attrs={"name": "twitter:description"})
    )
    return tag.get("content", "").strip() if tag else ""


def _extract_product_schema(soup: BeautifulSoup) -> dict[str, str]:
    for script in soup.find_all("script", type="application/ld+json"):
        raw_text = script.get_text(strip=True)
        if not raw_text:
            continue
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError:
            continue

        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "Product":
                return {
                    "name": str(item.get("name", "")).strip(),
                    "description": str(item.get("description", "")).strip(),
                }

    return {"name": "", "description": ""}


def _extract_prefixed_value(text: str, prefix: str) -> str:
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.removeprefix(prefix).strip()
    return ""


def _clean_proxy_markdown_text(
    text: str,
    *,
    title: str,
    source_type: str,
) -> str:
    if "Markdown Content:" in text:
        text = text.split("Markdown Content:", 1)[1]

    lines = text.splitlines()
    keep_after_title = source_type != "sec_filing_10k"
    started = not keep_after_title
    cleaned_lines: list[str] = []
    char_budget = 12000 if source_type == "sec_filing_10k" else 2400
    line_budget = 120 if source_type == "sec_filing_10k" else 18
    normalized_title = _normalize_proxy_line(title).lower()

    for raw_line in lines:
        cleaned = _normalize_proxy_line(raw_line)
        if not cleaned or _is_proxy_noise_line(cleaned):
            continue

        lowered = cleaned.lower()
        if keep_after_title and not started:
            if normalized_title and (
                lowered == normalized_title
                or lowered.startswith(normalized_title)
                or normalized_title in lowered
            ):
                started = True
            else:
                continue

        if cleaned_lines and cleaned == cleaned_lines[-1]:
            continue

        cleaned_lines.append(cleaned)
        if len(cleaned_lines) >= line_budget and sum(len(item) for item in cleaned_lines) >= char_budget:
            break

    return "\n".join(cleaned_lines).strip()


def _normalize_proxy_line(line: str) -> str:
    cleaned = str(line).strip()
    if not cleaned:
        return ""

    cleaned = re.sub(r"\[\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"^[*+\-]\s*", "", cleaned)
    cleaned = re.sub(r"^\d+\.\s*", "", cleaned)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" -|")


def _is_proxy_noise_line(line: str) -> bool:
    lowered = line.lower()
    if any(pattern.search(line) for pattern in PROXY_NOISE_PATTERNS):
        return True
    if any(snippet in lowered for snippet in PROXY_NOISE_SNIPPETS):
        return True
    if lowered.startswith("http://") or lowered.startswith("https://"):
        return True
    if re.fullmatch(r"\d+(?:\.\d+)?", lowered):
        return True
    if len(lowered) < 28 and not any(token in lowered for token in PROXY_KEEP_SHORT_HINTS):
        return True
    if (
        len(lowered) < 55
        and not re.search(r"[.!?]", lowered)
        and not re.search(r"\d", lowered)
        and not any(token in lowered for token in PROXY_KEEP_SHORT_HINTS)
    ):
        return True
    if lowered.count("  ") > 4:
        return True
    return False


def _collect_unique_text(values: Any) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []

    for value in values:
        item = " ".join(str(value).split()).strip()
        if not item or item in seen:
            continue
        seen.add(item)
        cleaned.append(item)

    return cleaned


def _is_sec_source(url: str) -> bool:
    hostname = (urlparse(url).hostname or "").lower()
    return hostname.endswith("sec.gov") or hostname.endswith("data.sec.gov")


def _headers_for_url(url: str) -> dict[str, str]:
    if _is_sec_source(url):
        headers = dict(DEFAULT_SEC_HEADERS)
        headers.setdefault("Accept-Language", "en-US,en;q=0.9")
        return headers
    return DEFAULT_HEADERS


__all__ = [
    "fetch_all_sources",
    "fetch_source_document",
]
