import http.client
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from scripts import mobile_job_api as api, mobile_job_executor as executor, mobile_job_store as store
from scripts.utils_io import load_json, write_json


class JobStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "jobs.json"
        self.enterContext(patch.object(store, "MOBILE_JOBS_STORE_PATH", self.path))
        self.enterContext(patch.object(store, "job_template_for_company", return_value=None))

    def test_parallel_inserts_and_updates_are_not_lost(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            jobs = list(pool.map(lambda index: store.create_job_record(f"Company {index}"), range(24)))
            list(pool.map(lambda job: store.update_job_record(job["job_id"], status="running"), jobs))
        stored = store.load_job_store_records()
        self.assertEqual({job["job_id"] for job in jobs}, {job["job_id"] for job in stored})
        self.assertEqual({job["status"] for job in stored}, {"running"})

    def test_old_running_jobs_do_not_become_demo_successes(self):
        job = store.create_job_record("CIEN")
        store.update_job_record(job["job_id"], requested_at="2024-01-01T00:00:00+00:00", status="running")
        self.assertEqual(store.get_store_record(job["job_id"])["status"], "running")
        store.mark_interrupted_jobs()
        interrupted = store.get_store_record(job["job_id"])
        self.assertEqual(interrupted["status"], "failed")
        self.assertIn("restarted", interrupted["summary_note"])

    def test_generic_query_is_triaged_and_execution_errors_are_recorded(self):
        generic = store.create_job_record("Unsupported")
        executor._run_job(generic["job_id"], generic["company_id"])
        self.assertEqual(store.get_store_record(generic["job_id"])["status"], "needs_review")
        ciena = store.create_job_record("CIEN")
        with patch.object(executor, "_execute_ciena", side_effect=RuntimeError("Source failed")):
            executor._run_job(ciena["job_id"], "ciena")
        self.assertEqual(store.get_store_record(ciena["job_id"])["error_message"], "Source failed")

    def test_serialization_failure_preserves_previous_valid_json(self):
        write_json(self.path, {"jobs": []})
        with self.assertRaises(ValueError):
            write_json(self.path, {"bad": float("nan")})
        self.assertEqual(load_json(self.path), {"jobs": []})
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])


class ApiTests(unittest.TestCase):
    def request(self, request):
        class StreamSocket:
            def __init__(self):
                self.output = io.BytesIO()

            def makefile(self, *_args):
                return io.BytesIO(request)

            def sendall(self, data):
                self.output.write(data)

        class ResponseSocket:
            def makefile(self, *_args):
                return io.BytesIO(socket.output.getvalue())

        socket = StreamSocket()
        api.MobileJobApiHandler(socket, ("127.0.0.1", 1), None)
        response = http.client.HTTPResponse(ResponseSocket())
        response.begin()
        return response.status, response.read()

    def post(self, body):
        return self.request(
            f"POST /api/mobile/jobs HTTP/1.0\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body,
        )

    def test_health_not_found_and_bodyless_preflight(self):
        status, body = self.request(b"GET /health HTTP/1.0\r\n\r\n")
        self.assertEqual((status, json.loads(body)), (200, {"status": "ok"}))
        self.assertEqual(self.request(b"OPTIONS /api/mobile/jobs HTTP/1.0\r\n\r\n"), (204, b""))
        self.assertEqual(self.request(b"GET /unknown HTTP/1.0\r\n\r\n")[0], 404)

    @patch.object(api, "create_job_record")
    def test_bad_request_never_queues_a_job(self, create):
        for body in (b'{"company_query":37}', b"[]", b"\xff", b"{", b"x" * 8193):
            with self.subTest(body=body[:20]):
                self.assertEqual(self.post(body)[0], 400)
        create.assert_not_called()

    @patch.object(api, "job_create_response")
    @patch.object(api, "get_job")
    @patch.object(api, "submit_job_execution")
    @patch.object(api, "create_job_record", return_value={"job_id": "j1", "company_id": "ciena"})
    def test_valid_query_queues_once(self, create, submit, get_job, create_response):
        get_job.return_value = {"job_id": "j1"}
        create_response.return_value = {"job": get_job.return_value}
        status, body = self.post(b'{"company_query":" CIEN "}')
        self.assertEqual((status, json.loads(body)), (201, {"job": {"job_id": "j1"}}))
        create.assert_called_once_with("CIEN")
        submit.assert_called_once_with("j1", "ciena")
