"""Run OpenAI-backed reasoning for high-priority product comparable pairs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import requests

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

from icb_technology_taxonomy import BASE_DIR
from openai_config import load_openai_api_key, load_openai_model

SECTOR_DIR = (
    BASE_DIR
    / "technology"
    / "sectors"
    / "101020_technology_hardware_and_equipment"
)
CACHE_DIR = BASE_DIR / "data" / "processed" / "llm_reasoning_cache" / "product_pairs"

INPUT_CSV = SECTOR_DIR / "outputs" / "completed_subsectors_product_comparable_layer.csv"
OUTPUT_JSON = SECTOR_DIR / "outputs" / "product_comparable_llm_reasoning_overrides.json"
OUTPUT_CSV = SECTOR_DIR / "outputs" / "product_comparable_llm_reasoning_overrides.csv"

CSV_FIELDS = [
    "product_pair_key",
    "anchor_ticker",
    "anchor_revenue_source_name",
    "anchor_product_name",
    "peer_ticker",
    "peer_product_name",
    "source_product_similarity_score",
    "source_comparison_type",
    "source_review_status",
    "reasoning_method",
    "model",
    "product_relationship_tier",
    "reasoning_decision",
    "reasoning_confidence",
    "reasoning_summary",
    "llm_rationale",
    "evidence_gaps",
    "created_from_cache",
]

PREFERRED_MODELS = [
    "gpt-4.1-mini",
    "gpt-4o-mini",
    "gpt-5-mini",
    "gpt-5.1-mini",
    "gpt-4.1",
    "gpt-4o",
]

VALID_TIERS = {
    "core_product_peer",
    "partial_product_peer",
    "official_reference_peer",
    "adjacent_ecosystem",
    "broad_reference_or_review",
    "reject_or_manual_review",
}

VALID_DECISIONS = {
    "keep_core",
    "keep_partial",
    "use_as_reference",
    "keep_adjacent_or_review",
    "manual_review_before_keep",
    "manual_review",
    "review_or_reject",
}


def build_llm_reasoning_overrides(
    limit: int,
    model: str | None,
    dry_run: bool,
    *,
    append_existing: bool = True,
    subsector_code: str = "",
) -> dict[str, Any]:
    """Build LLM reasoning overrides for high-priority comparable rows."""
    api_key = load_api_key()
    rows = load_rows(INPUT_CSV)
    if subsector_code:
        rows = [row for row in rows if row.get("anchor_subsector_code") == subsector_code]
    existing_records = load_existing_records() if append_existing else []
    existing_keys = {record.get("product_pair_key", "") for record in existing_records if record.get("product_pair_key")}
    selected = select_high_priority_rows(rows, limit=limit, skip_keys=existing_keys)

    if not api_key:
        if append_existing and existing_records:
            payload = {
                "override_id": "technology_hardware_product_comparable_llm_reasoning_overrides_v1",
                "status": "missing_openai_api_key_existing_records_preserved",
                "selected_count": len(selected),
                "subsector_code": subsector_code,
                "existing_record_count": len(existing_records),
                "record_count": len(existing_records),
                "records": existing_records,
                "notes": "No API key was visible through OPENAI_API_KEY, project .env, or ~/.openai_api_key; existing records were preserved.",
            }
            write_json(OUTPUT_JSON, payload)
            write_csv(OUTPUT_CSV, existing_records, CSV_FIELDS)
            return payload
        payload = {
            "override_id": "technology_hardware_product_comparable_llm_reasoning_overrides_v1",
            "status": "missing_openai_api_key",
            "selected_count": len(selected),
            "subsector_code": subsector_code,
            "records": [],
            "notes": "No API key was visible through OPENAI_API_KEY, project .env, or ~/.openai_api_key.",
        }
        write_json(OUTPUT_JSON, payload)
        write_csv(OUTPUT_CSV, [], CSV_FIELDS)
        return payload

    selected_model = model or load_openai_model("") or choose_model(api_key)
    if not selected_model:
        payload = {
            "override_id": "technology_hardware_product_comparable_llm_reasoning_overrides_v1",
            "status": "no_supported_model_found",
            "selected_count": len(selected),
            "subsector_code": subsector_code,
            "records": [],
            "notes": "The API key worked enough to query models, but no preferred model was available.",
        }
        write_json(OUTPUT_JSON, payload)
        write_csv(OUTPUT_CSV, [], CSV_FIELDS)
        return payload

    new_records = []
    if dry_run:
        selected = selected[: min(5, len(selected))]

    for index, row in enumerate(selected, start=1):
        record = reason_row(row, api_key, selected_model)
        new_records.append(record)
        if index % 20 == 0:
            print(f"LLM reasoned {index}/{len(selected)} pairs.", flush=True)
            partial_records = dedupe_records(existing_records + new_records)
            partial_payload = {
                "override_id": "technology_hardware_product_comparable_llm_reasoning_overrides_v1",
                "status": "partial_generated",
                "model": selected_model,
                "selected_count": len(selected),
                "subsector_code": subsector_code,
                "existing_record_count": len(existing_records),
                "new_record_count": len(new_records),
                "record_count": len(partial_records),
                "dry_run": dry_run,
                "append_existing": append_existing,
                "records": partial_records,
            }
            write_json(OUTPUT_JSON, partial_payload)
            write_csv(OUTPUT_CSV, partial_records, CSV_FIELDS)
        time.sleep(0.05)

    records = dedupe_records(existing_records + new_records)

    payload = {
        "override_id": "technology_hardware_product_comparable_llm_reasoning_overrides_v1",
        "status": "generated",
        "model": selected_model,
        "selected_count": len(selected),
        "subsector_code": subsector_code,
        "existing_record_count": len(existing_records),
        "new_record_count": len(new_records),
        "record_count": len(records),
        "dry_run": dry_run,
        "append_existing": append_existing,
        "records": records,
    }
    write_json(OUTPUT_JSON, payload)
    write_csv(OUTPUT_CSV, records, CSV_FIELDS)
    return payload


def load_api_key() -> str:
    """Load API key from env, project .env, or local private key file."""
    return load_openai_api_key()


def choose_model(api_key: str) -> str:
    """Pick an available model without printing credentials."""
    response = requests.get(
        "https://api.openai.com/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=20,
    )
    response.raise_for_status()
    available = {item.get("id", "") for item in response.json().get("data", [])}
    for model in PREFERRED_MODELS:
        if model in available:
            return model
    fallback = sorted(model for model in available if "gpt" in model and "mini" in model)
    return fallback[0] if fallback else ""


def select_high_priority_rows(rows: list[dict[str, str]], limit: int, skip_keys: set[str] | None = None) -> list[dict[str, str]]:
    """Select highest-value rows for LLM review."""
    skip_keys = skip_keys or set()
    candidates = [
        row
        for row in rows
        if row.get("peer_ticker")
        and product_pair_key(row) not in skip_keys
        and (
            "manual_review" in row.get("reasoning_decision", "")
            or row.get("review_status") == "human_review_recommended"
            or row.get("comparison_type") == "product_category_retrieval_candidate"
            or row.get("confidence_label") == "low"
        )
    ]
    candidates.sort(key=priority_key)
    output = []
    seen_anchor_products = set()
    for row in candidates:
        anchor_key = (row.get("anchor_ticker", ""), row.get("anchor_revenue_source_name", ""), row.get("anchor_product_name", ""))
        if anchor_key in seen_anchor_products and len(output) >= limit // 2:
            continue
        seen_anchor_products.add(anchor_key)
        output.append(row)
        if len(output) >= limit:
            break
    return output


def load_existing_records() -> list[dict[str, str]]:
    """Load existing LLM override records so later batches can extend them."""
    if not OUTPUT_JSON.exists():
        return []
    payload = load_json(OUTPUT_JSON)
    records = payload.get("records", [])
    return [
        {field: str(record.get(field, "") or "") for field in CSV_FIELDS}
        for record in records
        if record.get("product_pair_key")
    ]


def dedupe_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep one override per product pair, preferring newer records."""
    by_key: dict[str, dict[str, str]] = {}
    order = []
    for record in records:
        key = record.get("product_pair_key", "")
        if not key:
            continue
        if key not in by_key:
            order.append(key)
        by_key[key] = record
    return [by_key[key] for key in order]


