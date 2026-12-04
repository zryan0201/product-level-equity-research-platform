from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any

import pandas as pd
import requests


PROMPT_VERSION = "verified_product_to_reported_revenue_lane_v1"


def lane_is_source_eligible(lane: dict[str, Any] | pd.Series) -> bool:
    """Require a traceable reported lane before an LLM mapping can be auto-promoted."""
    confidence = str(lane.get("lane_source_confidence", "")).strip().lower()
    method = str(lane.get("lane_extraction_method", "")).strip().lower()
    return confidence not in {"", "low"} and "heuristic" not in method and "fallback" not in method


def _clean_config(value: str) -> str:
    cleaned = str(value or "").strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def _read_env(path: Path, key: str) -> str:
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        if name.strip() == key:
            return _clean_config(value)
    return ""


def load_openai_settings() -> tuple[str, str]:
    project_root = Path(__file__).resolve().parents[3]
    key = _clean_config(os.getenv("OPENAI_API_KEY", "")) or _read_env(project_root / ".env", "OPENAI_API_KEY")
    if not key and (Path.home() / ".openai_api_key").exists():
        key = _clean_config((Path.home() / ".openai_api_key").read_text(encoding="utf-8"))
    model = _clean_config(os.getenv("OPENAI_MODEL", "")) or _read_env(project_root / ".env", "OPENAI_MODEL")
    return key, model or "gpt-4.1-mini"


def _cache_path(cache_dir: Path, row: dict[str, Any], model: str) -> Path:
    payload = "|".join(
        [
            PROMPT_VERSION,
            model,
            str(row.get("verified_product_id", "")),
            str(row.get("product_name", "")),
            str(row.get("product_description", "")),
            str(row.get("candidate_revenue_lanes_json", "")),
        ]
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]
    return cache_dir / f"{row.get('verified_product_id', 'unknown')}_{digest}.json"


def _build_candidates(product_mappings: pd.DataFrame, revenue_lanes: pd.DataFrame) -> list[dict[str, Any]]:
    lanes_by_ticker = {
        ticker: group.sort_values("lane_rank").to_dict("records")
        for ticker, group in revenue_lanes.groupby("ticker", sort=True)
    }
    candidates = []
    for row in product_mappings.to_dict("records"):
        lanes = lanes_by_ticker.get(str(row.get("ticker", "")), [])
        if not lanes:
            continue
        lane_payload = [
            {
                "lane_rank": int(lane.get("lane_rank", 0)),
                "lane_name": lane.get("lane_name", ""),
                "reported_products": str(lane.get("lane_products", ""))[:1200],
                "reported_product_descriptions": str(lane.get("lane_product_descriptions", ""))[:1600],
            }
            for lane in lanes
        ]
        candidates.append(
            {
                **row,
                "candidate_revenue_lanes_json": json.dumps(lane_payload, ensure_ascii=True),
                "allowed_lane_ranks": {item["lane_rank"] for item in lane_payload},
            }
        )
    return candidates


def _prompt(batch: list[dict[str, Any]]) -> str:
    payload = []
    for row in batch:
        payload.append(
            {
                "verified_product_id": row.get("verified_product_id", ""),
                "ticker": row.get("ticker", ""),
                "company_name": row.get("company_name", ""),
                "product_name": row.get("product_name", ""),
                "product_family": row.get("product_family", ""),
                "product_description": str(row.get("product_description", ""))[:1800],
                "official_evidence_quote": str(row.get("product_evidence_quote", ""))[:1800],
                "candidate_revenue_lanes": json.loads(row.get("candidate_revenue_lanes_json", "[]")),
            }
        )
    return (
        "Map each verified company product to exactly one of that same company's reported revenue lanes, or to null. "
        "Use the supplied official product evidence, reported lane names, and reported lane product descriptions. "
        "Do not invent a lane, a product, a revenue amount, or a revenue share. Choose null when the evidence is insufficient "
        "or when more than one lane is equally plausible. Confidence must reflect evidence quality, not familiarity with the company. "
        "Return JSON with key 'results'. Each result must contain verified_product_id, lane_rank (integer or null), "
        "confidence (0 to 1), evidence_supported (boolean), and reason (one sentence).\n\n"
        + json.dumps(payload, ensure_ascii=True)
    )


def _call_batch(api_key: str, model: str, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a conservative public-company revenue taxonomy classifier. "
                        "Classify only from supplied evidence and return valid JSON."
                    ),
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
        raise ValueError("LLM result does not contain a results list")
    return results


