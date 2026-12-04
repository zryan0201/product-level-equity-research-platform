"""Use an LLM as a guarded evidence judge for specific-product candidates."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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

from build_verified_specific_product_layer import (
    EXTRACTOR_VERSION,
    REVIEW_FIELDS,
    TRUTH_FIELDS,
    canonicalize_candidate_name,
    distinctive_named_product,
    known_product_owner_mismatch,
    strong_model_tokens,
    write_verified_canonical_overlay,
    write_specific_product_coverage,
)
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


PROMPT_VERSION = "specific_product_llm_evidence_judge_v2"
ALLOWED_DECISIONS = {
    "exact_product_or_model",
    "named_product_or_platform",
    "product_family_or_category",
    "third_party_product_reference",
    "standard_spec_feature_or_attribute",
    "marketing_navigation_article_or_noise",
    "insufficient_evidence",
}
POSITIVE_DECISIONS = {"exact_product_or_model", "named_product_or_platform"}
NEGATIVE_DECISIONS = {
    "product_family_or_category",
    "third_party_product_reference",
    "standard_spec_feature_or_attribute",
    "marketing_navigation_article_or_noise",
}
LLM_FIELDS = [
    "verified_product_id",
    "ticker",
    "company_name",
    "product_name",
    "input_verification_status",
    "input_entity_type",
    "llm_decision",
    "llm_canonical_product_name",
    "llm_entity_type",
    "ownership_supported",
    "evidence_sufficient",
    "llm_confidence",
    "llm_product_description",
    "llm_reason",
    "llm_evidence_gap",
    "llm_result_aligned",
    "llm_description_grounded",
    "llm_alignment_note",
    "llm_model",
    "prompt_version",
    "created_from_cache",
    "adjudicated_at",
]
GUARDED_FIELDS = TRUTH_FIELDS + [
    "pre_llm_verified_product_id",
    "pre_llm_product_name",
    "llm_decision",
    "llm_confidence",
    "llm_verification_status",
    "llm_reason",
    "llm_result_aligned",
    "llm_description_grounded",
    "llm_alignment_note",
    "llm_model",
    "llm_prompt_version",
    "incremental_verification_state",
    "description_evidence_version_status",
]

NONREGRESSION_FIELDS = [
    "prior_verified_product_id",
    "ticker",
    "prior_product_name",
    "resolution_status",
    "current_verified_product_id",
    "current_product_name",
    "resolution_note",
]


def run_specific_product_llm_verification(
    *,
    output_dir: Path = CONTINUOUS_OUTPUT_DIR,
    limit: int = 0,
    batch_size: int = 8,
    model: str = "",
    dry_run: bool = False,
    workers: int = 4,
    nonregression_baseline: Path | None = None,
    cache_only: bool = False,
) -> dict[str, Any]:
    """Adjudicate verified and review candidates, then apply non-bypassable guards."""
    api_key = load_openai_api_key()
    if not api_key and not cache_only:
        summary = {"status": "missing_openai_api_key", "production_database_mutated": False}
        write_json(output_dir / "specific_product_llm_verification_summary.json", summary)
        return summary

    selected_model = model or load_openai_model("gpt-4.1-mini")
    guarded_path = output_dir / "verified_specific_product_registry_llm_guarded.csv"
    prior_guarded = read_csv(nonregression_baseline) if nonregression_baseline else read_csv(guarded_path)
    verified = read_csv(output_dir / "verified_specific_product_registry.csv")
    review = read_csv(output_dir / "specific_product_manual_review_queue.csv")
    candidates = dedupe_candidates(verified + review)
    source_names: dict[tuple[str, str], list[str]] = {}
    for candidate in candidates:
        key = (candidate.get("ticker", ""), candidate.get("source_url", ""))
        source_names.setdefault(key, []).append(candidate.get("product_name", ""))
    for candidate in candidates:
        key = (candidate.get("ticker", ""), candidate.get("source_url", ""))
        candidate["same_source_candidate_names"] = " | ".join(sorted(set(source_names.get(key, []))))[:900]
    candidates.sort(key=candidate_priority)
    if dry_run:
        candidates = candidates[: min(12, len(candidates))]
    elif limit > 0:
        candidates = candidates[:limit]

    cache_dir = output_dir / "llm_cache" / "specific_product_verification"
    cache_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for candidate in candidates:
        cache_path = cache_path_for(cache_dir, candidate, selected_model)
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if retryable_llm_failure(cached):
                pending.append(candidate)
                continue
            cached = refresh_result_guard_metadata(candidate, cached)
            cached["created_from_cache"] = "true"
            results.append(cached)
        else:
            pending.append(candidate)

    batches = [] if cache_only else [pending[start : start + max(1, batch_size)] for start in range(0, len(pending), max(1, batch_size))]
    completed = 0
    with ThreadPoolExecutor(max_workers=max(1, min(workers, 6))) as executor:
        futures = {executor.submit(call_batch_with_retry, api_key, selected_model, batch): batch for batch in batches}
        for future in as_completed(futures):
            batch = futures[future]
            raw_results = future.result()
            by_id = {str(item.get("verified_product_id") or ""): item for item in raw_results}
            for candidate in batch:
                product_id = candidate["verified_product_id"]
                normalized = normalize_result(
                    candidate=candidate,
                    result=by_id.get(product_id, {}),
                    model=selected_model,
                )
                cache_path_for(cache_dir, candidate, selected_model).write_text(
                    json.dumps(normalized, indent=2, ensure_ascii=True),
                    encoding="utf-8",
                )
                results.append(normalized)
            completed += len(batch)
            if completed % 60 < len(batch) or completed == len(pending):
                print(f"LLM adjudicated {completed}/{len(pending)} uncached candidates.", flush=True)

    request_failures = [row for row in results if retryable_llm_failure(row)]
    if request_failures:
        write_csv(output_dir / "specific_product_llm_request_failures.csv", request_failures, LLM_FIELDS)
        raise RuntimeError(
            f"{len(request_failures)} product judgments failed at the request/response level; "
            "cached failures will be retried and the guarded registry was not replaced."
        )

    result_by_id = {row["verified_product_id"]: row for row in results}
    if dry_run:
        write_csv(output_dir / "specific_product_llm_verification_dry_run.csv", results, LLM_FIELDS)
        summary = {
            "status": "dry_run_generated",
            "prompt_version": PROMPT_VERSION,
            "model": selected_model,
            "candidate_count": len(candidates),
            "llm_result_count": len(results),
            "production_database_mutated": False,
        }
        write_json(output_dir / "specific_product_llm_verification_dry_run_summary.json", summary)
        return summary
    write_csv(output_dir / "specific_product_llm_verification.csv", sorted(results, key=lambda row: (row["ticker"], row["product_name"])), LLM_FIELDS)
    guarded, guarded_review, stats = apply_guardrails(verified, review, result_by_id)
    stable_descriptions = preserve_same_source_descriptions(prior_guarded, guarded)
    carried = 0
    if cache_only:
        guarded, carried = retain_previous_pending_verifications(prior_guarded, guarded, guarded_review)
        guarded_ids = {row["verified_product_id"] for row in guarded}
        guarded_review = [row for row in guarded_review if row.get("verified_product_id") not in guarded_ids]
        stats["llm_guarded_verified_count"] = len(guarded)
        stats["llm_guarded_review_count"] = len(guarded_review)
    write_csv(output_dir / "specific_product_llm_pending_verification.csv", pending, TRUTH_FIELDS)
    if prior_guarded:
        write_csv(output_dir / "verified_specific_product_registry_llm_guarded_previous.csv", prior_guarded, GUARDED_FIELDS)
    write_csv(guarded_path, guarded, GUARDED_FIELDS)
    review_fields = REVIEW_FIELDS + [field for field in LLM_FIELDS if field not in REVIEW_FIELDS]
    write_csv(output_dir / "specific_product_llm_guarded_review_queue.csv", guarded_review, review_fields)
    nonregression_rows, nonregression_summary = build_verified_product_nonregression_audit(
        prior_guarded,
        guarded,
        guarded_review,
    )
    write_csv(
        output_dir / "verified_specific_product_nonregression_audit.csv",
        nonregression_rows,
        NONREGRESSION_FIELDS,
    )
    overlay_summary = write_verified_canonical_overlay(
        output_dir=output_dir,
        verified_rows=guarded,
        generated_at=utc_now(),
    )
    coverage_summary = write_specific_product_coverage(
        output_dir=output_dir,
        verified_rows=guarded,
    )
    summary = {
        "status": "generated",
        "prompt_version": PROMPT_VERSION,
        "model": selected_model,
        "candidate_count": len(candidates),
        "llm_result_count": len(results),
        "cache_only": cache_only,
        "pending_llm_count": len(pending),
        "previous_verifications_retained_pending_refresh": carried,
        "previous_descriptions_retained_same_official_source": stable_descriptions,
        **stats,
        "verified_product_nonregression": nonregression_summary,
        "canonical_verified_overlay": overlay_summary,
        "specific_product_coverage": coverage_summary,
        "production_database_mutated": False,
    }
    write_json(output_dir / "specific_product_llm_verification_summary.json", summary)
    return summary


def preserve_same_source_descriptions(prior: list[dict[str, str]], current: list[dict[str, Any]]) -> int:
    """Avoid paraphrase-only cache churn when an earlier verified quote still exists."""
    by_id = {row.get("verified_product_id"): row for row in prior}
    reused = 0
    for row in current:
        old = by_id.get(row.get("verified_product_id"), {})
        if not old or row.get("description") == old.get("description"):
            continue
        corporate_suffixes = r"\b(?:inc|incorporated|corp|corporation|ltd|limited)\b"
        old_wording = " ".join(re.sub(corporate_suffixes, "", normalize_text(old.get("description", ""))).split())
        new_wording = " ".join(re.sub(corporate_suffixes, "", normalize_text(row.get("description", ""))).split())
        if row.get("ownership_evidence") not in {"official_catalog_model_column", "official_catalog_exact_product_link"} and old_wording != new_wording:
            continue
        if any(row.get(key) != old.get(key) for key in ["ticker", "product_name", "source_url", "local_evidence_path"]):
            continue
        if old.get("llm_description_grounded") != "true" or old.get("description_status") != "llm_compressed_official_evidence":
            continue
        path = Path(old.get("local_evidence_path") or "")
        quote = str(old.get("evidence_quote") or "")
        if not path.is_file() or not quote or len(normalize_text(quote).split()) < 6:
            continue
        text = normalize_text(path.read_text(encoding="utf-8", errors="replace"))
        if normalize_text(quote) not in text or normalize_text(old.get("product_name", "")) not in normalize_text(quote):
            continue
        row.update({key: old[key] for key in ["description", "description_status", "evidence_quote"]})
        row["description_evidence_version_status"] = "prior_grounded_description_same_official_snapshot"
        reused += 1
    return reused


def retain_previous_pending_verifications(prior: list[dict[str, str]], current: list[dict[str, Any]], review: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Retain prior evidence while a replacement judgment is unavailable, never new identities."""
    retained = {(row.get("ticker"), normalize_text(alias)) for row in current
                for alias in [row.get("product_name", ""), *str(row.get("aliases", "")).split("|")]}
    pending = {(row.get("ticker"), normalize_text(row.get("product_name", "")))
               for row in review if row.get("review_reason") == "llm_not_executed"}
    carried = 0
    for row in prior:
        key = (row.get("ticker"), normalize_text(row.get("product_name", "")))
        aliases = {(row.get("ticker"), normalize_text(alias)) for alias in [row.get("product_name", ""), *str(row.get("aliases", "")).split("|")]}
        if key in retained or not (aliases & pending):
            continue
        path = Path(row.get("local_evidence_path") or "")
        if not path.is_file() or normalize_text(row.get("product_name", "")) not in normalize_text(path.read_text(encoding="utf-8", errors="replace")):
            continue
        restored = {**row, "incremental_verification_state": "previous_evidence_retained_pending_api"}
        if restored.get("entity_type") == "named_product_candidate" and restored.get("llm_decision") == "exact_product_or_model":
            restored["entity_type"] = "model_or_sku" if strong_model_tokens(restored.get("product_name", "")) else "named_product_or_platform"
        current.append(restored)
        retained.update(aliases)
        carried += 1
    current.sort(key=lambda row: (row.get("ticker", ""), row.get("product_name", "")))
    return current, carried


