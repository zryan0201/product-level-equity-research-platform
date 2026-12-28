from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

import run_local


def test_check_waits_for_container_listener(monkeypatch):
    request = Mock(side_effect=[ConnectionResetError(), BytesIO(b"ready")])
    monkeypatch.setattr(run_local.HTTP, "open", request)
    monkeypatch.setattr(run_local.time, "sleep", lambda _: None)
    assert run_local.ready("http://127.0.0.1:8099/health") == b"ready"
    assert request.call_count == 2


def test_check_rejects_http_errors_without_retry(monkeypatch):
    url = "http://127.0.0.1:8099/health"
    request = Mock(side_effect=HTTPError(url, 500, "unhealthy", {}, None))
    monkeypatch.setattr(run_local.HTTP, "open", request)
    with pytest.raises(RuntimeError, match="500"):
        run_local.ready(url)
    assert request.call_count == 1