def _call_with_retry(api_key: str, model: str, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    errors = []
    for attempt in range(3):
        try:
            return _call_batch(api_key, model, batch)
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
            time.sleep(1.5 * (attempt + 1))
    return [
        {
            "verified_product_id": row.get("verified_product_id", ""),
            "lane_rank": None,
            "confidence": 0,
            "evidence_supported": False,
            "reason": "LLM request failed: " + " ; ".join(errors)[-400:],
        }
        for row in batch
    ]


def run_revenue_lane_llm_mapping(
    product_mappings: pd.DataFrame,
    revenue_lanes: pd.DataFrame,
    cache_dir: Path,
    *,
    batch_size: int = 8,
    workers: int = 4,
    limit: int = 0,
    cache_only: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    api_key, model = load_openai_settings()
    if not api_key and not cache_only:
        return product_mappings.copy(), {
            "status": "missing_openai_api_key",
            "model": model,
            "prompt_version": PROMPT_VERSION,
            "rows_updated": 0,
        }

    cache_dir.mkdir(parents=True, exist_ok=True)
    candidates = _build_candidates(product_mappings, revenue_lanes)
    if limit > 0:
        candidates = candidates[:limit]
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
                lane_rank = raw.get("lane_rank")
                try:
                    lane_rank = int(lane_rank) if lane_rank is not None else None
                except (TypeError, ValueError):
                    lane_rank = None
                confidence = max(0.0, min(1.0, float(raw.get("confidence") or 0.0)))
                normalized = {
                    "verified_product_id": row.get("verified_product_id", ""),
                    "ticker": row.get("ticker", ""),
                    "lane_rank": lane_rank if lane_rank in row["allowed_lane_ranks"] else None,
                    "confidence": confidence,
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
                print(f"LLM revenue-lane mapped {completed}/{len(pending)} uncached products.", flush=True)

    result_by_id = {row["verified_product_id"]: row for row in results}
    lanes_by_ticker_rank = {
        (str(row["ticker"]), int(row["lane_rank"])): row for row in revenue_lanes.to_dict("records")
    }
    updated = product_mappings.copy()
    llm_columns = {
        "llm_lane_rank": [],
        "llm_lane_name": [],
        "llm_lane_confidence": [],
        "llm_lane_evidence_supported": [],
        "llm_lane_reason": [],
        "llm_lane_model": [],
        "llm_lane_prompt_version": [],
        "llm_lane_guard_status": [],
    }
    known_count = 0
    known_agree = 0
    promoted = 0
    for index, row in updated.iterrows():
        result = result_by_id.get(str(row.get("verified_product_id", "")), {})
        has_result = bool(result)
        rank = result.get("lane_rank")
        lane = lanes_by_ticker_rank.get((str(row.get("ticker", "")), int(rank))) if rank is not None else None
        confidence = float(result.get("confidence") or 0.0)
        evidence_supported = bool(result.get("evidence_supported", False))
        exact_known = row.get("mapping_method") == "official_existing_revenue_source"
        if exact_known and has_result:
            known_count += 1
            if rank is not None and int(rank) == int(float(row.get("mapped_revenue_lane_rank"))):
                known_agree += 1

        lane_source_pass = bool(lane) and lane_is_source_eligible(lane)
        guard_pass = lane_source_pass and evidence_supported and confidence >= 0.85
        if guard_pass and not exact_known:
            for column, value in {
                "mapped_revenue_lane_rank": int(rank),
                "mapped_revenue_lane_name": lane.get("lane_name", ""),
                "lane_revenue_raw": lane.get("lane_revenue_raw", ""),
                "lane_percent_raw": lane.get("lane_percent_raw", ""),
                "lane_extraction_method": lane.get("lane_extraction_method", ""),
                "lane_source_confidence": lane.get("lane_source_confidence", ""),
                "lane_evidence_paths": lane.get("lane_evidence_paths", ""),
                "mapping_score": max(float(row.get("mapping_score") or 0.0), confidence),
                "mapping_method": "llm_revenue_lane_classifier_with_official_evidence",
                "mapping_confidence_label": "high",
                "automation_decision": "auto_accepted_llm_guarded",
                "human_review_required": "no",
                "review_reason": "LLM classification passed the closed-set lane, official-evidence, and confidence guards.",
            }.items():
                updated.at[index, column] = value
            promoted += 1

        guard_status = (
            "preserved_official_existing_mapping"
            if exact_known
            else "pass_promoted"
            if guard_pass
            else "not_promoted_unverified_lane_source"
            if has_result and lane and not lane_source_pass
            else "not_promoted_below_guard"
            if has_result
            else "not_evaluated"
        )
        llm_columns["llm_lane_rank"].append(rank if rank is not None else "")
        llm_columns["llm_lane_name"].append(lane.get("lane_name", "") if lane else "")
        llm_columns["llm_lane_confidence"].append(confidence)
        llm_columns["llm_lane_evidence_supported"].append("yes" if evidence_supported else "no")
        llm_columns["llm_lane_reason"].append(result.get("reason", ""))
        llm_columns["llm_lane_model"].append(result.get("model", model) if has_result else "")
        llm_columns["llm_lane_prompt_version"].append(PROMPT_VERSION if has_result else "")
        llm_columns["llm_lane_guard_status"].append(guard_status)

    for column, values in llm_columns.items():
        updated[column] = values
    summary = {
        "status": "generated",
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "candidate_count": len(candidates),
        "cached_count": len(results) if cache_only else len(results) - len(pending),
        "uncached_count": len(pending),
        "cache_only": cache_only,
        "pending_llm_count": len(pending) if cache_only else 0,
        "rows_updated": promoted,
        "known_official_mapping_holdout_count": known_count,
        "known_official_mapping_agreement_count": known_agree,
        "known_official_mapping_agreement_rate": round(known_agree / known_count, 4) if known_count else None,
        "important_guard": "LLM can only choose a supplied company lane and cannot create revenue numbers.",
    }
    return updated, summary
