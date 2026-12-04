"""Run OpenAI-backed filing/revenue reasoning for high-priority packets."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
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
CACHE_DIR = BASE_DIR / "data" / "processed" / "llm_reasoning_cache" / "revenue_packets"

SUBSECTORS = [
    {
        "code": "10102010",
        "label": "Semiconductors",
        "dir": SECTOR_DIR / "subsectors" / "10102010_semiconductors",
    },
    {
        "code": "10102015",
        "label": "Electronic Components",
        "dir": SECTOR_DIR / "subsectors" / "10102015_electronic_components",
    },
    {
        "code": "10102020",
        "label": "Production Technology Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102020_production_technology_equipment",
    },
    {
        "code": "10102030",
        "label": "Computer Hardware",
        "dir": SECTOR_DIR / "subsectors" / "10102030_computer_hardware",
    },
    {
        "code": "10102035",
        "label": "Electronic Office Equipment",
        "dir": SECTOR_DIR / "subsectors" / "10102035_electronic_office_equipment",
    },
]

CSV_FIELDS = [
    "packet_id",
    "packet_key",
    "subsector_code",
    "subsector_label",
    "ticker",
    "company_name",
    "priority",
    "model",
    "reasoning_method",
    "filing_reasoning_status",
    "reasoning_confidence",
    "reasoning_summary",
    "revenue_source_assessment",
    "product_mapping_assessment",
    "recommended_revenue_source_updates",
    "recommended_product_entity_updates",
    "manual_review_needed",
    "evidence_gaps",
    "recommended_next_action",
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

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def build_llm_revenue_reasoning_results(
    limit: int,
    priorities: set[str],
    model: str | None,
    dry_run: bool,
    *,
    append_existing: bool = True,
) -> dict[str, Any]:
    """Run LLM reasoning for selected revenue packets."""
    api_key = load_api_key()
    selected_model = model or load_openai_model("") or (choose_model(api_key) if api_key else "")
    combined_records = []
    exports = []

    for config in SUBSECTORS:
        output_path = config["dir"] / "outputs" / "llm_revenue_reasoning_results.json"
        existing = load_existing_records(output_path) if append_existing else []
        existing_keys = {record.get("packet_key", "") for record in existing}
        packets_payload = load_json(config["dir"] / "outputs" / "llm_revenue_reasoning_packets.json")
        selected = select_packets(
            packets_payload.get("packets", []),
            priorities=priorities,
            limit=limit,
            skip_keys=existing_keys,
        )
        if dry_run:
            selected = selected[: min(2, len(selected))]

        new_records = []

        def persist_progress(status: str) -> dict[str, Any]:
            records = dedupe_records(existing + new_records)
            payload = {
                "result_set_id": f"{config['code']}_{slugify(config['label'])}_llm_revenue_reasoning_results_v1",
                "status": status,
                "model": selected_model,
                "selected_count": len(selected),
                "existing_record_count": len(existing),
                "new_record_count": len(new_records),
                "record_count": len(records),
                "priorities": sorted(priorities),
                "dry_run": dry_run,
                "records": records,
            }
            write_json(output_path, payload)
            write_csv(config["dir"] / "outputs" / "llm_revenue_reasoning_results.csv", records, CSV_FIELDS)
            return payload

        if api_key and selected_model:
            for packet in selected:
                new_records.append(reason_packet(config, packet, api_key, selected_model))
                persist_progress("partial_generated")
                time.sleep(0.05)

        status = "generated" if api_key and selected_model else "missing_openai_api_key_or_model"
        payload = persist_progress(status)
        records = payload["records"]
        combined_records.extend(records)
        exports.append(
            {
                "subsector_code": config["code"],
                "subsector_label": config["label"],
                "selected_count": len(selected),
                "new_record_count": len(new_records),
                "record_count": len(records),
                "status": status,
            }
        )

    combined_payload = {
        "result_set_id": "technology_hardware_completed_subsectors_llm_revenue_reasoning_results_v1",
        "status": "generated",
        "model": selected_model,
        "exports": exports,
        "record_count": len(combined_records),
        "records": combined_records,
    }
    write_json(SECTOR_DIR / "outputs" / "completed_subsectors_llm_revenue_reasoning_results.json", combined_payload)
    write_csv(SECTOR_DIR / "outputs" / "completed_subsectors_llm_revenue_reasoning_results.csv", combined_records, CSV_FIELDS)
    return combined_payload


def select_packets(
    packets: list[dict[str, Any]],
    priorities: set[str],
    limit: int,
    skip_keys: set[str],
) -> list[dict[str, Any]]:
    """Select packets by priority and stable key."""
    selected = [
        packet
        for packet in packets
        if packet.get("priority") in priorities and packet_key(packet) not in skip_keys
    ]
    priority_rank = {"high": 1, "medium": 2, "low": 3}
    selected.sort(key=lambda item: (priority_rank.get(item.get("priority", ""), 9), item.get("ticker", "")))
    return selected[:limit]


def reason_packet(config: dict[str, Any], packet: dict[str, Any], api_key: str, model: str) -> dict[str, str]:
    """Reason one packet with cache."""
    key = packet_key(packet)
    cache_path = CACHE_DIR / f"{key}.json"
    if cache_path.exists():
        cached = load_json(cache_path)
        cached["created_from_cache"] = "true"
        return cached

    result = call_chat_completion(api_key, model, build_prompt(config, packet))
    record = normalize_result(config, packet, key, model, result, created_from_cache=False)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(cache_path, record)
    return record


def call_chat_completion(api_key: str, model: str, prompt: str) -> dict[str, Any]:
    """Call OpenAI Chat Completions JSON mode."""
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a conservative equity research data-quality analyst. "
                    "Use only the supplied packet. Return only valid JSON."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    last_error: Exception | None = None
    for attempt in range(6):
        try:
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=90,
            )
            if response.status_code in RETRYABLE_STATUS_CODES and attempt < 5:
                sleep_for = retry_after_seconds(response, attempt)
                time.sleep(sleep_for)
                continue
            response.raise_for_status()
            return json.loads(response.json()["choices"][0]["message"]["content"])
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            if attempt >= 5:
                raise
            time.sleep(min(90, 5 * (2**attempt)))
        except requests.HTTPError as exc:
            last_error = exc
            status_code = exc.response.status_code if exc.response is not None else 0
            if status_code not in RETRYABLE_STATUS_CODES or attempt >= 5:
                raise
            time.sleep(retry_after_seconds(exc.response, attempt))
    if last_error:
        raise last_error
    raise RuntimeError("OpenAI chat completion failed without a response.")


def retry_after_seconds(response: requests.Response, attempt: int) -> float:
    """Return conservative retry delay from header or exponential backoff."""
    retry_after = response.headers.get("Retry-After", "")
    try:
        return max(1.0, min(120.0, float(retry_after)))
    except ValueError:
        return min(90.0, 5.0 * (2**attempt))


def build_prompt(config: dict[str, Any], packet: dict[str, Any]) -> str:
    """Build concise filing/revenue reasoning prompt."""
    compact_packet = {
        "task": "Assess whether revenue sources and important products are well mapped for the company.",
        "subsector": {"code": config["code"], "label": config["label"]},
        "company": {
            "ticker": packet.get("ticker", ""),
            "company_name": packet.get("company_name", ""),
            "product_lane_label": packet.get("product_lane_label", ""),
            "subsector_fit_status": packet.get("subsector_fit_status", ""),
            "qa_flags": packet.get("qa_flags", []),
        },
        "top_revenue_sources": packet.get("top_revenue_sources", [])[:3],
        "manual_notes": packet.get("manual_notes", "")[:900],
        "manual_source_urls": packet.get("manual_source_urls", [])[:6],
        "evidence": packet.get("evidence", [])[:5],
        "questions": packet.get("questions", [])[:6],
        "output_schema": {
            "filing_reasoning_status": "confirmed | needs_update | insufficient_evidence",
            "reasoning_confidence": "number from 0 to 1",
            "reasoning_summary": "one concise sentence",
            "revenue_source_assessment": "concise assessment of top revenue source mapping",
            "product_mapping_assessment": "concise assessment of important product mapping",
            "recommended_revenue_source_updates": "short string; empty if none",
            "recommended_product_entity_updates": "short string; empty if none",
            "manual_review_needed": "true or false",
            "evidence_gaps": "short string; empty if none",
            "recommended_next_action": "short action",
        },
    }
    return json.dumps(compact_packet, ensure_ascii=True)


def normalize_result(
    config: dict[str, Any],
    packet: dict[str, Any],
    key: str,
    model: str,
    result: dict[str, Any],
    *,
    created_from_cache: bool,
) -> dict[str, str]:
    """Normalize one LLM result."""
    status = str(result.get("filing_reasoning_status", "")).strip()
    if status not in {"confirmed", "needs_update", "insufficient_evidence"}:
        status = "insufficient_evidence"
    return {
        "packet_id": packet.get("packet_id", ""),
        "packet_key": key,
        "subsector_code": config["code"],
        "subsector_label": config["label"],
        "ticker": packet.get("ticker", ""),
        "company_name": packet.get("company_name", ""),
        "priority": packet.get("priority", ""),
        "model": model,
        "reasoning_method": f"openai_chat_completion:{model}",
        "filing_reasoning_status": status,
        "reasoning_confidence": f"{clamp_float(result.get('reasoning_confidence', 0.5)):.2f}",
        "reasoning_summary": compact(result.get("reasoning_summary", "")),
        "revenue_source_assessment": compact(result.get("revenue_source_assessment", "")),
        "product_mapping_assessment": compact(result.get("product_mapping_assessment", "")),
        "recommended_revenue_source_updates": compact(result.get("recommended_revenue_source_updates", "")),
        "recommended_product_entity_updates": compact(result.get("recommended_product_entity_updates", "")),
        "manual_review_needed": str(bool(result.get("manual_review_needed", False))).lower(),
        "evidence_gaps": compact(result.get("evidence_gaps", "")),
        "recommended_next_action": compact(result.get("recommended_next_action", "")),
        "created_from_cache": str(created_from_cache).lower(),
    }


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


def load_existing_records(path: Path) -> list[dict[str, str]]:
    """Load existing result records."""
    if not path.exists():
        return []
    payload = load_json(path)
    return [
        {field: str(record.get(field, "") or "") for field in CSV_FIELDS}
        for record in payload.get("records", [])
        if record.get("packet_key")
    ]


def dedupe_records(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Deduplicate by packet key, keeping latest record."""
    by_key: dict[str, dict[str, str]] = {}
    order = []
    for record in records:
        key = record.get("packet_key", "")
        if not key:
            continue
        if key not in by_key:
            order.append(key)
        by_key[key] = record
    return [by_key[key] for key in order]


