"""Background execution for local mobile API jobs."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import threading

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.build_company_anchor import build_company_anchor
from scripts.build_full_pipeline import run_full_pipeline
from scripts.build_mobile_agent_state import build_mobile_agent_state
from scripts.build_robinhood_anchor import build_robinhood_anchor
from scripts.config import company_fetch_cache_dir, company_source_inventory_path
from scripts.mobile_job_store import job_template_for_company, update_job_record
# The local runners publish to shared output paths.
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mobile-job")
_ACTIVE_JOBS: set[str] = set()
_ACTIVE_JOBS_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def submit_job_execution(job_id: str, company_id: str) -> None:
    with _ACTIVE_JOBS_LOCK:
        if job_id in _ACTIVE_JOBS:
            return
        _ACTIVE_JOBS.add(job_id)
    _EXECUTOR.submit(_run_job, job_id, company_id)


def _run_job(job_id: str, company_id: str) -> None:
    try:
        _execute_job(job_id, company_id)
    except Exception as exc:  # pragma: no cover - defensive backend path
        update_job_record(
            job_id,
            status="failed",
            workflow_stage="failed",
            completed_at=_now_iso(),
            summary_headline=f"{company_id} job failed.",
            summary_note=(
                "The local backend hit an exception while running the pipeline. "
                "Check the error message before retrying."
            ),
            error_message=str(exc),
            needs_review_count=1,
        )
    finally:
        with _ACTIVE_JOBS_LOCK:
            _ACTIVE_JOBS.discard(job_id)


def _execute_job(job_id: str, company_id: str) -> None:
    if company_id == "ciena":
        _execute_ciena(job_id)
        return
    if company_id == "robinhood":
        _execute_robinhood(job_id)
        return
    if company_id == "cisco":
        _execute_cisco(job_id)
        return
    _execute_generic_pending(job_id, company_id)


def _execute_ciena(job_id: str) -> None:
    update_job_record(
        job_id,
        status="running",
        workflow_stage="source_discovery",
        started_at=_now_iso(),
        summary_headline="Running full pipeline for Ciena.",
        summary_note=(
            "The backend is rebuilding the anchor company, peer universe, comparison "
            "records, and app payload."
        ),
        error_message="",
    )
    update_job_record(
        job_id,
        workflow_stage="comparison_generation",
        summary_note=(
            "The backend is generating comparable peers and product-level comparison records."
        ),
    )
    run_full_pipeline(refresh=False, fail_fast=False, skip_sec_public_check=False, sync_assets=False)
    template = job_template_for_company("ciena")
    if template is None:
        raise RuntimeError("Ciena template missing after pipeline run.")
    _complete_from_template(job_id, template, workspace_company_id="ciena")


def _execute_robinhood(job_id: str) -> None:
    update_job_record(
        job_id,
        status="running",
        workflow_stage="anchor_extraction",
        started_at=_now_iso(),
        summary_headline="Building Robinhood anchor profile.",
        summary_note=(
            "The backend is extracting the Robinhood company profile from cached official sources."
        ),
        error_message="",
    )
    build_robinhood_anchor(refresh=False, fail_fast=False)
    build_mobile_agent_state()
    template = job_template_for_company("robinhood")
    if template is None:
        raise RuntimeError("Robinhood template missing after anchor build.")
    _complete_from_template(job_id, template)


def _execute_cisco(job_id: str) -> None:
    update_job_record(
        job_id,
        status="running",
        workflow_stage="anchor_extraction",
        started_at=_now_iso(),
        summary_headline="Building Cisco anchor profile.",
        summary_note=(
            "The backend is using the existing Cisco source inventory and cached documents "
            "to build the anchor-company profile."
        ),
        error_message="",
    )
    build_company_anchor(
        company_id="cisco",
        company_name="Cisco Systems",
        ticker="CSCO",
        official_domains=["cisco.com"],
        source_inventory_path=company_source_inventory_path("cisco"),
        fetch_cache_dir=company_fetch_cache_dir("cisco"),
        refresh=False,
        fail_fast=False,
    )
    build_mobile_agent_state()
    template = job_template_for_company("cisco")
    if template is None:
        raise RuntimeError("Cisco template missing after anchor build.")
    _complete_from_template(job_id, template)


def _execute_generic_pending(job_id: str, company_id: str) -> None:
    update_job_record(
        job_id,
        status="needs_review",
        workflow_stage="manual_triage",
        started_at=_now_iso(),
        completed_at=_now_iso(),
        summary_headline=f"{company_id or 'company'} needs profile setup.",
        summary_note=(
            "This request reached the backend successfully, but there is no supported "
            "real execution path for it yet. Add a new industry/company runner next."
        ),
        support_level="generic",
        internal_profile="Generic / Pending",
        needs_review_count=1,
        error_message="",
    )


def _complete_from_template(
    job_id: str,
    template: dict,
    *,
    workspace_company_id: str | None = None,
) -> None:
    update_job_record(
        job_id,
        company_name=template["company_name"],
        ticker=template["ticker"],
        status=template["status"],
        workflow_stage=template["workflow_stage"],
        completed_at=_now_iso(),
        support_level=template["support_level"],
        internal_profile=template["internal_profile"],
        summary_headline=template["summary_headline"],
        summary_note=template["summary_note"],
        eligible_peer_count=template["eligible_peer_count"],
        comparison_count=template["comparison_count"],
        candidate_review_count=template["candidate_review_count"],
        needs_review_count=template["needs_review_count"],
        workspace_company_id=workspace_company_id,
        error_message="",
    )
