from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import time
from typing import Any

import pandas as pd
import requests

from .revenue_lane_llm import lane_is_source_eligible, load_openai_settings


PROMPT_VERSION = "verified_product_revenue_lane_second_pass_v1"
MAPPING_COLUMNS = [
    "mapped_revenue_lane_rank",
    "mapped_revenue_lane_name",
    "lane_revenue_raw",
    "lane_percent_raw",
    "lane_extraction_method",
    "lane_source_confidence",
    "lane_evidence_paths",
    "mapping_score",
    "mapping_method",
    "mapping_confidence_label",
    "automation_decision",
    "human_review_required",
    "review_reason",
]


def _cache_path(cache_dir: Path, row: dict[str, Any], model: str) -> Path:
    payload = "|".join(
        [
            PROMPT_VERSION,
            model,
            str(row.get("verified_product_id", "")),
            str(row.get("product_name", "")),
            str(row.get("mapped_revenue_lane_rank", "")),
            str(row.get("mapped_revenue_lane_name", "")),
            str(row.get("product_description", "")),
            str(row.get("candidate_lanes_json", "")),
        ]
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]
    return cache_dir / f"{row.get('verified_product_id', 'unknown')}_{digest}.json"


def _candidate_rows(product_mappings: pd.DataFrame, revenue_lanes: pd.DataFrame) -> list[dict[str, Any]]:
    lanes_by_ticker = {
        ticker: [
            {
                "lane_rank": int(item.get("lane_rank", 0)),
                "lane_name": item.get("lane_name", ""),
                "reported_products": str(item.get("lane_products", ""))[:1000],
                "reported_product_descriptions": str(item.get("lane_product_descriptions", ""))[:1400],
            }
            for item in group.sort_values("lane_rank").to_dict("records")
        ]
        for ticker, group in revenue_lanes.groupby("ticker", sort=True)
    }
    candidates = []
    for row in product_mappings.to_dict("records"):
        if row.get("mapping_method") not in {
            "llm_revenue_lane_classifier_with_official_evidence",
            "official_existing_revenue_source",
        }:
            continue
        lanes = lanes_by_ticker.get(str(row.get("ticker", "")), [])
        if not lanes:
            continue
        candidates.append({**row, "candidate_lanes_json": json.dumps(lanes, ensure_ascii=True)})
    return candidates


def _prompt(batch: list[dict[str, Any]]) -> str:
    rows = []
    for row in batch:
        rows.append(
            {
                "verified_product_id": row.get("verified_product_id", ""),
                "ticker": row.get("ticker", ""),
                "product_name": row.get("product_name", ""),
                "product_family": row.get("product_family", ""),
                "product_description": str(row.get("product_description", ""))[:1800],
                "official_evidence_quote": str(row.get("product_evidence_quote", ""))[:1800],
                "proposed_lane_rank": int(float(row.get("mapped_revenue_lane_rank"))),
                "proposed_lane_name": row.get("mapped_revenue_lane_name", ""),
                "all_candidate_lanes": json.loads(row.get("candidate_lanes_json", "[]")),
            }
        )
    return (
        "Independently verify each proposed product-to-revenue-lane mapping. This is a second-pass audit, not a new classification. "
        "Confirm only when the supplied official product evidence supports the proposed lane better than the alternatives. "
        "Reject when another supplied lane is better. Use insufficient when the disclosed lanes are geography/customer based or the evidence cannot decide. "
        "Do not create products, lanes, revenue amounts, or shares. Return JSON with key 'results'. Each result must contain "
        "verified_product_id, decision (confirm, reject, or insufficient), confidence (0 to 1), evidence_supported (boolean), and reason.\n\n"
        + json.dumps(rows, ensure_ascii=True)
    )


def _call(api_key: str, model: str, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a conservative independent audit judge for product-to-revenue taxonomy mappings. Return valid JSON only.",
                },
                {"role": "user", "content": _prompt(batch)},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        },
        timeout=120,
    )
    response.raise_for_status()
    parsed = json.loads(response.json()["choices"][0]["message"]["content"])
    results = parsed.get("results", [])
    if not isinstance(results, list):
        raise ValueError("Verifier result does not contain a results list")
    return results


