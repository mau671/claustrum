"""HTTP client for the multi-university publishing REST API.

Every request is scoped under ``/universities/<slug>`` (the client prepends
the slug to relative paths and accepts already-prefixed paths). The API key
is sent as ``x-api-key``; the university claim lives in the key metadata and
is validated by the API.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Iterable
from typing import Any

import requests

BATCH_SIZE = 200
DEFAULT_MAX_ATTEMPTS = 4
DEFAULT_BACKOFF_SECONDS = 2.0
DEFAULT_MAX_BACKOFF_SECONDS = 30.0


class ApiError(RuntimeError):
    """Raised when the publishing API rejects a request."""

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


_UNIVERSITY_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def normalize_university_slug(value: Any) -> str:
    """Return a validated lowercase university slug or raise ``ValueError``."""
    slug = str(value or "").strip().lower()
    if not _UNIVERSITY_SLUG_RE.match(slug):
        msg = f"Invalid university slug: {value!r}"
        raise ValueError(msg)
    return slug


def _resolve_university(university: str | None) -> str:
    raw = university or os.environ.get("CLAUSTRUM_UNIVERSITY", "")
    if not str(raw).strip():
        msg = (
            "A university slug is required to publish: pass university= or "
            "set CLAUSTRUM_UNIVERSITY"
        )
        raise ValueError(msg)
    return normalize_university_slug(raw)


def _api_base_url() -> str:
    raw = os.environ.get("API_BASE_URL", "").strip().rstrip("/")
    if not raw:
        msg = "API_BASE_URL is required to publish the snapshot"
        raise ValueError(msg)
    if raw.endswith("/api/v1"):
        return raw
    if raw.endswith("/api"):
        return f"{raw}/v1"
    return f"{raw}/api/v1"


def _api_key(university: str | None = None) -> str:
    # Per-university key first (CLAUSTRUM_API_KEY_<UNI>), generic fallback.
    names: list[str] = []
    if university:
        names.append(f"CLAUSTRUM_API_KEY_{university.strip().upper()}")
    names.append("CLAUSTRUM_API_KEY")
    for name in names:
        key = os.environ.get(name, "").strip()
        if key:
            return key
    msg = (
        "An API key is required to publish the snapshot: set "
        + " or ".join(names)
    )
    raise ValueError(msg)


def _chunks(items: list[Any], size: int = BATCH_SIZE) -> Iterable[list[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


class ApiClient:
    """Thin ``requests`` wrapper with batching and structured errors."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: tuple[float, float] = (15.0, 120.0),
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS,
        *,
        university: str | None = None,
    ) -> None:
        self.university = _resolve_university(university)
        self.base_url = (base_url or _api_base_url()).rstrip("/")
        self.session = requests.Session()
        self.session.headers.update(
            {
                "accept": "application/json",
                "content-type": "application/json",
                "x-api-key": api_key or _api_key(self.university),
            }
        )
        self.timeout = timeout
        self.max_attempts = max(1, max_attempts)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self.max_backoff_seconds = max(0.0, max_backoff_seconds)

    @property
    def university_path(self) -> str:
        """Slug-scoped API prefix, e.g. ``/universities/itcr``."""
        return f"/universities/{self.university}"

    def _resolve_path(self, path: str) -> str:
        relative = str(path).lstrip("/")
        prefix = f"universities/{self.university}"
        if relative == prefix or relative.startswith(f"{prefix}/"):
            return relative
        if relative.startswith("universities/"):
            msg = (
                f"Path {path!r} is scoped to a different university than "
                f"{self.university!r}"
            )
            raise ValueError(msg)
        return f"{prefix}/{relative}" if relative else prefix

    def scoped_path(self, path: str) -> str:
        """Return ``path`` under this client's university prefix."""
        return f"/{self._resolve_path(path)}"

    def close(self) -> None:
        self.session.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: Any = None,
    ) -> Any:
        path = self._resolve_path(path)
        url = f"{self.base_url}/{path}"
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self.session.request(
                    method,
                    url,
                    params=params,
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
                raise ApiError(method, path, None, str(exc), cause=exc) from exc

            if response.status_code >= 400:
                retryable = response.status_code == 429 or response.status_code >= 500
                if retryable and attempt < self.max_attempts:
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
                raise ApiError(method, path, response.status_code, response.text)

            if response.status_code == 204 or not response.content:
                return None
            try:
                return response.json()
            except ValueError as exc:
                raise ApiError(
                    method,
                    path,
                    response.status_code,
                    f"Invalid JSON response: {response.text[:500]}",
                    cause=exc,
                ) from exc

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self._request("GET", path, params=params)

    def get_list(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        payload = self.get(path, params)
        if payload is None:
            return []
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        if isinstance(payload, dict):
            for key in ("data", "items", "results"):
                value = payload.get(key)
                if isinstance(value, list):
                    return [row for row in value if isinstance(row, dict)]
        msg = f"Expected a collection from GET {path}, got {type(payload).__name__}"
        raise ApiError("GET", path, None, msg)

    def post(self, path: str, payload: Any) -> Any:
        return self._request("POST", path, payload=payload)

    def patch(self, path: str, payload: Any) -> Any:
        return self._request("PATCH", path, payload=payload)

    def put(self, path: str, payload: Any) -> Any:
        return self._request("PUT", path, payload=payload)

    def delete(self, path: str, payload: Any = None) -> Any:
        return self._request("DELETE", path, payload=payload)

    def post_batches(
        self,
        path: str,
        items: list[dict[str, Any]],
        *,
        batch_size: int = BATCH_SIZE,
    ) -> list[Any]:
        responses: list[Any] = []
        for batch in _chunks(items, batch_size):
            responses.append(self.post(path, batch))
        return responses

    def patch_batches(self, path: str, items: list[dict[str, Any]]) -> list[Any]:
        responses: list[Any] = []
        for batch in _chunks(items):
            responses.append(self.patch(path, batch))
        return responses

    def delete_batches(self, path: str, items: list[dict[str, Any]]) -> None:
        for batch in _chunks(items):
            self.delete(path, batch)
