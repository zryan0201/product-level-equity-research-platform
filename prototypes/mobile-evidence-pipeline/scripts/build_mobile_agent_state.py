"""Build a mobile-app-ready state payload for the Flutter client."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.config import (
    APP_PAYLOAD_PATH,
    BASE_DIR,
    MOBILE_AGENT_STATE_PATH,
    company_master_path,
    company_routing_path,
)
from scripts.schemas import (
    AGENT_JOB_SCHEMA,
    MOBILE_AGENT_APP_STATE_SCHEMA,
    validate_record,
    validate_records,
)
from scripts.utils_io import load_json, write_json


def _iso_from_path(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_completed_job_from_payload(app_payload: dict) -> dict:
    company = app_payload["company_snapshot"]
    routing = company["routing_decision"]
    review_queue = app_payload["review_queue"]
    comparison_hub = app_payload["comparison_hub"]
    generated_at = app_payload["generated_at"]
    company_name = company["name"]

    return {
        "job_id": f"job_{company['company_id']}_comparison_ready",
        "company_query": company_name,
        "company_id": company["company_id"],
        "company_name": company_name,
        "ticker": company["ticker"],
        "status": "completed",
        "workflow_stage": "comparison_ready",
        "requested_at": generated_at,
        "completed_at": generated_at,
        "support_level": routing["support_level"],
        "internal_profile": routing["profile_label"],
        "summary_headline": f"{company_name} workspace is ready for analyst review.",
        "summary_note": (
            f"{comparison_hub['comparison_count']} comparisons were generated and "
            f"{review_queue['needs_review_count']} remain in the review queue."
        ),
        "eligible_peer_count": app_payload["peer_universe"]["eligible_company_count"],
        "comparison_count": comparison_hub["comparison_count"],
        "candidate_review_count": review_queue["candidate_for_review_count"],
        "needs_review_count": review_queue["needs_review_count"],
    }


def _build_anchor_only_job(
    *,
    company_id: str,
    company_name: str,
    ticker: str,
    description: str,
    routing: dict,
    source_path: Path,
) -> dict:
    generated_at = _iso_from_path(source_path)
    return {
        "job_id": f"job_{company_id}_anchor_ready",
        "company_query": company_name,
        "company_id": company_id,
        "company_name": company_name,
        "ticker": ticker,
        "status": "completed_anchor_only",
        "workflow_stage": "anchor_extracted",
        "requested_at": generated_at,
        "completed_at": generated_at,
        "support_level": routing["support_level"],
        "internal_profile": routing["profile_label"],
        "summary_headline": f"{company_name} anchor extraction completed.",
        "summary_note": (
            f"{description[:140].rstrip()}..." if len(description) > 140 else description
        ),
        "eligible_peer_count": 0,
        "comparison_count": 0,
        "candidate_review_count": 0,
        "needs_review_count": 0,
    }


def _load_company_anchor_job(company_id: str) -> dict | None:
    master_path = company_master_path(company_id)
    routing_path = company_routing_path(company_id)
    try:
        master = load_json(master_path)
        routing = load_json(routing_path)
    except FileNotFoundError:
        return None
    return _build_anchor_only_job(
        company_id=master["company_id"],
        company_name=master["name"],
        ticker=master["ticker"],
        description=master["description"],
        routing=routing,
        source_path=master_path,
    )


def build_mobile_agent_state(
    *,
    output_path: str | Path = MOBILE_AGENT_STATE_PATH,
) -> dict:
    """Aggregate current pipeline outputs into a mobile-app-ready state payload."""
    app_payload = load_json(APP_PAYLOAD_PATH)
    featured_job = _build_completed_job_from_payload(app_payload)
    recent_jobs = [featured_job]
    for company_id in ("robinhood", "cisco"):
        job = _load_company_anchor_job(company_id)
        if job is not None:
            recent_jobs.append(job)

    validate_records(recent_jobs, AGENT_JOB_SCHEMA, collection_name="recent_jobs")

    state = {
        "generated_at": _now_iso(),
        "app_state_version": "1.0",
        "app_kind": "mobile_agent_workspace",
        "agent_mode": "backend_orchestrated",
        "supported_clients": ["ios", "android", "macos"],
        "search_prompt_placeholder": (
            "Search a public company like Robinhood, Cisco, or Ciena"
        ),
        "capability_summary": {
            "mobile_role": (
                "Collect company requests, display job progress, and surface review-ready "
                "comparison outputs."
            ),
            "backend_role": (
                "Run source discovery, anchor extraction, peer filtering, and payload assembly."
            ),
            "agent_role": (
                "Decide which official sources to use, call tools, and escalate low-confidence "
                "results into review queues."
            ),
        },
        "featured_company": {
            "company_id": app_payload["anchor_company_id"],
            "name": app_payload["anchor_company_name"],
            "ticker": app_payload["company_snapshot"]["ticker"],
            "profile_label": app_payload["company_snapshot"]["routing_decision"][
                "profile_label"
            ],
            "support_level": app_payload["company_snapshot"]["routing_decision"][
                "support_level"
            ],
            "summary": app_payload["company_snapshot"]["description"],
            "active_payload_path": APP_PAYLOAD_PATH.relative_to(BASE_DIR).as_posix(),
            "app_payload": app_payload,
        },
        "recent_jobs": recent_jobs,
        "active_job": featured_job,
    }
    validate_record(
        state,
        MOBILE_AGENT_APP_STATE_SCHEMA,
        schema_name="mobile_agent_app_state",
    )
    write_json(output_path, state)
    return state


def main() -> None:
    state = build_mobile_agent_state()
    print("Wrote mobile agent app state:")
    print(MOBILE_AGENT_STATE_PATH)
    print("Featured company:", state["featured_company"]["name"])
    print("Recent jobs:", len(state["recent_jobs"]))


if __name__ == "__main__":
    main()