def _call_with_retry(api_key: str, model: str, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    errors = []
    for attempt in range(3):
        try:
            return _call(api_key, model, batch)
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
            time.sleep(1.5 * (attempt + 1))
    return [
        {
            "verified_product_id": row.get("verified_product_id", ""),
            "decision": "insufficient",
            "confidence": 0,
            "evidence_supported": False,
            "reason": "Verifier request failed: " + " ; ".join(errors)[-400:],
        }
        for row in batch
    ]


def verify_revenue_lane_llm_promotions(
    classifier_mappings: pd.DataFrame,
    pre_llm_mappings: pd.DataFrame,
    revenue_lanes: pd.DataFrame,
    cache_dir: Path,
    *,
    batch_size: int = 8,
    workers: int = 4,
    cache_only: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    api_key, model = load_openai_settings()
    if not api_key and not cache_only:
        return classifier_mappings.copy(), pd.DataFrame(), {
            "status": "missing_openai_api_key",
            "verified_promotions": 0,
        }
    candidates = _candidate_rows(classifier_mappings, revenue_lanes)
    cache_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for row in candidates:
        path = _cache_path(cache_dir, row, model)
        if path.exists():
            cached = json.loads(path.read_text(encoding="utf-8"))
            if "request failed" in str(cached.get("reason", "")).lower():
                pending.append(row)
                continue
            cached["created_from_cache"] = True
            results.append(cached)
        else:
            pending.append(row)
    batches = [] if cache_only else [pending[index : index + max(1, batch_size)] for index in range(0, len(pending), max(1, batch_size))]
    with ThreadPoolExecutor(max_workers=max(1, min(workers, 6))) as executor:
        futures = {executor.submit(_call_with_retry, api_key, model, batch): batch for batch in batches}
        completed = 0
        for future in as_completed(futures):
            batch = futures[future]
            raw_by_id = {str(item.get("verified_product_id", "")): item for item in future.result()}
            for row in batch:
                raw = raw_by_id.get(str(row.get("verified_product_id", "")), {})
                decision = str(raw.get("decision", "insufficient")).lower()
                if decision not in {"confirm", "reject", "insufficient"}:
                    decision = "insufficient"
                normalized = {
                    "verified_product_id": row.get("verified_product_id", ""),
                    "ticker": row.get("ticker", ""),
                    "product_name": row.get("product_name", ""),
                    "proposed_lane_rank": row.get("mapped_revenue_lane_rank", ""),
                    "proposed_lane_name": row.get("mapped_revenue_lane_name", ""),
                    "decision": decision,
                    "confidence": max(0.0, min(1.0, float(raw.get("confidence") or 0.0))),
                    "evidence_supported": bool(raw.get("evidence_supported", False)),
                    "reason": str(raw.get("reason", ""))[:700],
                    "model": model,
                    "prompt_version": PROMPT_VERSION,
                    "created_from_cache": False,
                }
                _cache_path(cache_dir, row, model).write_text(
                    json.dumps(normalized, indent=2, ensure_ascii=True), encoding="utf-8"
                )
                results.append(normalized)
            completed += len(batch)
            if completed % 80 < len(batch) or completed == len(pending):
                print(f"LLM revenue-lane verified {completed}/{len(pending)} uncached mappings.", flush=True)

    result_by_id = {row["verified_product_id"]: row for row in results}
    pre_by_id = pre_llm_mappings.set_index("verified_product_id").to_dict("index")
    lanes_by_ticker_rank = {
        (str(row.get("ticker", "")), int(row.get("lane_rank", 0))): row
        for row in revenue_lanes.to_dict("records")
    }
    final = classifier_mappings.copy()
    for column in MAPPING_COLUMNS:
        if column in final:
            final[column] = final[column].astype(object)
    verifier_columns = {
        "llm_verifier_decision": [],
        "llm_verifier_confidence": [],
        "llm_verifier_evidence_supported": [],
        "llm_verifier_reason": [],
        "llm_verifier_model": [],
        "llm_verifier_prompt_version": [],
        "llm_dual_pass_guard_status": [],
    }
    provisional = 0
    confirmed = 0
    demoted = 0
    known_count = 0
    known_confirmed = 0
    for index, row in final.iterrows():
        result = result_by_id.get(str(row.get("verified_product_id", "")), {})
        exact_known = row.get("mapping_method") == "official_existing_revenue_source"
        llm_promoted = row.get("mapping_method") == "llm_revenue_lane_classifier_with_official_evidence"
        if llm_promoted:
            provisional += 1
        if exact_known:
            known_count += 1
        mapped_rank = pd.to_numeric(pd.Series([row.get("mapped_revenue_lane_rank")]), errors="coerce").iloc[0]
        mapped_lane = (
            lanes_by_ticker_rank.get((str(row.get("ticker", "")), int(mapped_rank)))
            if pd.notna(mapped_rank)
            else None
        )
        lane_source_pass = bool(mapped_lane) and lane_is_source_eligible(mapped_lane)
        passes = (
            result.get("decision") == "confirm"
            and bool(result.get("evidence_supported", False))
            and float(result.get("confidence") or 0.0) >= 0.85
            and (exact_known or lane_source_pass)
        )
        if exact_known and passes:
            known_confirmed += 1
        if llm_promoted and passes:
            confirmed += 1
            final.at[index, "automation_decision"] = "auto_accepted_llm_dual_pass_guarded"
            final.at[index, "review_reason"] = "Independent classifier and verifier both passed the closed-set official-evidence guards."
            guard_status = "pass_confirmed"
        elif llm_promoted:
            demoted += 1
            original = pre_by_id.get(str(row.get("verified_product_id", "")), {})
            for column in MAPPING_COLUMNS:
                final.at[index, column] = original.get(column, "")
            final.at[index, "human_review_required"] = "yes" if original.get("human_review_required") == "yes" else "no"
            final.at[index, "review_reason"] = (
                "The proposed lane is heuristic or low-confidence and cannot be auto-promoted."
                if not lane_source_pass
                else "First-pass LLM mapping was not confirmed by the independent verifier; no numeric mapping was promoted."
            )
            guard_status = "fail_unverified_lane_source" if not lane_source_pass else "fail_demoted"
        elif exact_known:
            guard_status = "official_mapping_preserved_verifier_pass" if passes else "official_mapping_preserved_verifier_disagreed"
        else:
            guard_status = "not_applicable"

        verifier_columns["llm_verifier_decision"].append(result.get("decision", ""))
        verifier_columns["llm_verifier_confidence"].append(result.get("confidence", ""))
        verifier_columns["llm_verifier_evidence_supported"].append("yes" if result.get("evidence_supported") else "no" if result else "")
        verifier_columns["llm_verifier_reason"].append(result.get("reason", ""))
        verifier_columns["llm_verifier_model"].append(result.get("model", ""))
        verifier_columns["llm_verifier_prompt_version"].append(result.get("prompt_version", ""))
        verifier_columns["llm_dual_pass_guard_status"].append(guard_status)
    for column, values in verifier_columns.items():
        final[column] = values
    summary = {
        "status": "generated",
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "candidate_count": len(candidates),
        "cached_count": len(results) if cache_only else len(results) - len(pending),
        "uncached_count": len(pending),
        "cache_only": cache_only,
        "pending_llm_count": len(pending) if cache_only else 0,
        "provisional_llm_promotions": provisional,
        "verified_promotions": confirmed,
        "demoted_promotions": demoted,
        "known_official_mapping_count": known_count,
        "known_official_mapping_verifier_confirmed": known_confirmed,
        "known_official_mapping_verifier_confirmation_rate": round(known_confirmed / known_count, 4) if known_count else None,
        "important_guard": "A new LLM mapping is numeric-eligible only when independent classifier and verifier both pass at >=0.85 confidence.",
    }
    return final, pd.DataFrame(results), summary
