import pytest
import requests

from logipulse.ingest import http


class _Resp:
    status_code = 200
    text = ""


def _session_that(*outcomes):
    calls = []

    class _Session:
        def get(self, url, params=None, timeout=None):
            calls.append(url)
            out = outcomes[min(len(calls), len(outcomes)) - 1]
            if isinstance(out, Exception):
                raise out
            return out

    return _Session(), calls


@pytest.fixture(autouse=True)
def _fast_policy(monkeypatch):
    monkeypatch.setattr(http, "_policy", lambda: {"retries": 2, "timeout_seconds": 1})
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)


def test_truncated_response_is_retried(monkeypatch):
    s, calls = _session_that(requests.exceptions.ChunkedEncodingError("cut"), _Resp())
    monkeypatch.setattr(http, "session", lambda: s)
    assert http.get("https://example.invalid").status_code == 200
    assert len(calls) == 2


def test_other_request_errors_become_source_error(monkeypatch):
    s, calls = _session_that(requests.exceptions.TooManyRedirects("loop"))
    monkeypatch.setattr(http, "session", lambda: s)
    with pytest.raises(http.SourceError):
        http.get("https://example.invalid")
    assert len(calls) == 1
