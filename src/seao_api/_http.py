"""HTTP plumbing shared by every client: session, rate limit, retries."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests

from . import config
from .exceptions import NotFoundError

logger = logging.getLogger(__name__)

API_BASE = "https://api.seao.gouv.qc.ca/prod/api"

#: Statuses retried with backoff. 500 is not in the list: SEAO answers 500 for
#: requests it cannot handle (e.g. too many keywords), and retrying won't help.
RETRY_STATUSES = frozenset({429, 502, 503, 504})
MAX_BACKOFF_SECONDS = 300.0


class RateLimiter:
    """Spaces out requests: at most ``requests_per_second`` calls to
    :meth:`wait` return per second. Thread-safe, so one instance can be
    shared by several clients running in parallel threads.

    The SEAO API answers HTTP 429 (Too Many Requests) when called too fast.
    It sends no rate-limit headers, so the exact limit is unknown.
    """

    def __init__(self, requests_per_second: float):
        if not requests_per_second > 0:
            raise ValueError("requests_per_second must be > 0")
        self.requests_per_second = float(requests_per_second)
        self.interval = 1.0 / self.requests_per_second
        self._lock = threading.Lock()
        self._next = time.monotonic()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next)
            self._next = slot + self.interval
        if slot > now:
            time.sleep(slot - now)

    def __repr__(self) -> str:
        return f"RateLimiter(requests_per_second={self.requests_per_second:g})"


_shared_lock = threading.Lock()
_shared_limiter: RateLimiter | None = None


def shared_rate_limiter() -> RateLimiter:
    """The process-wide limiter used by clients that get no limiter of their
    own. It follows ``seao_api.configure(requests_per_second=...)``."""
    global _shared_limiter
    rate = config.requests_per_second()
    with _shared_lock:
        if _shared_limiter is None or _shared_limiter.requests_per_second != rate:
            _shared_limiter = RateLimiter(rate)
        return _shared_limiter


def new_session(user_agent: str | None = None) -> requests.Session:
    """A ``requests.Session`` that identifies this library honestly."""
    session = requests.Session()
    session.headers.update({
        "Accept": "application/json",
        "User-Agent": user_agent or config.user_agent(),
    })
    return session


class BaseClient:
    """Common base of the SEAO API clients.

    Args:
        timeout: Seconds before one HTTP request times out (default:
            ``seao_api.configure(timeout=...)``, else 30).
        rate_limiter: Limiter applied before every request. Defaults to the
            process-wide limiter (2 requests/s unless configured), shared by
            every client, so several clients together stay polite.
        max_retries: Retries on HTTP 429/502/503/504, a dropped connection or
            a timeout.
        backoff: First wait before a retry, in seconds, doubled at each
            attempt (capped at 5 minutes). A ``Retry-After`` header wins.
        user_agent: ``User-Agent`` header (default: ``seao-api/<version>``).
    """

    def __init__(
        self,
        timeout: float | None = None,
        rate_limiter: RateLimiter | None = None,
        max_retries: int = 5,
        backoff: float = 30.0,
        user_agent: str | None = None,
    ):
        self.timeout = timeout if timeout is not None else config.timeout()
        self.rate_limiter = rate_limiter if rate_limiter is not None else shared_rate_limiter()
        self.max_retries = max_retries
        self.backoff = backoff
        self._session = new_session(user_agent)

    # --------------------------------------------------------------- requests

    def _request(self, url: str, params: dict[str, Any] | None = None) -> requests.Response:
        """GET with rate limit and retries. Returns the last response."""
        resp: requests.Response | None = None
        for attempt in range(self.max_retries + 1):
            self.rate_limiter.wait()
            try:
                resp = self._session.get(url, params=params, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as exc:
                if attempt == self.max_retries:
                    raise
                delay = self._backoff(attempt)
                logger.warning("%s on %s; retrying in %.0f s", type(exc).__name__, url, delay)
                time.sleep(delay)
                continue
            if resp.status_code not in RETRY_STATUSES or attempt == self.max_retries:
                break
            delay = self._retry_after(resp) or self._backoff(attempt)
            logger.warning("HTTP %s on %s; retrying in %.0f s", resp.status_code, url, delay)
            time.sleep(delay)
        assert resp is not None
        return resp

    def _get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        not_found: type[NotFoundError] = NotFoundError,
        what: str = "",
    ) -> Any:
        """GET ``url`` and return the unwrapped ``apiData`` of the response.

        Every SEAO response is wrapped as ``{"apiData": ..., "messages": ...,
        "redirectTo": ...}``. HTTP 404 raises ``not_found``; other errors raise
        ``requests.HTTPError``.
        """
        resp = self._request(url, params)
        if resp.status_code == 404:
            raise not_found(f"{what or url} not found (HTTP 404)")
        resp.raise_for_status()
        body = resp.json()
        return body.get("apiData", body) if isinstance(body, dict) else body

    def _backoff(self, attempt: int) -> float:
        return min(self.backoff * 2**attempt, MAX_BACKOFF_SECONDS)

    @staticmethod
    def _retry_after(resp: requests.Response) -> float | None:
        value = resp.headers.get("Retry-After", "").strip()
        return min(float(value), MAX_BACKOFF_SECONDS) if value.isdigit() else None

    # -------------------------------------------------------------- lifecycle

    def close(self) -> None:
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
