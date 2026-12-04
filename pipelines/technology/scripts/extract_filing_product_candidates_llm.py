"""Extract exact product-name candidates from new official filing evidence packets."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import time
from typing import Any

import requests

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from continuous_intelligence_common import (
    CONTINUOUS_OUTPUT_DIR,
    normalize_text,
    read_csv,
    safe_float,
    stable_id,
    utc_now,
    write_csv,
    write_json,
)
from openai_config import load_openai_api_key, load_openai_model


PROMPT_VERSION = "filing_product_candidate_extractor_v1"
OUTPUT_FIELDS = [
    "candidate_evidence_id",
    "source_evidence_id",
    "source_document_id",
    "ticker",
    "company_name",
    "product_name",
    "product_description",
    "ownership_phrase",
    "source_url",
    "evidence_path",
    "evidence_snippet",
    "confidence",
    "extraction_method",
    "llm_model",
    "prompt_version",
    "observed_at",
]


def extract_filing_product_candidates_llm(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    model: str = "",
    batch_size: int = 10,
    workers: int = 4,
    limit: int = 0,
) -> dict[str, Any]:
    """Use the LLM for recall, then require exact same-packet text before export."""
    api_key = load_openai_api_key()
    if not api_key:
        summary = {"status": "missing_openai_api_key", "production_database_mutated": False}
        write_json(output_dir / "filing_product_candidate_llm_summary.json", summary)
        return summary
    selected_model = model or load_openai_model("gpt-4.1-mini")
    sources = {
        row.get("source_document_id", ""): row
        for row in read_csv(output_dir / "source_document_registry.csv")
        if row.get("source_document_id")
    }
    packets = [
        row
        for row in read_csv(output_dir / "filing_delta_evidence.csv")
        if row.get("evidence_type") in {"product_change", "business_change"}
        and row.get("evidence_snippet")
        and row.get("source_url", "").startswith("https://www.sec.gov/")
    ]
    if limit > 0:
        packets = packets[:limit]
    cache_dir = output_dir / "llm_cache" / "filing_product_candidates"
    cache_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, list[dict[str, Any]]] = {}
    pending: list[dict[str, str]] = []
    for packet in packets:
        cache_path = filing_cache_path(cache_dir, packet, selected_model)
        if cache_path.exists():
            results[packet["evidence_id"]] = json.loads(cache_path.read_text(encoding="utf-8"))
        else:
            pending.append(packet)

    batches = [pending[start : start + max(1, batch_size)] for start in range(0, len(pending), max(1, batch_size))]
    with ThreadPoolExecutor(max_workers=max(1, min(workers, 6))) as executor:
        futures = {executor.submit(call_batch_with_retry, api_key, selected_model, batch): batch for batch in batches}
        for future in as_completed(futures):
            batch = futures[future]
            raw_by_id = {
                str(item.get("evidence_id") or ""): item.get("products", [])
                for item in future.result()
                if isinstance(item, dict)
            }
            for packet in batch:
                normalized = normalize_packet_products(packet, raw_by_id.get(packet["evidence_id"], []))
                results[packet["evidence_id"]] = normalized
                filing_cache_path(cache_dir, packet, selected_model).write_text(
                    json.dumps(normalized, indent=2, ensure_ascii=True),
                    encoding="utf-8",
                )

    prior = {
        row["candidate_evidence_id"]: row
        for row in read_csv(output_dir / "filing_product_candidate_evidence.csv")
        if row.get("candidate_evidence_id")
    }
    observed_at = utc_now()
    accepted = dict(prior)
    for packet in packets:
        source = sources.get(packet.get("source_document_id", ""), {})
        for product in results.get(packet["evidence_id"], []):
            product_name = product["product_name"]
            candidate_id = stable_id("filing_product", packet.get("ticker", ""), product_name, packet["evidence_id"])
            accepted[candidate_id] = {
                "candidate_evidence_id": candidate_id,
                "source_evidence_id": packet["evidence_id"],
                "source_document_id": packet.get("source_document_id", ""),
                "ticker": packet.get("ticker", ""),
                "company_name": source.get("company_name", ""),
                "product_name": product_name,
                "product_description": product.get("product_description", ""),
                "ownership_phrase": product.get("ownership_phrase", ""),
                "source_url": packet.get("source_url", ""),
                "evidence_path": packet.get("local_text_path", ""),
                "evidence_snippet": packet.get("evidence_snippet", ""),
                "confidence": f"{product.get('confidence', 0.0):.4f}",
                "extraction_method": "llm_candidate_plus_exact_filing_text_guard",
                "llm_model": selected_model,
                "prompt_version": PROMPT_VERSION,
                "observed_at": observed_at,
            }
    rows = sorted(accepted.values(), key=lambda row: (row.get("ticker", ""), row.get("product_name", "")))
    write_csv(output_dir / "filing_product_candidate_evidence.csv", rows, OUTPUT_FIELDS)
    summary = {
        "status": "generated_shadow_candidates",
        "packet_count": len(packets),
        "new_or_current_candidate_count": sum(len(results.get(packet["evidence_id"], [])) for packet in packets),
        "cumulative_candidate_count": len(rows),
        "model": selected_model,
        "prompt_version": PROMPT_VERSION,
        "production_database_mutated": False,
    }
    write_json(output_dir / "filing_product_candidate_llm_summary.json", summary)
    return summary


def filing_cache_path(cache_dir: Path, packet: dict[str, str], model: str) -> Path:
    digest = hashlib.sha256(
        f"{PROMPT_VERSION}|{model}|{packet.get('evidence_id', '')}|{packet.get('evidence_snippet', '')}".encode("utf-8")
    ).hexdigest()[:20]
    return cache_dir / f"{stable_id('filing_packet', packet.get('evidence_id', ''))}_{digest}.json"


def call_batch_with_retry(api_key: str, model: str, batch: list[dict[str, str]]) -> list[dict[str, Any]]:
    for attempt in range(3):
        try:
            return call_batch(api_key, model, batch)
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError):
            time.sleep(1.5 * (attempt + 1))
    return [{"evidence_id": row["evidence_id"], "products": []} for row in batch]


def call_batch(api_key: str, model: str, batch: list[dict[str, str]]) -> list[dict[str, Any]]:
    prompt = {
        "task": "Extract exact company-owned product, platform, software, or model names from each SEC filing excerpt.",
        "rules": [
            "Use only the supplied excerpt and reporting-company ticker.",
            "Return a name only when the exact character sequence appears in that same excerpt.",
            "Exclude broad categories, segments, standards, features, competitors, partners, and customer products.",
            "ownership_phrase must quote the nearby wording that supports first-party ownership or offering.",
            "An excerpt may legitimately contain zero products.",
        ],
        "output_schema": {
            "results": [
                {
                    "evidence_id": "same id",
                    "products": [
                        {
                            "product_name": "exact filing text",
                            "product_description": "one excerpt-grounded sentence",
                            "ownership_phrase": "short exact ownership wording",
                            "confidence": "0 to 1",
                        }
                    ],
                }
            ]
        },
        "packets": [
            {
                "evidence_id": row.get("evidence_id", ""),
                "ticker": row.get("ticker", ""),
                "evidence_type": row.get("evidence_type", ""),
                "excerpt": row.get("evidence_snippet", "")[:2200],
            }
            for row in batch
        ],
    }
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": "You are a conservative SEC filing product-entity extractor. Return JSON only."},
                {"role": "user", "content": json.dumps(prompt, ensure_ascii=True)},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        },
        timeout=90,
    )
    response.raise_for_status()
    payload = json.loads(response.json()["choices"][0]["message"]["content"])
    rows = payload.get("results", [])
    if not isinstance(rows, list):
        raise ValueError("LLM response is missing results list")
    return rows


def normalize_packet_products(packet: dict[str, str], products: Any) -> list[dict[str, Any]]:
    excerpt = packet.get("evidence_snippet", "")
    excerpt_normalized = normalize_text(excerpt)
    output: dict[str, dict[str, Any]] = {}
    if not isinstance(products, list):
        return []
    for product in products:
        if not isinstance(product, dict):
            continue
        name = str(product.get("product_name") or "").strip(" .,:;|-\u2013\u2014")
        name_normalized = normalize_text(name)
        confidence = max(0.0, min(1.0, safe_float(product.get("confidence"))))
        ownership_phrase = str(product.get("ownership_phrase") or "").strip()
        ownership_normalized = normalize_text(ownership_phrase)
        if not name_normalized or name_normalized not in excerpt_normalized or confidence < 0.75:
            continue
        if ownership_normalized and ownership_normalized not in excerpt_normalized:
            ownership_phrase = ""
        if len(name) > 90 or len(name_normalized.split()) > 10:
            continue
        output[name_normalized] = {
            "product_name": name,
            "product_description": str(product.get("product_description") or "").strip()[:420],
            "ownership_phrase": ownership_phrase[:300],
            "confidence": confidence,
        }
    return list(output.values())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--model", default="")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = extract_filing_product_candidates_llm(
        output_dir=args.output_dir,
        model=args.model,
        batch_size=args.batch_size,
        workers=args.workers,
        limit=args.limit,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
