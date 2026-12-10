"""Base HTTP client for UNED public services.

Measured transport facts (UNED spike, 2026-12-10):

- ``produccion.uned.ac.cr`` (SIGOA, Horarios) answers plain ``requests``
  sessions, but the first GET takes ~20 s; follow-up POSTs take 0.5-2 s.
- HTML under ``*.uned.ac.cr`` (ECEN and friends) is behind Radware; PDF
  routes under ``/sites/`` and ``rg.uned.ac.cr`` answer ``requests``
  directly. The browser driver (``browser.py``) covers the Radware HTML.
"""

from __future__ import annotations

import time
from typing import Any

import requests

CHROME_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
FIREFOX_UA = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"


def new_session(user_agent: str = CHROME_UA) -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": user_agent,
            "Accept-Language": "es-CR,es;q=0.9,en;q=0.8",
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
            ),
        }
    )
    return session


def pace(seconds: float = 1.5) -> None:
    time.sleep(seconds)


class UnedApiClient:
    """Thin ``requests`` wrapper used by the UNED endpoint clients."""

    def __init__(self, user_agent: str = CHROME_UA) -> None:
        self.session = new_session(user_agent)

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", 120)
        return self.session.get(url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", 120)
        return self.session.post(url, **kwargs)

    def close(self) -> None:
        self.session.close()
