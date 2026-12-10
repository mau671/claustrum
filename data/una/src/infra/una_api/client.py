"""Base HTTP client for the public UNA sources."""

from __future__ import annotations

import time
from typing import Any

import requests

BROWSER_USER_AGENT = "Mozilla/5.0 Chrome/130"
PLAIN_USER_AGENT = "Mozilla/5.0"


class UnaApiClient:
    """Thin session wrapper shared by the UNA endpoint clients."""

    def __init__(self, user_agent: str = BROWSER_USER_AGENT) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        """Perform a GET request with raise_for_status."""
        kwargs.setdefault("timeout", 60)
        response = self.session.get(url, **kwargs)
        response.raise_for_status()
        return response

    def post(self, url: str, **kwargs: Any) -> requests.Response:
        """Perform a POST request with raise_for_status."""
        kwargs.setdefault("timeout", 60)
        response = self.session.post(url, **kwargs)
        response.raise_for_status()
        return response

    def get_with_retries(
        self,
        url: str,
        *,
        attempts: int = 3,
        delays: tuple[float, ...] = (1.0, 2.0, 4.0),
        **kwargs: Any,
    ) -> requests.Response:
        """GET with bounded backoff; re-raises the last failure."""
        last_error: Exception | None = None
        for attempt in range(max(attempts, 1)):
            try:
                return self.get(url, **kwargs)
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    delay = delays[min(attempt, len(delays) - 1)] if delays else 0.0
                    if delay > 0:
                        time.sleep(delay)
        assert last_error is not None  # noqa: S101 - attempts >= 1
        raise last_error

    def close(self) -> None:
        """Close the underlying session."""
        self.session.close()
