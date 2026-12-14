"""HTTP có retry + backoff theo config/sources.yaml > network_policy. Không bao giờ bịa dữ liệu khi lỗi."""
from __future__ import annotations

import logging
from typing import Any

import requests
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from logipulse.config import sources_config

log = logging.getLogger(__name__)


class SourceError(RuntimeError):
    """Nguồn dữ liệu lỗi sau khi đã retry - pipeline phải dừng nguồn đó và báo lỗi."""


class RetryableHTTP(Exception):
    pass


def _policy() -> dict[str, Any]:
    return sources_config().get("network_policy", {})


_TRANSIENT = (
    requests.ConnectionError,
    requests.Timeout,
    requests.exceptions.ChunkedEncodingError,  # phản hồi bị đứt giữa chừng
    requests.exceptions.ContentDecodingError,
)
_SESSION: requests.Session | None = None


def session() -> requests.Session:
    global _SESSION
    if _SESSION is None:
        s = requests.Session()
        s.headers["User-Agent"] = _policy().get("user_agent", "LogiPulseVN-portfolio/1.0")
        _SESSION = s
    return _SESSION


def _do_get(url: str, params: dict | None, timeout: float) -> requests.Response:
    try:
        r = session().get(url, params=params, timeout=timeout)
    except _TRANSIENT as e:
        raise RetryableHTTP(str(e)) from e
    except requests.RequestException as e:  # vd. vòng chuyển hướng, URL sai: thử lại vô ích
        raise SourceError(f"Lỗi request {url}: {e}") from e
    if r.status_code in (429, 500, 502, 503, 504):
        raise RetryableHTTP(f"HTTP {r.status_code} {url}")
    if r.status_code >= 400:
        raise SourceError(f"HTTP {r.status_code} {url}: {r.text[:300]}")
    return r


def get(url: str, params: dict | None = None) -> requests.Response:
    pol = _policy()
    retries = int(pol.get("retries", 5))
    timeout = float(pol.get("timeout_seconds", 60))
    fn = retry(
        reraise=True,
        stop=stop_after_attempt(retries),
        wait=wait_exponential(multiplier=2, min=2, max=60),
        retry=retry_if_exception_type(RetryableHTTP),
        before_sleep=before_sleep_log(log, logging.WARNING),
    )(_do_get)
    try:
        return fn(url, params, timeout)
    except RetryableHTTP as e:
        raise SourceError(f"Hết {retries} lần thử: {e}") from e


def get_json(url: str, params: dict | None = None) -> Any:
    r = get(url, params)
    try:
        data = r.json()
    except ValueError as e:
        raise SourceError(f"Phản hồi không phải JSON từ {url}") from e
    if isinstance(data, dict) and "error" in data:
        raise SourceError(f"Lỗi nguồn {url}: {data['error']}")
    return data