def packet_key(packet: dict[str, Any]) -> str:
    """Build stable packet key."""
    raw = "|".join(
        [
            str(packet.get("packet_id", "")),
            str(packet.get("ticker", "")),
            str(packet.get("company_name", "")),
            json.dumps(packet.get("top_revenue_sources", []), sort_keys=True),
        ]
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def clamp_float(value: Any) -> float:
    """Clamp numeric confidence."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = 0.5
    return max(0.0, min(1.0, number))


def compact(value: Any) -> str:
    """Compact scalar/list text."""
    if isinstance(value, list):
        value = " | ".join(str(item) for item in value)
    return " ".join(str(value or "").split())


def slugify(value: str) -> str:
    """Slugify a label."""
    return "_".join(str(value).lower().replace("&", "and").split())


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
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--priorities", default="high", help="Comma-separated packet priorities to execute.")
    parser.add_argument("--model", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace-existing", action="store_true")
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    priorities = {item.strip() for item in args.priorities.split(",") if item.strip()}
    payload = build_llm_revenue_reasoning_results(
        limit=args.limit,
        priorities=priorities,
        model=args.model,
        dry_run=args.dry_run,
        append_existing=not args.replace_existing,
    )
    print("LLM revenue reasoning results written.")
    print(f"records: {payload['record_count']} model: {payload.get('model', '')}")
    for item in payload["exports"]:
        print(f"{item['subsector_code']} {item['subsector_label']}: {item['status']} new={item['new_record_count']} total={item['record_count']}")


if __name__ == "__main__":
    main()
