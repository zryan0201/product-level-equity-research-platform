"""Frozen data-contract schemas for the Full Pipeline project."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

NULLABLE_NUMBER = (int, float, type(None))

ANCHOR_COMPANY_SCHEMA = {
    "company_id": str,
    "name": str,
    "ticker": str,
    "description": str,
    "sources": list,
    "segments": list,
    "products": list,
}

SEGMENT_SCHEMA = {
    "segment_id": str,
    "segment_name": str,
    "description": str,
    "revenue": NULLABLE_NUMBER,
    "revenue_percent": NULLABLE_NUMBER,
    "sources": list,
}

PRODUCT_SCHEMA = {
    "product_id": str,
    "product_name": str,
    "product_family": str,
    "segment_id": str,
    "description": str,
    "deployment_context": list,
    "technology_tags": list,
    "customer_use_cases": list,
    "importance_note": str,
    "sources": list,
}

PEER_COMPANY_SCHEMA = {
    "peer_company": dict,
    "products": list,
}

ROUTING_DECISION_SCHEMA = {
    "profile_name": str,
    "profile_label": str,
    "support_level": str,
    "routing_mode": str,
    "confidence_label": str,
    "matched_standard_name": str,
    "matched_standard_code": str,
    "matched_standard_label": str,
    "matched_rule": str,
    "notes": list,
}

STANDARD_CLASSIFICATION_ENTRY_SCHEMA = {
    "standard_name": str,
    "standard_version": str,
    "level_name": str,
    "code": str,
    "label": str,
    "source": str,
    "source_type": str,
    "is_primary": bool,
}

INTERNAL_PROFILE_SCHEMA = {
    "profile_name": str,
    "profile_label": str,
    "classification_role": str,
    "source": str,
}

COMPANY_CLASSIFICATION_SCHEMA = {
    "company_id": str,
    "company_name": str,
    "ticker": str,
    "official_classifications": list,
    "internal_profile": dict,
    "classification_notes": list,
}

APP_DASHBOARD_SCHEMA = {
    "generated_at": str,
    "payload_version": str,
    "app_kind": str,
    "anchor_company_id": str,
    "anchor_company_name": str,
    "company_snapshot": dict,
    "peer_universe": dict,
    "comparison_hub": dict,
    "review_queue": dict,
    "source_index": list,
    "methodology": dict,
}

AGENT_JOB_SCHEMA = {
    "job_id": str,
    "company_query": str,
    "company_id": str,
    "company_name": str,
    "ticker": str,
    "status": str,
    "workflow_stage": str,
    "requested_at": str,
    "completed_at": (str, type(None)),
    "support_level": str,
    "internal_profile": str,
    "summary_headline": str,
    "summary_note": str,
    "eligible_peer_count": int,
    "comparison_count": int,
    "candidate_review_count": int,
    "needs_review_count": int,
}

MOBILE_AGENT_APP_STATE_SCHEMA = {
    "generated_at": str,
    "app_state_version": str,
    "app_kind": str,
    "agent_mode": str,
    "supported_clients": list,
    "search_prompt_placeholder": str,
    "capability_summary": dict,
    "featured_company": dict,
    "recent_jobs": list,
    "active_job": dict,
}

MOBILE_JOB_STORE_RECORD_SCHEMA = {
    "job_id": str,
    "company_query": str,
    "company_id": str,
    "company_name": str,
    "ticker": str,
    "status": str,
    "workflow_stage": str,
    "requested_at": str,
    "started_at": (str, type(None)),
    "completed_at": (str, type(None)),
    "support_level": str,
    "internal_profile": str,
    "summary_headline": str,
    "summary_note": str,
    "eligible_peer_count": int,
    "comparison_count": int,
    "candidate_review_count": int,
    "needs_review_count": int,
    "workspace_company_id": (str, type(None)),
    "error_message": str,
}

MOBILE_JOB_CREATE_REQUEST_SCHEMA = {
    "company_query": str,
}

MOBILE_JOB_CREATE_RESPONSE_SCHEMA = {
    "generated_at": str,
    "job": dict,
    "status_url": str,
    "workspace_url": (str, type(None)),
}

MOBILE_JOB_LIST_RESPONSE_SCHEMA = {
    "generated_at": str,
    "count": int,
    "jobs": list,
}

MOBILE_APP_STATE_RESPONSE_SCHEMA = {
    "generated_at": str,
    "state": dict,
}

MOBILE_WORKSPACE_RESPONSE_SCHEMA = {
    "generated_at": str,
    "company_id": str,
    "workspace": dict,
}

COMPARISON_SCHEMA = {
    "comparison_id": str,
    "anchor_company_id": str,
    "anchor_product_id": str,
    "peer_company_id": str,
    "peer_product_id": str,
    "status": str,
    "match_type": str,
    "confidence_label": str,
    "confidence_score": (int, float),
    "anchor_company_total_revenue": NULLABLE_NUMBER,
    "anchor_segment_revenue": NULLABLE_NUMBER,
    "anchor_segment_revenue_percent": NULLABLE_NUMBER,
    "anchor_product_revenue_known": bool,
    "anchor_product_revenue_value": NULLABLE_NUMBER,
    "anchor_product_revenue_proxy_level": str,
    "anchor_product_revenue_proxy_basis": str,
    "peer_company_total_revenue": NULLABLE_NUMBER,
    "peer_segment_revenue": NULLABLE_NUMBER,
    "peer_segment_revenue_percent": NULLABLE_NUMBER,
    "peer_product_revenue_known": bool,
    "peer_product_revenue_value": NULLABLE_NUMBER,
    "peer_product_revenue_proxy_level": str,
    "peer_product_revenue_proxy_basis": str,
    "product_importance_score": NULLABLE_NUMBER,
    "segment_importance_score": NULLABLE_NUMBER,
    "overall_relevance_score": NULLABLE_NUMBER,
    "rationale": list,
    "evidence": list,
    "analyst_note": str,
}

SCHEMA_REGISTRY = {
    "anchor_company": ANCHOR_COMPANY_SCHEMA,
    "segment": SEGMENT_SCHEMA,
    "product": PRODUCT_SCHEMA,
    "peer_company": PEER_COMPANY_SCHEMA,
    "routing_decision": ROUTING_DECISION_SCHEMA,
    "internal_profile": INTERNAL_PROFILE_SCHEMA,
    "standard_classification_entry": STANDARD_CLASSIFICATION_ENTRY_SCHEMA,
    "company_classification": COMPANY_CLASSIFICATION_SCHEMA,
    "app_dashboard": APP_DASHBOARD_SCHEMA,
    "agent_job": AGENT_JOB_SCHEMA,
    "mobile_agent_app_state": MOBILE_AGENT_APP_STATE_SCHEMA,
    "mobile_job_store_record": MOBILE_JOB_STORE_RECORD_SCHEMA,
    "mobile_job_create_request": MOBILE_JOB_CREATE_REQUEST_SCHEMA,
    "mobile_job_create_response": MOBILE_JOB_CREATE_RESPONSE_SCHEMA,
    "mobile_job_list_response": MOBILE_JOB_LIST_RESPONSE_SCHEMA,
    "mobile_app_state_response": MOBILE_APP_STATE_RESPONSE_SCHEMA,
    "mobile_workspace_response": MOBILE_WORKSPACE_RESPONSE_SCHEMA,
    "comparison": COMPARISON_SCHEMA,
}


def _matches_expected_type(value: Any, expected_type: Any) -> bool:
    if isinstance(expected_type, tuple):
        return any(_matches_expected_type(value, option) for option in expected_type)

    if expected_type is type(None):
        return value is None

    if expected_type is bool:
        return isinstance(value, bool)

    if expected_type is int:
        return isinstance(value, int) and not isinstance(value, bool)

    if expected_type is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    return isinstance(value, expected_type)


def _format_expected_type(expected_type: Any) -> str:
    if isinstance(expected_type, tuple):
        return " | ".join(_format_expected_type(option) for option in expected_type)

    if expected_type is type(None):
        return "None"

    return expected_type.__name__


def validate_record(
    record: Mapping[str, Any],
    schema: Mapping[str, Any],
    *,
    schema_name: str = "record",
    allow_extra_keys: bool = False,
) -> None:
    """Validate a single mapping against a frozen shallow schema."""
    missing_keys = [key for key in schema if key not in record]
    extra_keys = sorted(set(record) - set(schema)) if not allow_extra_keys else []

    type_errors = []
    for key, expected_type in schema.items():
        if key not in record:
            continue
        value = record[key]
        if not _matches_expected_type(value, expected_type):
            type_errors.append(
                f"{key}: expected {_format_expected_type(expected_type)}, "
                f"got {type(value).__name__}"
            )

    if missing_keys or extra_keys or type_errors:
        message_parts = [f"{schema_name} failed schema validation."]
        if missing_keys:
            message_parts.append(f"Missing keys: {', '.join(missing_keys)}.")
        if extra_keys:
            message_parts.append(f"Unexpected keys: {', '.join(extra_keys)}.")
        if type_errors:
            message_parts.append(f"Type mismatches: {'; '.join(type_errors)}.")
        raise ValueError(" ".join(message_parts))


def validate_records(
    records: Sequence[Mapping[str, Any]],
    schema: Mapping[str, Any],
    *,
    collection_name: str = "records",
    allow_extra_keys: bool = False,
) -> None:
    """Validate each record in a sequence against the same schema."""
    for index, record in enumerate(records):
        validate_record(
            record,
            schema,
            schema_name=f"{collection_name}[{index}]",
            allow_extra_keys=allow_extra_keys,
        )


__all__ = [
    "ANCHOR_COMPANY_SCHEMA",
    "AGENT_JOB_SCHEMA",
    "APP_DASHBOARD_SCHEMA",
    "COMPANY_CLASSIFICATION_SCHEMA",
    "COMPARISON_SCHEMA",
    "INTERNAL_PROFILE_SCHEMA",
    "MOBILE_AGENT_APP_STATE_SCHEMA",
    "MOBILE_APP_STATE_RESPONSE_SCHEMA",
    "MOBILE_JOB_CREATE_REQUEST_SCHEMA",
    "MOBILE_JOB_CREATE_RESPONSE_SCHEMA",
    "MOBILE_JOB_LIST_RESPONSE_SCHEMA",
    "MOBILE_JOB_STORE_RECORD_SCHEMA",
    "MOBILE_WORKSPACE_RESPONSE_SCHEMA",
    "PEER_COMPANY_SCHEMA",
    "PRODUCT_SCHEMA",
    "ROUTING_DECISION_SCHEMA",
    "STANDARD_CLASSIFICATION_ENTRY_SCHEMA",
    "SCHEMA_REGISTRY",
    "SEGMENT_SCHEMA",
    "validate_record",
    "validate_records",
]