def priority_key(row: dict[str, str]) -> tuple[int, int, float, str]:
    """Sort rows by review need and importance."""
    decision_rank = 0 if "manual_review" in row.get("reasoning_decision", "") else 1
    retrieval_rank = 0 if row.get("comparison_type") == "product_category_retrieval_candidate" else 1
    score = float(row.get("product_similarity_score") or 0)
    return (decision_rank, retrieval_rank, -score, row.get("anchor_ticker", ""))


def reason_row(row: dict[str, str], api_key: str, model: str) -> dict[str, str]:
    """Reason one product pair with cache."""
    key = product_pair_key(row)
    cache_path = CACHE_DIR / f"{key}.json"
    if cache_path.exists():
        cached = load_json(cache_path)
        cached["created_from_cache"] = "true"
        return cached

    prompt = build_prompt(row)
    result = call_chat_completion_with_retry(api_key, model, prompt)
    if result.get("_request_failed"):
        record = fallback_record_for_failed_request(row, key, model, result.get("_error", "request_failed"))
    else:
        record = normalize_llm_result(row, key, model, result, created_from_cache=False)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(cache_path, record)
    return record


def call_chat_completion_with_retry(api_key: str, model: str, prompt: str) -> dict[str, Any]:
    """Call the model with simple retry and a local fallback marker."""
    errors = []
    for attempt in range(3):
        try:
            return call_chat_completion(api_key, model, prompt)
        except (requests.RequestException, TimeoutError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
            time.sleep(1.5 * (attempt + 1))
    return {"_request_failed": True, "_error": " ; ".join(errors)[-500:]}


def fallback_record_for_failed_request(row: dict[str, str], key: str, model: str, error: str) -> dict[str, str]:
    """Preserve local comparable classification if the LLM request fails."""
    return {
        "product_pair_key": key,
        "anchor_ticker": row.get("anchor_ticker", ""),
        "anchor_revenue_source_name": row.get("anchor_revenue_source_name", ""),
        "anchor_product_name": row.get("anchor_product_name", ""),
        "peer_ticker": row.get("peer_ticker", ""),
        "peer_product_name": row.get("peer_product_name", ""),
        "source_product_similarity_score": row.get("product_similarity_score", ""),
        "source_comparison_type": row.get("comparison_type", ""),
        "source_review_status": row.get("review_status", ""),
        "reasoning_method": f"openai_request_failed_local_preserved:{model}",
        "model": model,
        "product_relationship_tier": row.get("product_relationship_tier", "broad_reference_or_review"),
        "reasoning_decision": row.get("reasoning_decision", "manual_review"),
        "reasoning_confidence": row.get("reasoning_confidence", "0.50"),
        "reasoning_summary": "LLM request failed; preserved local comparable classification.",
        "llm_rationale": "",
        "evidence_gaps": error,
        "created_from_cache": "false",
    }


def call_chat_completion(api_key: str, model: str, prompt: str) -> dict[str, Any]:
    """Call OpenAI Chat Completions JSON mode."""
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a strict product-comparability analyst. "
                    "Return only valid JSON. Be conservative: distinguish direct product peers from adjacent ecosystem references."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return json.loads(content)


def build_prompt(row: dict[str, str]) -> str:
    """Build concise product-pair reasoning prompt."""
    return json.dumps(
        {
            "task": "Classify product-to-product comparability.",
            "allowed_product_relationship_tier": sorted(VALID_TIERS),
            "allowed_reasoning_decision": sorted(VALID_DECISIONS),
            "anchor": {
                "ticker": row.get("anchor_ticker", ""),
                "company_name": row.get("anchor_company_name", ""),
                "revenue_source": row.get("anchor_revenue_source_name", ""),
                "product_name": row.get("anchor_product_name", ""),
                "product_description": row.get("anchor_product_description", "")[:900],
                "product_categories": row.get("anchor_product_categories", ""),
                "evidence": row.get("anchor_evidence_snippet", "")[:700],
            },
            "peer": {
                "ticker": row.get("peer_ticker", ""),
                "company_name": row.get("peer_company_name", ""),
                "product_name": row.get("peer_product_name", ""),
                "product_description": row.get("peer_product_description", "")[:900],
                "product_categories": row.get("peer_product_categories", ""),
                "evidence": row.get("peer_evidence_snippet", "")[:700],
                "source_url": row.get("peer_source_url", ""),
            },
            "current_pipeline_signals": {
                "similarity_score": row.get("product_similarity_score", ""),
                "comparison_type": row.get("comparison_type", ""),
                "review_status": row.get("review_status", ""),
                "shared_categories": row.get("shared_categories", ""),
                "shared_terms": row.get("shared_terms", ""),
                "match_reason": row.get("match_reason", ""),
            },
            "output_schema": {
                "product_relationship_tier": "one allowed tier",
                "reasoning_decision": "one allowed decision",
                "reasoning_confidence": "number from 0 to 1",
                "reasoning_summary": "one concise sentence",
                "llm_rationale": "2-4 concise bullets in one string",
                "evidence_gaps": "what evidence is missing, or empty string",
            },
        },
        ensure_ascii=True,
    )


def normalize_llm_result(
    row: dict[str, str],
    key: str,
    model: str,
    result: dict[str, Any],
    *,
    created_from_cache: bool,
) -> dict[str, str]:
    """Normalize and validate one LLM result."""
    tier = str(result.get("product_relationship_tier", "")).strip()
    decision = str(result.get("reasoning_decision", "")).strip()
    if tier not in VALID_TIERS:
        tier = "broad_reference_or_review"
    if decision not in VALID_DECISIONS:
        decision = "manual_review"
    confidence = clamp_float(result.get("reasoning_confidence", 0.5))
    return {
        "product_pair_key": key,
        "anchor_ticker": row.get("anchor_ticker", ""),
        "anchor_revenue_source_name": row.get("anchor_revenue_source_name", ""),
        "anchor_product_name": row.get("anchor_product_name", ""),
        "peer_ticker": row.get("peer_ticker", ""),
        "peer_product_name": row.get("peer_product_name", ""),
        "source_product_similarity_score": row.get("product_similarity_score", ""),
        "source_comparison_type": row.get("comparison_type", ""),
        "source_review_status": row.get("review_status", ""),
        "reasoning_method": f"openai_chat_completion:{model}",
        "model": model,
        "product_relationship_tier": tier,
        "reasoning_decision": decision,
        "reasoning_confidence": f"{confidence:.2f}",
        "reasoning_summary": compact(result.get("reasoning_summary", "")),
        "llm_rationale": compact(result.get("llm_rationale", "")),
        "evidence_gaps": compact(result.get("evidence_gaps", "")),
        "created_from_cache": str(created_from_cache).lower(),
    }


def product_pair_key(row: dict[str, str]) -> str:
    """Build stable key matching the product comparable layer."""
    parts = [
        row.get("anchor_ticker", ""),
        row.get("anchor_revenue_source_rank", ""),
        row.get("anchor_revenue_source_name", ""),
        row.get("anchor_product_name", ""),
        row.get("peer_ticker", ""),
        row.get("peer_product_name", ""),
        row.get("peer_source_url", ""),
    ]
    normalized = "|".join(normalize_text(part) for part in parts)
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


def clamp_float(value: Any) -> float:
    """Clamp numeric confidence to 0-1."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = 0.5
    return max(0.0, min(1.0, number))


def normalize_text(value: str) -> str:
    """Normalize text for keys."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).split())


def compact(value: Any) -> str:
    """Compact scalar/list text."""
    if isinstance(value, list):
        value = " | ".join(str(item) for item in value)
    return " ".join(str(value or "").split())


def load_rows(path: Path) -> list[dict[str, str]]:
    """Load CSV rows."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fieldnames} for row in rows])


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=120, help="Number of additional high-priority rows to reason when appending.")
    parser.add_argument("--subsector-code", default="", help="Optional anchor ICB subsector code to limit new LLM reasoning work.")
    parser.add_argument("--model", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace-existing", action="store_true", help="Replace the existing override file instead of appending to it.")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_llm_reasoning_overrides(
        args.limit,
        args.model,
        args.dry_run,
        append_existing=not args.replace_existing,
        subsector_code=args.subsector_code,
    )
    print(f"LLM reasoning overrides status: {payload['status']}")
    print(f"records: {payload.get('record_count', 0)} selected: {payload.get('selected_count', 0)}")
    print(f"existing: {payload.get('existing_record_count', 0)} new: {payload.get('new_record_count', 0)}")
    if payload.get("model"):
        print(f"model: {payload['model']}")


if __name__ == "__main__":
    main()
