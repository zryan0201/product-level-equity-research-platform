"""Serve a lightweight local mobile job API for the Flutter app."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlparse

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.build_mobile_agent_state import build_mobile_agent_state
from scripts.mobile_job_executor import submit_job_execution
from scripts.mobile_job_store import (
    build_app_state_view,
    create_job_record,
    get_job,
    job_create_response,
    job_list_response,
    mark_interrupted_jobs,
    workspace_response,
)
from scripts.schemas import MOBILE_APP_STATE_RESPONSE_SCHEMA, validate_record


class MobileJobApiHandler(BaseHTTPRequestHandler):
    server_version = "FullPipelineMobileAPI/0.1"

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send_json(HTTPStatus.NO_CONTENT, {})

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if path == "/api/mobile/app-state":
            state = build_app_state_view()
            response = {
                "generated_at": state["generated_at"],
                "state": state,
            }
            validate_record(
                response,
                MOBILE_APP_STATE_RESPONSE_SCHEMA,
                schema_name="mobile_app_state_response",
            )
            self._send_json(HTTPStatus.OK, response)
            return

        if path == "/api/mobile/jobs":
            self._send_json(HTTPStatus.OK, job_list_response())
            return

        if path.startswith("/api/mobile/jobs/"):
            job_id = path.split("/")[-1]
            job = get_job(job_id)
            if job is None:
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": f"Unknown job id: {job_id}"},
                )
                return
            self._send_json(
                HTTPStatus.OK,
                {
                    "generated_at": state_timestamp(),
                    "job": job,
                },
            )
            return

        if path.startswith("/api/mobile/companies/") and path.endswith("/workspace"):
            company_id = path.split("/")[-2]
            workspace = workspace_response(company_id)
            if workspace is None:
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {
                        "error": (
                            f"No comparison-ready workspace is available yet for {company_id}."
                        )
                    },
                )
                return
            self._send_json(HTTPStatus.OK, workspace)
            return

        self._send_json(
            HTTPStatus.NOT_FOUND,
            {"error": f"Unknown endpoint: {path}"},
        )

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path != "/api/mobile/jobs":
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": f"Unknown endpoint: {path}"},
            )
            return

        try:
            payload = self._read_json_body()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        company_query = payload.get("company_query")
        if not isinstance(company_query, str) or not company_query.strip() or len(company_query) > 240:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "company_query must be a non-empty string of up to 240 characters."},
            )
            return

        record = create_job_record(company_query.strip())
        submit_job_execution(record["job_id"], record["company_id"])
        job = get_job(record["job_id"])
        if job is None:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Job could not be created."},
            )
            return
        self._send_json(HTTPStatus.CREATED, job_create_response(job))

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return

    def _read_json_body(self) -> dict:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid Content-Length.") from exc
        if not 0 < content_length <= 8192:
            raise ValueError("Expected a JSON body no larger than 8192 bytes.")
        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError("Expected a valid UTF-8 JSON body.") from exc
        if isinstance(payload, dict):
            return payload
        raise ValueError("Expected a JSON object.")

    def _send_json(self, status: HTTPStatus, payload: dict) -> None:
        encoded = b"" if status == HTTPStatus.NO_CONTENT else json.dumps(
            payload, indent=2, ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(encoded)

def state_timestamp() -> str:
    return datetime.now(UTC).isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", type=int, default=8010, help="Port to bind.")
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="Print one current app-state snapshot instead of serving HTTP.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.snapshot:
        build_mobile_agent_state()
        payload = build_app_state_view()
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    server = ThreadingHTTPServer((args.host, args.port), MobileJobApiHandler)
    print(f"Mobile job API listening on http://{args.host}:{args.port}")
    print("Endpoints:")
    print("  GET  /health")
    print("  GET  /api/mobile/app-state")
    print("  GET  /api/mobile/jobs")
    print("  POST /api/mobile/jobs")
    print("  GET  /api/mobile/jobs/{job_id}")
    print("  GET  /api/mobile/companies/{company_id}/workspace")
    try:
        mark_interrupted_jobs()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
