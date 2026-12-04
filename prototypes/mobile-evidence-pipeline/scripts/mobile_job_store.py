"""File-backed local job store and derived mobile API views."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import re
import threading
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import APP_PAYLOAD_PATH, MOBILE_AGENT_STATE_PATH, MOBILE_JOBS_STORE_PATH
from scripts.schemas import (
    AGENT_JOB_SCHEMA,
    MOBILE_AGENT_APP_STATE_SCHEMA,
    MOBILE_JOB_CREATE_RESPONSE_SCHEMA,
    MOBILE_JOB_LIST_RESPONSE_SCHEMA,
    MOBILE_JOB_STORE_RECORD_SCHEMA,
    MOBILE_WORKSPACE_RESPONSE_SCHEMA,
    validate_record,
    validate_records,
)
from scripts.utils_io import load_json, write_json

_STORE_LOCK = threading.RLock()

_KNOWN_ALIASES = {
    "ciena": "ciena",
    "cien": "ciena",
    "robinhood": "robinhood",
    "hood": "robinhood",
    "cisco": "cisco",
    "csco": "cisco",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "company"


def _load_base_state() -> dict[str, Any]:
    return load_json(MOBILE_AGENT_STATE_PATH)


def _load_workspace_payload() -> dict[str, Any]:
    return load_json(APP_PAYLOAD_PATH)


def _job_templates_by_company(base_state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    templates: dict[str, dict[str, Any]] = {}
    for record in base_state.get("recent_jobs", []):
        templates[record["company_id"]] = deepcopy(record)
    active = base_state.get("active_job")
    if isinstance(active, dict) and active.get("company_id"):
        templates[active["company_id"]] = deepcopy(active)
    return templates


def job_template_for_company(company_id: str) -> dict[str, Any] | None:
    templates = _job_templates_by_company(_load_base_state())
    template = templates.get(company_id)
    if template is None:
        return None
    validate_record(template, AGENT_JOB_SCHEMA, schema_name=f"template_{company_id}")
    return template


def _ensure_store_file() -> None:
    if MOBILE_JOBS_STORE_PATH.exists():
        return
    write_json(MOBILE_JOBS_STORE_PATH, {"jobs": []})


def _normalize_legacy_record(record: dict[str, Any]) -> dict[str, Any]:
    if "status" in record and "requested_at" in record:
        normalized = {
            "job_id": record.get("job_id", ""),
            "company_query": record.get("company_query", ""),
            "company_id": record.get("company_id", ""),
            "company_name": record.get("company_name", ""),
            "ticker": record.get("ticker", ""),
            "status": record.get("status", "queued"),
            "workflow_stage": record.get("workflow_stage", "queued"),
            "requested_at": record.get("requested_at", _now_iso()),
            "started_at": record.get("started_at"),
            "completed_at": record.get("completed_at"),
            "support_level": record.get("support_level", "generic"),
            "internal_profile": record.get("internal_profile", "Generic / Pending"),
            "summary_headline": record.get("summary_headline", ""),
            "summary_note": record.get("summary_note", ""),
            "eligible_peer_count": int(record.get("eligible_peer_count", 0) or 0),
            "comparison_count": int(record.get("comparison_count", 0) or 0),
            "candidate_review_count": int(record.get("candidate_review_count", 0) or 0),
            "needs_review_count": int(record.get("needs_review_count", 0) or 0),
            "workspace_company_id": record.get("workspace_company_id"),
            "error_message": record.get("error_message", ""),
        }
        validate_record(
            normalized,
            MOBILE_JOB_STORE_RECORD_SCHEMA,
            schema_name="normalized_job_store_record",
        )
        return normalized

    company_query = str(record.get("company_query", "")).strip()
    company_id = str(record.get("company_id", "")).strip()
    requested_at = str(record.get("created_at", "") or _now_iso())
    template = job_template_for_company(company_id)
    company_name = template["company_name"] if template else company_query
    ticker = template["ticker"] if template else ""
    support_level = template["support_level"] if template else "generic"
    internal_profile = template["internal_profile"] if template else "Generic / Pending"
    normalized = {
        "job_id": record.get("job_id", f"job_{company_id or 'company'}_legacy"),
        "company_query": company_query,
        "company_id": company_id,
        "company_name": company_name,
        "ticker": ticker,
        "status": "needs_review",
        "workflow_stage": "manual_triage",
        "requested_at": requested_at,
        "started_at": None,
        "completed_at": None,
        "support_level": support_level,
        "internal_profile": internal_profile,
        "summary_headline": f"Legacy job for {company_name or company_query} needs review.",
        "summary_note": (
            "This earlier demo record has no execution history. Submit a new job to run research."
        ),
        "eligible_peer_count": 0,
        "comparison_count": 0,
        "candidate_review_count": 0,
        "needs_review_count": 1,
        "workspace_company_id": None,
        "error_message": "",
    }
    validate_record(
        normalized,
        MOBILE_JOB_STORE_RECORD_SCHEMA,
        schema_name="migrated_job_store_record",
    )
    return normalized


def load_job_store_records() -> list[dict[str, Any]]:
    with _STORE_LOCK:
        _ensure_store_file()
        payload = load_json(MOBILE_JOBS_STORE_PATH)
        jobs = payload.get("jobs", [])
        if not isinstance(jobs, list):
            jobs = []
        normalized_jobs = [_normalize_legacy_record(record) for record in jobs]
        validate_records(
            normalized_jobs,
            MOBILE_JOB_STORE_RECORD_SCHEMA,
            collection_name="job_store",
        )
        if normalized_jobs != jobs:
            write_json(MOBILE_JOBS_STORE_PATH, {"jobs": normalized_jobs})
        return normalized_jobs


def save_job_store_records(records: list[dict[str, Any]]) -> None:
    validate_records(records, MOBILE_JOB_STORE_RECORD_SCHEMA, collection_name="job_store")
    with _STORE_LOCK:
        write_json(MOBILE_JOBS_STORE_PATH, {"jobs": records})


def resolve_company_query(company_query: str) -> tuple[str, str]:
    normalized = company_query.strip()
    canonical = _KNOWN_ALIASES.get(normalized.lower(), _slugify(normalized))
    return normalized, canonical


def _queued_record_for_query(company_query: str) -> dict[str, Any]:
    normalized_query, company_id = resolve_company_query(company_query)
    template = job_template_for_company(company_id)
    requested_at = _now_iso()
    company_name = template["company_name"] if template else normalized_query
    ticker = template["ticker"] if template else ""
    support_level = template["support_level"] if template else "generic"
    internal_profile = template["internal_profile"] if template else "Generic / Pending"
    record = {
        "job_id": f"job_{company_id}_{_now().strftime('%Y%m%d%H%M%S%f')}",
        "company_query": normalized_query,
        "company_id": company_id,
        "company_name": company_name,
        "ticker": ticker,
        "status": "queued",
        "workflow_stage": "queued",
        "requested_at": requested_at,
        "started_at": None,
        "completed_at": None,
        "support_level": support_level,
        "internal_profile": internal_profile,
        "summary_headline": f"Agent run queued for {company_name}.",
        "summary_note": (
            "Waiting for the backend agent to start. The first real step will be "
            "source discovery and official-document selection."
        ),
        "eligible_peer_count": 0,
        "comparison_count": 0,
        "candidate_review_count": 0,
        "needs_review_count": 0,
        "workspace_company_id": "ciena" if company_id == "ciena" else None,
        "error_message": "",
    }
    validate_record(record, MOBILE_JOB_STORE_RECORD_SCHEMA, schema_name="queued_job_record")
    return record


def create_job_record(company_query: str) -> dict[str, Any]:
    record = _queued_record_for_query(company_query)
    with _STORE_LOCK:
        records = load_job_store_records()
        records.insert(0, record)
        save_job_store_records(records)
    return record


def update_job_record(job_id: str, **changes: Any) -> dict[str, Any]:
    with _STORE_LOCK:
        records = load_job_store_records()
        for index, record in enumerate(records):
            if record["job_id"] != job_id:
                continue
            updated = {**record, **changes}
            validate_record(
                updated,
                MOBILE_JOB_STORE_RECORD_SCHEMA,
                schema_name=f"job_store_record[{job_id}]",
            )
            records[index] = updated
            save_job_store_records(records)
            return updated
    raise KeyError(f"Unknown job id: {job_id}")


def mark_interrupted_jobs() -> None:
    """Recover abandoned work only when a new single-process worker starts."""
    with _STORE_LOCK:
        records = load_job_store_records()
        interrupted = [record for record in records if record["status"] in {"queued", "running"}]
        for record in interrupted:
            record.update(
                status="failed",
                workflow_stage="failed",
                completed_at=_now_iso(),
                summary_headline="Research run was interrupted.",
                summary_note="The server restarted before this run finished. Submit it again to retry.",
                error_message="Local worker restarted.",
                needs_review_count=1,
            )
        if interrupted:
            save_job_store_records(records)


def get_store_record(job_id: str) -> dict[str, Any] | None:
    for record in load_job_store_records():
        if record["job_id"] == job_id:
            return record
    return None


def public_job_from_record(record: dict[str, Any]) -> dict[str, Any]:
    public_job = {
        "job_id": record["job_id"],
        "company_query": record["company_query"],
        "company_id": record["company_id"],
        "company_name": record["company_name"],
        "ticker": record["ticker"],
        "status": record["status"],
        "workflow_stage": record["workflow_stage"],
        "requested_at": record["requested_at"],
        "completed_at": record["completed_at"],
        "support_level": record["support_level"],
        "internal_profile": record["internal_profile"],
        "summary_headline": record["summary_headline"],
        "summary_note": record["summary_note"],
        "eligible_peer_count": record["eligible_peer_count"],
        "comparison_count": record["comparison_count"],
        "candidate_review_count": record["candidate_review_count"],
        "needs_review_count": record["needs_review_count"],
    }
    validate_record(public_job, AGENT_JOB_SCHEMA, schema_name="public_job")
    return public_job


def list_jobs() -> list[dict[str, Any]]:
    jobs = [public_job_from_record(record) for record in load_job_store_records()]
    jobs.sort(key=lambda item: item["requested_at"], reverse=True)
    validate_records(jobs, AGENT_JOB_SCHEMA, collection_name="jobs")
    return jobs


def get_job(job_id: str) -> dict[str, Any] | None:
    record = get_store_record(job_id)
    if record is None:
        return None
    return public_job_from_record(record)


def build_app_state_view() -> dict[str, Any]:
    base_state = deepcopy(_load_base_state())
    live_jobs = list_jobs()
    live_company_ids = {job["company_id"] for job in live_jobs}
    retained_base_jobs = [
        job
        for job in base_state.get("recent_jobs", [])
        if job["company_id"] not in live_company_ids
    ]
    base_state["recent_jobs"] = live_jobs + retained_base_jobs
    if live_jobs:
        base_state["active_job"] = live_jobs[0]
    validate_record(
        base_state,
        MOBILE_AGENT_APP_STATE_SCHEMA,
        schema_name="mobile_agent_app_state_view",
    )
    return base_state


def job_create_response(job: dict[str, Any]) -> dict[str, Any]:
    response = {
        "generated_at": _now_iso(),
        "job": job,
        "status_url": f"/api/mobile/jobs/{job['job_id']}",
        "workspace_url": (
            f"/api/mobile/companies/{job['company_id']}/workspace"
            if job["company_id"] == "ciena"
            else None
        ),
    }
    validate_record(
        response,
        MOBILE_JOB_CREATE_RESPONSE_SCHEMA,
        schema_name="mobile_job_create_response",
    )
    return response


def job_list_response() -> dict[str, Any]:
    jobs = list_jobs()
    response = {
        "generated_at": _now_iso(),
        "count": len(jobs),
        "jobs": jobs,
    }
    validate_record(
        response,
        MOBILE_JOB_LIST_RESPONSE_SCHEMA,
        schema_name="mobile_job_list_response",
    )
    return response


def workspace_response(company_id: str) -> dict[str, Any] | None:
    if company_id != "ciena":
        return None
    response = {
        "generated_at": _now_iso(),
        "company_id": company_id,
        "workspace": _load_workspace_payload(),
    }
    validate_record(
        response,
        MOBILE_WORKSPACE_RESPONSE_SCHEMA,
        schema_name="mobile_workspace_response",
    )
    return response
