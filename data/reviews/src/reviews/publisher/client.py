"""HTTP client for the reviews publishing API.

Only ``POST /api/v1/reviews`` is used. Requests are authenticated with the
``x-api-key`` header and sent in batches of at most 200 reviews, which is the
all-or-nothing limit enforced by the API.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterable, Sequence
from typing import Any

import requests

BATCH_SIZE = 200
RETRYABLE_STATUS = frozenset({429})
DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_BACKOFF_SECONDS = 1.0
DEFAULT_MAX_BACKOFF_SECONDS = 30.0


class ReviewsApiError(RuntimeError):
    """Raised when the reviews API rejects a request."""

    def __init__(
        self,
        method: str,
        path: str,
        status: int | None,
        body: str,
        *,
        cause: Exception | None = None,
    ) -> None:
        self.method = method
        self.path = path
        self.status = status
        self.body = body
        message = f"{method} {path} failed"
        if status is not None:
            message += f" with HTTP {status}"
        if body:
            message += f": {body[:500]}"
        super().__init__(message)
        if cause is not None:
            self.__cause__ = cause


class ProfessorAmbiguousApiError(ReviewsApiError):
    """Raised on ``409 ProfessorAmbiguousError`` responses.

    The run must stop: the caller has to disambiguate the professor and retry
    with a concrete ``professorId``.
    """

    def __init__(
        self,
        method: str,
        path: str,
        body: str,
        candidates: Sequence[dict[str, Any]],
    ) -> None:
        self.candidates = [dict(candidate) for candidate in candidates]
        super().__init__(method, path, 409, body)


def _api_base_url() -> str:
    raw = os.environ.get("API_BASE_URL", "").strip().rstrip("/")
    if not raw:
        message = "API_BASE_URL is required to publish reviews"
        raise ValueError(message)
    if raw.endswith("/api/v1"):
        return raw
    if raw.endswith("/api"):
        return f"{raw}/v1"
    return f"{raw}/api/v1"


def _api_key() -> str:
    key = os.environ.get("CLAUSTRUM_API_KEY", "").strip()
    if not key:
        message = "CLAUSTRUM_API_KEY is required to publish reviews"
        raise ValueError(message)
    return key


def chunked(items: Sequence[Any], size: int = BATCH_SIZE) -> Iterable[list[Any]]:
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def _is_retryable(status: int) -> bool:
    return status in RETRYABLE_STATUS or status >= 500


def _json_body(response: requests.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def _find_candidates(payload: Any) -> list[dict[str, Any]]:
    """Find a ``candidates`` array in the error payload, wherever it lives."""
    if isinstance(payload, list):
        if all(isinstance(item, dict) for item in payload):
            return [dict(item) for item in payload]
        return []
    if not isinstance(payload, dict):
        return []
    candidates = payload.get("candidates")
    if isinstance(candidates, list) and all(isinstance(item, dict) for item in candidates):
        return [dict(item) for item in candidates]
    for value in payload.values():
        found = _find_candidates(value)
        if found:
            return found
    return []


def _error_body(response: requests.Response) -> str:
    try:
        return json.dumps(response.json(), ensure_ascii=False)
    except ValueError:
        return response.text


class ReviewsApiClient:
    """Thin ``requests`` wrapper with batching and exponential retries."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: tuple[float, float] = (15.0, 120.0),
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS,
    ) -> None:
        self.base_url = (base_url or _api_base_url()).rstrip("/")
        self.session = requests.Session()
        self.session.headers.update(
            {
                "accept": "application/json",
                "content-type": "application/json",
                "x-api-key": api_key or _api_key(),
            }
        )
        self.timeout = timeout
        self.max_attempts = max(1, max_attempts)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self.max_backoff_seconds = max(0.0, max_backoff_seconds)

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> ReviewsApiClient:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: Any = None,
    ) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self.session.request(
                    method,
                    url,
                    json=payload,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                if attempt < self.max_attempts:
                    delay = min(
                        self.backoff_seconds * (2 ** (attempt - 1)),
                        self.max_backoff_seconds,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise ReviewsApiError(method, path, None, str(exc), cause=exc) from exc

            status = response.status_code
            if status < 400:
                if status == 204 or not response.content:
                    return None
                body = _json_body(response)
                if body is None:
                    raise ReviewsApiError(
                        method,
                        path,
                        status,
                        f"Invalid JSON response: {response.text[:500]}",
                    )
                return body

            body = _error_body(response)
            if _is_retryable(status) and attempt < self.max_attempts:
                retry_after = response.headers.get("Retry-After")
                delay = None
                if retry_after:
                    try:
                        delay = max(0.0, float(retry_after))
                    except ValueError:
                        delay = None
                if delay is None:
                    delay = min(
                        self.backoff_seconds * (2 ** (attempt - 1)),
                        self.max_backoff_seconds,
                    )
                if delay > 0:
                    time.sleep(delay)
                continue

            if status == 409:
                candidates = _find_candidates(_json_body(response))
                raise ProfessorAmbiguousApiError(method, path, body, candidates)

            raise ReviewsApiError(method, path, status, body)

    def post_batch(self, reviews: Sequence[dict[str, Any]]) -> Any:
        return self._request("POST", "/reviews", payload=list(reviews))
