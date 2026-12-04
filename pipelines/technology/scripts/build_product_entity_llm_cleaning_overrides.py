"""Run OpenAI-backed cleaning for high-risk product entity candidates."""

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
CACHE_DIR = BASE_DIR / "data" / "processed" / "llm_reasoning_cache" / "product_entities"

INPUT_CSV = SECTOR_DIR / "outputs" / "completed_subsectors_product_entity_layer.csv"
OUTPUT_JSON = SECTOR_DIR / "outputs" / "product_entity_llm_cleaning_overrides.json"
OUTPUT_CSV = SECTOR_DIR / "outputs" / "product_entity_llm_cleaning_overrides.csv"

CSV_FIELDS = [
    "product_entity_key",
    "ticker",
    "company_name",
    "parent_product_name",
    "entity_name",
    "source_entity_granularity",
    "source_entity_source_type",
    "source_entity_cleaning_class",
    "source_entity_cleaning_decision",
    "entity_cleaning_method",
    "model",
    "cleaned_entity_name",
    "entity_cleaning_class",
    "entity_cleaning_decision",
    "entity_cleaning_confidence",
    "entity_cleaning_reason",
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

VALID_CLASSES = {
    "real_product_or_sku",
    "product_family",
    "platform_or_software",
    "technology_spec_or_feature",
    "marketing_or_page_title",
    "business_line_or_segment",
    "reject_noise_or_manual_review",
}

VALID_DECISIONS = {
    "keep",
    "keep_rename",
    "keep_as_family",
    "hide_from_final_summary",
    "reject_or_review",
}

TECH_SPEC_NAMES = {
    "av1",
    "csi 2",
    "int8",
    "fp8",
    "mipi",
    "nvfp4",
    "ddr3",
    "ddr4",
    "ddr5",
    "lpddr4",
    "lpddr5",
    "rldram3",
}


def build_entity_cleaning_overrides(
    limit: int,
    model: str | None,
    dry_run: bool,
    *,
    append_existing: bool = True,
    subsector_code: str = "",
) -> dict[str, Any]:
    """Build LLM cleaning overrides for high-risk product entities."""
    api_key = load_api_key()
    rows = load_rows(INPUT_CSV)
    if subsector_code:
        rows = [row for row in rows if row.get("subsector_code") == subsector_code]
    existing_records = load_existing_records() if append_existing else []
    existing_keys = {
        key
        for record in existing_records
        for key in (record.get("product_entity_key", ""), semantic_entity_key(record))
        if key
    }
    selected = select_high_priority_rows(rows, limit=limit, skip_keys=existing_keys)

    if not api_key:
        if append_existing and existing_records:
            payload = {
                "override_id": "technology_hardware_product_entity_llm_cleaning_overrides_v1",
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
            "override_id": "technology_hardware_product_entity_llm_cleaning_overrides_v1",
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
            "override_id": "technology_hardware_product_entity_llm_cleaning_overrides_v1",
            "status": "no_supported_model_found",
            "selected_count": len(selected),
            "subsector_code": subsector_code,
            "records": existing_records,
            "notes": "The API key worked enough to query models, but no preferred model was available.",
        }
        write_json(OUTPUT_JSON, payload)
        write_csv(OUTPUT_CSV, existing_records, CSV_FIELDS)
        return payload

    new_records = []
    if dry_run:
        selected = selected[: min(5, len(selected))]

    for index, row in enumerate(selected, start=1):
        record = reason_row(row, api_key, selected_model)
        new_records.append(record)
        if index % 25 == 0:
            print(f"LLM cleaned {index}/{len(selected)} product entities.", flush=True)
            partial_records = dedupe_records(existing_records + new_records)
            partial_payload = {
                "override_id": "technology_hardware_product_entity_llm_cleaning_overrides_v1",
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
        time.sleep(0.03)

    records = dedupe_records(existing_records + new_records)
    payload = {
        "override_id": "technology_hardware_product_entity_llm_cleaning_overrides_v1",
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
    """Select rows where LLM cleaning is most likely to improve final summaries."""
    skip_keys = skip_keys or set()
    candidates = [
        row
        for row in rows
        if row.get("product_entity_key")
        and row.get("product_entity_key") not in skip_keys
        and semantic_entity_key(row) not in skip_keys
        and needs_llm_cleaning(row)
    ]
    candidates.sort(key=priority_key)

    output = []
    per_ticker_count: dict[str, int] = {}
    for row in candidates:
        ticker = row.get("ticker", "")
        if per_ticker_count.get(ticker, 0) >= 8 and len(output) < int(limit * 0.75):
            continue
        output.append(row)
        per_ticker_count[ticker] = per_ticker_count.get(ticker, 0) + 1
        if len(output) >= limit:
            break
    return output


def needs_llm_cleaning(row: dict[str, str]) -> bool:
    """Return whether a row should receive LLM cleaning."""
    name = row.get("entity_name", "")
    normalized = normalize_text(name)
    decision = row.get("entity_cleaning_decision", "")
    source = row.get("entity_source_type", "")
    granularity = row.get("entity_granularity", "")
    if decision in {"hide_from_final_summary", "reject_or_review"}:
        return True
    if source in {"official_company_product_page", "text_extracted_product_entity"}:
        return True
    if granularity in {"model_or_sku", "named_product_or_platform"}:
        return True
    if len(normalized.split()) >= 5:
        return True
    return False


def priority_key(row: dict[str, str]) -> tuple[int, int, float, str, str]:
    """Sort by cleaning risk and usefulness."""
    name = row.get("entity_name", "")
    normalized = normalize_text(name)
    decision = row.get("entity_cleaning_decision", "")
    source = row.get("entity_source_type", "")
    granularity = row.get("entity_granularity", "")
    confidence = float(row.get("confidence") or 0)

    if decision in {"hide_from_final_summary", "reject_or_review"}:
        risk_rank = 0
    elif normalized in TECH_SPEC_NAMES or re.match(r"^\d", name):
        risk_rank = 1
    elif len(normalized.split()) >= 6 or "," in name:
        risk_rank = 2
    elif source in {"official_company_product_page", "text_extracted_product_entity"} and granularity == "model_or_sku":
        risk_rank = 3
    elif source in {"official_company_product_page", "text_extracted_product_entity"}:
        risk_rank = 4
    else:
        risk_rank = 5
    specificity_rank = {"model_or_sku": 0, "named_product_or_platform": 1, "product_family": 2}.get(granularity, 3)
    return (risk_rank, specificity_rank, -confidence, row.get("ticker", ""), name)


def reason_row(row: dict[str, str], api_key: str, model: str) -> dict[str, str]:
    """Reason one product entity with cache."""
    key = row.get("product_entity_key") or product_entity_key(row)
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
    """Preserve local cleaner output if the LLM request fails."""
    return {
        "product_entity_key": key,
        "ticker": row.get("ticker", ""),
        "company_name": row.get("company_name", ""),
        "parent_product_name": row.get("parent_product_name", ""),
        "entity_name": row.get("entity_name", ""),
        "source_entity_granularity": row.get("entity_granularity", ""),
        "source_entity_source_type": row.get("entity_source_type", ""),
        "source_entity_cleaning_class": row.get("entity_cleaning_class", ""),
        "source_entity_cleaning_decision": row.get("entity_cleaning_decision", ""),
        "entity_cleaning_method": f"openai_request_failed_local_preserved:{model}",
        "model": model,
        "cleaned_entity_name": row.get("cleaned_entity_name", "") or row.get("entity_name", ""),
        "entity_cleaning_class": row.get("entity_cleaning_class", "reject_noise_or_manual_review"),
        "entity_cleaning_decision": row.get("entity_cleaning_decision", "reject_or_review"),
        "entity_cleaning_confidence": row.get("entity_cleaning_confidence", "0.50"),
        "entity_cleaning_reason": "LLM request failed; preserved local structured cleaner decision.",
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
                    "You are a strict product-entity data cleaner. "
                    "Return only valid JSON. Be conservative: keep real company products, platforms, software, and product families; hide specs, marketing titles, and page navigation noise."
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
    """Build concise product entity cleaning prompt."""
    return json.dumps(
        {
            "task": "Clean and classify one extracted product entity for a technology-company product database.",
            "allowed_entity_cleaning_class": sorted(VALID_CLASSES),
            "allowed_entity_cleaning_decision": sorted(VALID_DECISIONS),
            "decision_guidance": {
                "keep": "real named product, SKU/model, product platform, or clearly sellable software/platform",
                "keep_rename": "real product but candidate text should be shortened/normalized",
                "keep_as_family": "valid product family/category, not an exact SKU",
                "hide_from_final_summary": "technology spec, feature, standard, customer use case, business segment, or too broad for product-name summary",
                "reject_or_review": "marketing/page title/navigation/noise or uncertain extraction",
            },
            "company": {
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "subsector": row.get("subsector_label", ""),
            },
            "candidate": {
                "entity_name": row.get("entity_name", ""),
                "entity_description": row.get("entity_description", "")[:700],
                "source_url": row.get("source_url", ""),
                "source_type": row.get("entity_source_type", ""),
                "current_granularity": row.get("entity_granularity", ""),
                "current_local_class": row.get("entity_cleaning_class", ""),
                "current_local_decision": row.get("entity_cleaning_decision", ""),
                "parent_product_name": row.get("parent_product_name", ""),
                "parent_product_description": row.get("parent_product_description", "")[:500],
                "evidence_snippet": row.get("evidence_snippet", "")[:700],
            },
            "output_schema": {
                "cleaned_entity_name": "short final product/entity name, or original if already clean",
                "entity_cleaning_class": "one allowed class",
                "entity_cleaning_decision": "one allowed decision",
                "entity_cleaning_confidence": "number from 0 to 1",
                "entity_cleaning_reason": "one concise sentence",
                "llm_rationale": "1-3 concise bullets in one string",
                "evidence_gaps": "what is missing, or empty string",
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
    """Normalize and validate one LLM entity cleaning result."""
    entity_class = str(result.get("entity_cleaning_class", "")).strip()
    decision = str(result.get("entity_cleaning_decision", "")).strip()
    if entity_class not in VALID_CLASSES:
        entity_class = "reject_noise_or_manual_review"
    if decision not in VALID_DECISIONS:
        decision = "reject_or_review"
    confidence = clamp_float(result.get("entity_cleaning_confidence", 0.5))
    cleaned_name = compact(result.get("cleaned_entity_name", "")) or row.get("entity_name", "")
    return {
        "product_entity_key": key,
        "ticker": row.get("ticker", ""),
        "company_name": row.get("company_name", ""),
        "parent_product_name": row.get("parent_product_name", ""),
        "entity_name": row.get("entity_name", ""),
        "source_entity_granularity": row.get("entity_granularity", ""),
        "source_entity_source_type": row.get("entity_source_type", ""),
        "source_entity_cleaning_class": row.get("entity_cleaning_class", ""),
        "source_entity_cleaning_decision": row.get("entity_cleaning_decision", ""),
        "entity_cleaning_method": f"openai_chat_completion:{model}",
        "model": model,
        "cleaned_entity_name": cleaned_name,
        "entity_cleaning_class": entity_class,
        "entity_cleaning_decision": decision,
        "entity_cleaning_confidence": f"{confidence:.2f}",
        "entity_cleaning_reason": compact(result.get("entity_cleaning_reason", "")),
        "llm_rationale": compact(result.get("llm_rationale", "")),
        "evidence_gaps": compact(result.get("evidence_gaps", "")),
        "created_from_cache": str(created_from_cache).lower(),
    }


def load_existing_records() -> list[dict[str, str]]:
    """Load existing LLM override records so later batches can extend them."""
    if not OUTPUT_JSON.exists():
        return []
    payload = load_json(OUTPUT_JSON)
    records = payload.get("records", [])
    return [
        {field: str(record.get(field, "") or "") for field in CSV_FIELDS}
        for record in records
        if record.get("product_entity_key")
    ]


def dedupe_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep one override per product entity, preferring newer records."""
    by_key: dict[str, dict[str, str]] = {}
    order = []
    for record in records:
        key = record.get("product_entity_key", "")
        if not key:
            continue
        if key not in by_key:
            order.append(key)
        by_key[key] = record
    return [by_key[key] for key in order]


def product_entity_key(row: dict[str, str]) -> str:
    """Fallback key for old source rows."""
    parts = [
        row.get("ticker", ""),
        row.get("entity_name", ""),
        row.get("parent_product_name", ""),
        row.get("source_url", ""),
    ]
    return hashlib.sha1("|".join(normalize_text(part) for part in parts).encode("utf-8")).hexdigest()[:12]


def semantic_entity_key(row: dict[str, str]) -> str:
    """Build a reusable key for the same company/entity across parent products."""
    ticker = normalize_text(row.get("ticker", ""))
    entity_name = normalize_text(row.get("entity_name", ""))
    if not ticker or not entity_name:
        return ""
    return f"semantic:{ticker}:{entity_name}"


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
    parser.add_argument("--limit", type=int, default=300, help="Number of additional high-priority entity rows to clean when appending.")
    parser.add_argument("--subsector-code", default="", help="Optional ICB subsector code to limit new LLM cleaning work.")
    parser.add_argument("--model", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace-existing", action="store_true", help="Replace the existing override file instead of appending to it.")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    payload = build_entity_cleaning_overrides(
        args.limit,
        args.model,
        args.dry_run,
        append_existing=not args.replace_existing,
        subsector_code=args.subsector_code,
    )
    print(f"Entity cleaning overrides status: {payload['status']}")
    print(f"records: {payload.get('record_count', 0)} selected: {payload.get('selected_count', 0)}")
    print(f"existing: {payload.get('existing_record_count', 0)} new: {payload.get('new_record_count', 0)}")
    if payload.get("model"):
        print(f"model: {payload['model']}")


if __name__ == "__main__":
    main()