def build_verified_product_nonregression_audit(
    prior_guarded: list[dict[str, str]],
    current_guarded: list[dict[str, Any]],
    current_review: list[dict[str, Any]],
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Account for every previously verified product after a registry rebuild."""
    current_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for row in current_guarded:
        current_by_ticker.setdefault(str(row.get("ticker") or "").upper(), []).append(row)
    review_by_key = {
        (str(row.get("ticker") or "").upper(), normalize_text(row.get("product_name", ""))): row
        for row in current_review
        if row.get("ticker") and row.get("product_name")
    }

    rows: list[dict[str, str]] = []
    counts = {
        "prior_verified_product_count": len(prior_guarded),
        "retained_exact_count": 0,
        "retained_as_alias_count": 0,
        "explicitly_demoted_to_review_count": 0,
        "unaccounted_missing_count": 0,
    }
    for prior in prior_guarded:
        ticker = str(prior.get("ticker") or "").upper()
        prior_name = str(prior.get("product_name") or "")
        prior_normalized = normalize_text(prior_name)
        exact = next(
            (
                row
                for row in current_by_ticker.get(ticker, [])
                if normalize_text(row.get("product_name", "")) == prior_normalized
            ),
            None,
        )
        alias = next(
            (
                row
                for row in current_by_ticker.get(ticker, [])
                if prior_normalized
                in {
                    normalize_text(value)
                    for value in str(row.get("aliases") or "").split("|")
                    if normalize_text(value)
                }
            ),
            None,
        )
        reviewed = review_by_key.get((ticker, prior_normalized))
        if exact:
            status, current, note = "retained_exact", exact, "The approved company-product identity remains verified."
        elif alias:
            status, current, note = "retained_as_alias", alias, "The prior name remains searchable as an alias of a canonical verified product."
        elif reviewed:
            status, current = "explicitly_demoted_to_review", reviewed
            note = str(reviewed.get("review_reason") or reviewed.get("llm_reason") or "Guarded review required.")
        else:
            status, current, note = "unaccounted_missing", {}, "No current verified alias or explicit guarded-review disposition was found."
        counts[f"{status}_count"] += 1
        rows.append(
            {
                "prior_verified_product_id": prior.get("verified_product_id", ""),
                "ticker": ticker,
                "prior_product_name": prior_name,
                "resolution_status": status,
                "current_verified_product_id": current.get("verified_product_id", ""),
                "current_product_name": current.get("product_name", ""),
                "resolution_note": note,
            }
        )
    return rows, counts


def dedupe_candidates(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    by_id: dict[str, dict[str, str]] = {}
    for row in rows:
        product_id = row.get("verified_product_id") or stable_id("verified_product", row.get("ticker", ""), row.get("normalized_product_name", ""))
        if product_id and product_id not in by_id:
            by_id[product_id] = {**row, "verified_product_id": product_id}
    return list(by_id.values())


def candidate_priority(row: dict[str, str]) -> tuple[int, float, str, str]:
    return (
        0 if row.get("verification_status") == "verified_high" else 1,
        -safe_float(row.get("truth_score")),
        row.get("ticker", ""),
        row.get("product_name", ""),
    )


def cache_path_for(cache_dir: Path, row: dict[str, str], model: str) -> Path:
    evidence_hash = hashlib.sha256(
        "|".join(
            [
                PROMPT_VERSION,
                model,
                row.get("ticker", ""),
                row.get("product_name", ""),
                row.get("source_url", ""),
                row.get("evidence_quote", ""),
            ]
        ).encode("utf-8")
    ).hexdigest()[:20]
    return cache_dir / f"{row['verified_product_id']}_{evidence_hash}.json"


def call_batch_with_retry(api_key: str, model: str, batch: list[dict[str, str]]) -> list[dict[str, Any]]:
    errors = []
    for attempt in range(3):
        try:
            return call_batch(api_key, model, batch)
        except (requests.RequestException, KeyError, json.JSONDecodeError, ValueError) as exc:
            errors.append(str(exc))
            time.sleep(1.5 * (attempt + 1))
    return [
        {
            "verified_product_id": row["verified_product_id"],
            "decision": "insufficient_evidence",
            "confidence": 0,
            "reason": "LLM request failed.",
            "evidence_gap": " ; ".join(errors)[-500:],
        }
        for row in batch
    ]


def call_batch(api_key: str, model: str, batch: list[dict[str, str]]) -> list[dict[str, Any]]:
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a conservative product-identity evidence judge for public technology companies. "
                    "Judge only from the supplied official-source evidence. A page mention does not prove ownership. "
                    "Do not use outside knowledge to invent products. Return valid JSON only."
                ),
            },
            {"role": "user", "content": build_prompt(batch)},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=90,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    rows = parsed.get("results", [])
    if not isinstance(rows, list):
        raise ValueError("LLM result did not contain a results list")
    return rows


def build_prompt(batch: list[dict[str, str]]) -> str:
    candidates = []
    for row in batch:
        candidates.append(
            {
                "verified_product_id": row["verified_product_id"],
                "company": {"ticker": row.get("ticker", ""), "name": row.get("company_name", "")},
                "candidate_name": row.get("product_name", ""),
                "local_entity_type": row.get("entity_type", ""),
                "source_url": row.get("source_url", ""),
                "source_tier": row.get("evidence_source_tier", ""),
                "ownership_rule": row.get("ownership_evidence", ""),
                "evidence_quote": row.get("evidence_quote", "")[:850],
                "description": row.get("description", "")[:420],
                "product_family": row.get("product_family", "")[:240],
                "same_source_candidate_names": row.get("same_source_candidate_names", ""),
            }
        )
    return json.dumps(
        {
            "task": "Classify each candidate using only its supplied evidence.",
            "decisions": sorted(ALLOWED_DECISIONS),
            "definitions": {
                "exact_product_or_model": "A distinct company-owned model, SKU, device, or exact sellable product.",
                "named_product_or_platform": "A distinctive company-owned branded product line, platform, or software product.",
                "product_family_or_category": "A valid broad category such as sensors, connectors, GPUs, or services, not a distinctive product identity.",
                "third_party_product_reference": "A product owned by a customer, partner, competitor, or supplier rather than the source company.",
                "standard_spec_feature_or_attribute": "A protocol, standard, rating, form factor, capacity, speed, feature, or document code.",
                "marketing_navigation_article_or_noise": "A heading, article title, navigation label, sentence fragment, address, or marketing statement.",
                "insufficient_evidence": "The quote cannot prove identity and ownership.",
            },
            "rules": [
                "Page title or URL alone is not enough if the name is a generic category.",
                "A nearby product or partner mention is not proof the company owns it.",
                "When the same page contains an exact model/SKU and a descriptive page title, treat the descriptive title as a family/alias rather than a separate product.",
                "Do not promote standards, speeds, capacities, package names, document IDs, or geographic/address codes.",
                "canonical_product_name must contain only the product identity, not marketing prose.",
                "product_description must be one evidence-grounded sentence and must not add unsupported facts.",
            ],
            "output_schema": {
                "results": [
                    {
                        "verified_product_id": "same id",
                        "decision": "one allowed decision",
                        "canonical_product_name": "clean name",
                        "entity_type": "model_or_sku, named_product_or_platform, product_family, or non_product",
                        "ownership_supported": "boolean",
                        "evidence_sufficient": "boolean",
                        "confidence": "0 to 1",
                        "product_description": "one grounded sentence or empty",
                        "reason": "one concise sentence",
                        "evidence_gap": "missing proof or empty",
                    }
                ]
            },
            "candidates": candidates,
        },
        ensure_ascii=True,
    )


def normalize_result(
    *,
    candidate: dict[str, str],
    result: dict[str, Any],
    model: str,
) -> dict[str, Any]:
    if not result:
        result = {"reason": "LLM response missing candidate.", "confidence": 0}
    decision = str(result.get("decision") or "insufficient_evidence")
    if decision not in ALLOWED_DECISIONS:
        decision = "insufficient_evidence"
    confidence = max(0.0, min(1.0, safe_float(result.get("confidence"))))
    normalized = {
        "verified_product_id": candidate["verified_product_id"],
        "ticker": candidate.get("ticker", ""),
        "company_name": candidate.get("company_name", ""),
        "product_name": candidate.get("product_name", ""),
        "input_verification_status": candidate.get("verification_status", ""),
        "input_entity_type": candidate.get("entity_type", ""),
        "llm_decision": decision,
        "llm_canonical_product_name": str(result.get("canonical_product_name") or candidate.get("product_name", "")).strip(),
        "llm_entity_type": str(result.get("entity_type") or "non_product").strip(),
        "ownership_supported": str(parse_bool(result.get("ownership_supported"))).lower(),
        "evidence_sufficient": str(parse_bool(result.get("evidence_sufficient"))).lower(),
        "llm_confidence": f"{confidence:.4f}",
        "llm_product_description": str(result.get("product_description") or "").strip()[:420],
        "llm_reason": str(result.get("reason") or "").strip()[:500],
        "llm_evidence_gap": str(result.get("evidence_gap") or "").strip()[:500],
        "llm_model": model,
        "prompt_version": PROMPT_VERSION,
        "created_from_cache": "false",
        "adjudicated_at": utc_now(),
    }
    return refresh_result_guard_metadata(candidate, normalized)


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def retryable_llm_failure(result: dict[str, Any]) -> bool:
    reason = str(result.get("llm_reason") or result.get("reason") or "")
    return reason in {"LLM request failed.", "LLM response missing candidate."}


def apply_guardrails(
    verified: list[dict[str, str]],
    review: list[dict[str, str]],
    result_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    guarded: list[dict[str, Any]] = []
    guarded_review: list[dict[str, Any]] = []
    confirmed = promoted = demoted = unresolved = alignment_rejected = 0
    for row in verified + review:
        result = result_by_id.get(row["verified_product_id"])
        if not result:
            guarded_review.append({**row, "review_reason": "llm_not_executed"})
            unresolved += 1
            continue
        decision = result["llm_decision"]
        confidence = safe_float(result["llm_confidence"])
        positive = (
            decision in POSITIVE_DECISIONS
            and result["ownership_supported"] == "true"
            and result["evidence_sufficient"] == "true"
        )
        was_verified = row.get("verification_status") == "verified_high"
        promotion_threshold = (
            0.90
            if row.get("ownership_evidence") in {"official_catalog_exact_product_link", "official_catalog_model_column"}
            else 0.82
            if was_verified
            else 0.88
            if row.get("evidence_source_tier") == "A_human_reviewed_official_source"
            else 0.90
            if row.get("evidence_source_tier") == "A_official_sec_filing"
            and row.get("ownership_evidence")
            else 0.92
        )
        promote = (
            positive
            and confidence >= promotion_threshold
            and hard_identity_guard_passes(row, result)
            and bool(row.get("evidence_quote"))
        )
        if promote:
            output = dict(row)
            if decision == "named_product_or_platform":
                output["entity_type"] = "named_product_or_platform"
            elif output.get("entity_type") == "named_product_candidate":
                output["entity_type"] = "model_or_sku" if strong_model_tokens(row.get("product_name", "")) else "named_product_or_platform"
            canonical_name = canonicalize_candidate_name(result.get("llm_canonical_product_name", ""))
            if decision == "exact_product_or_model" and strong_model_tokens(canonical_name or row.get("product_name", "")):
                output["entity_type"] = "model_or_sku"
            if canonical_name and normalize_text(canonical_name) in normalize_text(row.get("evidence_quote", "")):
                output["pre_llm_verified_product_id"] = row["verified_product_id"]
                output["pre_llm_product_name"] = row.get("product_name", "")
                output["product_name"] = canonical_name
                output["normalized_product_name"] = normalize_text(canonical_name)
                output["verified_product_id"] = stable_id("verified_product", row.get("ticker", ""), output["normalized_product_name"])
                aliases = {
                    item.strip()
                    for item in f"{row.get('aliases', '')} | {row.get('product_name', '')} | {canonical_name}".split("|")
                    if item.strip()
                }
                output["aliases"] = " | ".join(sorted(aliases))
            if result.get("llm_product_description") and result.get("llm_description_grounded") == "true":
                output["description"] = result["llm_product_description"]
                output["description_status"] = "llm_compressed_official_evidence"
            if row.get("ownership_evidence", "").startswith("official_catalog") and normalize_text(row.get("evidence_quote", "")) == normalize_text(row.get("product_name", "")):
                output["description"] = f"{output['product_name']} is listed in {row.get('company_name') or row.get('ticker')}'s official product catalog."
                output["description_status"] = "catalog_identity_only_requires_detail_page"
            output.update(
                {
                    "llm_decision": decision,
                    "llm_confidence": result["llm_confidence"],
                    "llm_verification_status": "llm_confirmed" if was_verified else "llm_promoted_with_hard_guards",
                    "llm_reason": result["llm_reason"],
                    "llm_result_aligned": result["llm_result_aligned"],
                    "llm_description_grounded": result["llm_description_grounded"],
                    "llm_alignment_note": result["llm_alignment_note"],
                    "llm_model": result["llm_model"],
                    "llm_prompt_version": result["prompt_version"],
                    "verification_status": "verified_high_llm_guarded",
                }
            )
            guarded.append(output)
            confirmed += int(was_verified)
            promoted += int(not was_verified)
        else:
            if result.get("llm_result_aligned") != "true":
                review_reason = "llm_result_candidate_mismatch"
                alignment_rejected += 1
            elif was_verified and decision in NEGATIVE_DECISIONS and confidence >= 0.80:
                review_reason = "llm_demoted_rule_verified"
            else:
                review_reason = "llm_unresolved_or_guard_failed"
            guarded_review.append({**row, **result, "review_reason": review_reason})
            demoted += int(review_reason == "llm_demoted_rule_verified")
            unresolved += int(review_reason not in {"llm_demoted_rule_verified", "llm_result_candidate_mismatch"})
    pre_dedupe_guarded_count = len(guarded)
    guarded = dedupe_guarded_rows(guarded)
    guarded.sort(key=lambda row: (row.get("ticker", ""), row.get("product_name", "")))
    guarded_review.sort(key=lambda row: (row.get("ticker", ""), row.get("product_name", "")))
    return guarded, guarded_review, {
        "llm_confirmed_existing_count": confirmed,
        "llm_promoted_review_count": promoted,
        "llm_demoted_existing_count": demoted,
        "llm_unresolved_count": unresolved,
        "llm_alignment_rejected_count": alignment_rejected,
        "llm_guarded_verified_count": len(guarded),
        "llm_duplicate_aliases_merged": pre_dedupe_guarded_count - len(guarded),
        "llm_guarded_review_count": len(guarded_review),
    }


def dedupe_guarded_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge conservative company-prefix and generic-suffix aliases."""
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        key = (row.get("ticker", ""), specific_alias_cluster_key(row))
        current = by_key.get(key)
        if current is None:
            by_key[key] = row
            continue
        rank = lambda item: (
            0 if item.get("entity_type") == "model_or_sku" else 1,
            0 if item.get("llm_verification_status") == "llm_confirmed" else 1,
            -safe_float(item.get("llm_confidence")),
            -safe_float(item.get("truth_score")),
            len(normalize_text(item.get("product_name", ""))),
        )
        keep, other = (row, current) if rank(row) < rank(current) else (current, row)
        aliases = {
            value.strip()
            for value in f"{keep.get('aliases', '')} | {other.get('aliases', '')} | {other.get('product_name', '')}".split("|")
            if value.strip()
        }
        keep["aliases"] = " | ".join(sorted(aliases))
        keep["evidence_count"] = str(max(int(keep.get("evidence_count") or 0), int(other.get("evidence_count") or 0)))
        by_key[key] = keep
    return list(by_key.values())


def specific_alias_cluster_key(row: dict[str, Any]) -> str:
    """Build a conservative alias key such as Purion platform == Purion platforms."""
    raw_name = str(row.get("product_name", ""))
    original = normalize_text(raw_name)
    tokens = original.split()
    parenthetical_marks = re.findall(r"\(([A-Za-z][A-Za-z0-9+.-]{2,})\)", raw_name)
    for mark in parenthetical_marks:
        if distinctive_named_product(mark) or strong_model_tokens(mark):
            return normalize_text(mark)
    identity_signal = bool(distinctive_named_product(raw_name) or strong_model_tokens(raw_name))
    company_tokens = {
        token
        for token in normalize_text(row.get("company_name", "")).split()
        if token not in {"inc", "incorporated", "corp", "corporation", "company", "limited", "ltd", "technologies", "technology"}
    }
    while len(tokens) > 1 and tokens[0] in company_tokens:
        candidate = " ".join(tokens[1:])
        if identity_signal or strong_model_tokens(candidate) or distinctive_named_product(candidate):
            tokens = tokens[1:]
        else:
            break
    if len(tokens) > 1 and tokens[-1] in {
        "platform",
        "platforms",
        "product",
        "products",
        "service",
        "services",
        "software",
        "solution",
        "solutions",
        "system",
        "systems",
    }:
        candidate = " ".join(tokens[:-1])
        if identity_signal or strong_model_tokens(candidate) or distinctive_named_product(candidate):
            tokens = tokens[:-1]
    return " ".join(tokens) or original


def hard_identity_guard_passes(row: dict[str, str], result: dict[str, Any]) -> bool:
    """Prevent an LLM from turning a generic official-page title into a product identity."""
    original = row.get("product_name", "")
    canonical = str(result.get("llm_canonical_product_name") or original)
    entity_type = row.get("entity_type", "")
    if row.get("official_text_exact_match") != "true":
        return False
    if not row.get("ownership_evidence"):
        return False
    if result.get("llm_result_aligned") != "true":
        return False
    if known_product_owner_mismatch(row.get("ticker", ""), canonical):
        return False
    if ("," in original and "/" in original) or ("," in canonical and "/" in canonical):
        return False
    if " with " in f" {normalize_text(canonical)} " and "feature spotlight" in normalize_text(row.get("evidence_quote", "")):
        return False
    reasoning_text = normalize_text(
        f"{result.get('llm_product_description', '')} {result.get('llm_reason', '')}"
    )
    # Membership of a series does not make an explicitly numbered model a category.
    if result.get("llm_decision") == "exact_product_or_model" and re.search(
        rf"\b{re.escape(normalize_text(canonical))}\s+(?:is|refers to|represents)\s+"
        r"(?:a |an |the )?(?:\w+\s+){0,3}(?:family|portfolio|series)\b",
        reasoning_text,
    ):
        return False
    if entity_type == "model_or_sku":
        return bool(strong_model_tokens(original) or strong_model_tokens(canonical))
    if entity_type == "named_product_or_platform":
        return bool(
            distinctive_named_product(original, allow_titlecase_identity=row.get("ownership_evidence") == "exact_first_party_ownership_phrase_in_official_filing")
            or distinctive_named_product(canonical, allow_titlecase_identity=row.get("ownership_evidence") == "exact_first_party_ownership_phrase_in_official_filing")
            or strong_model_tokens(original)
            or strong_model_tokens(canonical)
        )
    if entity_type == "named_product_candidate":
        return bool(
            distinctive_named_product(canonical)
            or strong_model_tokens(canonical)
            or strong_model_tokens(original)
        )
    return False


def refresh_result_guard_metadata(candidate: dict[str, str], result: dict[str, Any]) -> dict[str, Any]:
    """Recompute deterministic alignment metadata for cached and fresh LLM results."""
    output = dict(result)
    aligned, description_grounded, note = assess_result_alignment(candidate, output)
    output["llm_result_aligned"] = str(aligned).lower()
    output["llm_description_grounded"] = str(description_grounded).lower()
    output["llm_alignment_note"] = note
    return output


def canonical_model_identity_matches(original: str, canonical: str) -> bool:
    """A canonical name may add a brand, but cannot swap or truncate a model code."""
    original_models = strong_model_tokens(original)
    canonical_models = strong_model_tokens(canonical)
    if not original_models:
        return True
    for token in original_models:
        raw_token = token.upper()
        if not any(raw_token == other.upper() or raw_token in other.upper().split("/")
                   or re.search(rf"(?<![A-Z0-9]){re.escape(raw_token)}(?![A-Z0-9])", other.upper())
                   for other in canonical_models):
            return False
    return True


def assess_result_alignment(candidate: dict[str, str], result: dict[str, Any]) -> tuple[bool, bool, str]:
    """Ensure one batch result describes this candidate and only its official evidence."""
    original = str(candidate.get("product_name") or "").strip()
    canonical = str(result.get("llm_canonical_product_name") or original).strip()
    evidence = str(candidate.get("evidence_quote") or "")
    original_normalized = normalize_text(original)
    canonical_normalized = normalize_text(canonical)
    evidence_normalized = normalize_text(evidence)
    if not original_normalized or not canonical_normalized or not evidence_normalized:
        return False, False, "missing_candidate_or_official_evidence_text"
    if candidate.get("official_text_exact_match") != "true":
        return False, False, "candidate_not_exactly_present_in_official_text"
    if not candidate.get("ownership_evidence"):
        return False, False, "deterministic_company_ownership_not_proven"
    if canonical_normalized not in evidence_normalized:
        return False, False, "llm_canonical_name_not_present_in_candidate_evidence"
    if not canonical_model_identity_matches(original, canonical):
        return False, False, "llm_canonical_name_changes_original_model_identity"
    if "," in original and "/" in original:
        return False, False, "aggregate_multi_product_label_not_atomic"
    if known_product_owner_mismatch(candidate.get("ticker", ""), canonical):
        return False, False, "known_product_owner_mismatch"

    result_text = " ".join(
        [
            str(result.get("llm_product_description") or ""),
            str(result.get("llm_reason") or ""),
        ]
    )
    allowed_identity_text = f"{original} {canonical} {evidence}"
    unsupported_model_tokens = [
        token
        for token in strong_model_tokens(result_text)
        if normalize_text(token) not in normalize_text(allowed_identity_text)
    ]
    if unsupported_model_tokens:
        return False, False, "llm_output_contains_model_not_in_candidate_evidence"

    description = str(result.get("llm_product_description") or "").strip()
    if not description:
        return True, False, "aligned_identity_without_llm_description"
    canonical_tokens = {
        token
        for token in canonical_normalized.split()
        if len(token) >= 3 and token not in {"product", "platform", "series", "system", "software", "service"}
    }
    description_tokens = set(normalize_text(description).split())
    description_grounded = bool(canonical_tokens & description_tokens)
    if not description_grounded:
        return True, False, "identity_aligned_but_description_does_not_name_product"
    return True, True, "candidate_id_name_and_official_evidence_aligned"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=CONTINUOUS_OUTPUT_DIR)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--model", default="")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--nonregression-baseline", type=Path)
    parser.add_argument("--cache-only", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = run_specific_product_llm_verification(
        output_dir=args.output_dir,
        limit=args.limit,
        batch_size=args.batch_size,
        model=args.model,
        dry_run=args.dry_run,
        workers=args.workers,
        nonregression_baseline=args.nonregression_baseline,
        cache_only=args.cache_only,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
