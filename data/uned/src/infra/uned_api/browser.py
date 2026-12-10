"""Playwright Firefox headless driver (the exact driver measured in the spike).

The spike (``step2_horarios_pw2.py``, ``step4_planes_html_pw.py``) proved:

- Chromium aborts on this class of host with ``net::ERR_NETWORK_CHANGED``
  while Firefox 159 headless (Playwright) completes the Blazor circuit and
  passes the Radware check on ``ecen.uned.ac.cr``.
- Horarios page load takes ~42 s (server ~20 s for the document alone);
  the first query of a session adds ~21 s (circuit start), later queries
  ~3.2 s (3 s polling granularity), so one session is reused for the whole
  sweep and a stale-result guard (``Limpiar`` + baseline HTML + ``_blazor``
  POST counting) is mandatory.

This module owns launching. ``HorariosSession`` (endpoints/horarios.py) owns
the query loop; ``fetch_html`` here covers one-shot Radware pages (planes).
"""

from __future__ import annotations

import time
from typing import Any

from playwright.sync_api import sync_playwright

from src.infra.uned_api.client import FIREFOX_UA


class BrowserCrash(RuntimeError):
    """Raised when the browser/page dies mid-operation (restart once)."""


def launch_firefox() -> tuple[Any, Any]:
    """Start Playwright and a headless Firefox browser. Caller stops both."""
    playwright = sync_playwright().start()
    browser = playwright.firefox.launch(headless=True)
    return playwright, browser


def stop_browser(playwright: Any, browser: Any | None) -> None:
    try:
        if browser is not None:
            browser.close()
    finally:
        playwright.stop()


def new_page(browser: Any) -> Any:
    context = browser.new_context(user_agent=FIREFOX_UA, locale="es-CR")
    return context.new_page()


def goto_with_retries(page: Any, url: str, tries: int = 5) -> bool:
    """``page.goto`` with the spike's retry loop (120 s timeout per try)."""
    for _ in range(tries):
        started = time.time()
        try:
            page.goto(url, wait_until="load", timeout=120000)
            _ = started
            return True
        except Exception:  # noqa: BLE001 - spike retries any goto failure
            page.wait_for_timeout(3000)
    return False


def fetch_html(
    browser: Any,
    url: str,
    wait_ms: int = 15000,
    warmup_url: str | None = None,
) -> dict[str, Any]:
    """Fetch one Radware-protected page through Firefox.

    Returns ``{status, title, html, error}``; ``status`` is ``"ok"``,
    ``"captcha"`` (Radware challenge page) or ``"error"``. With
    ``warmup_url`` the same page first dwells on the host root (Radware
    validation cookies from a passing page sometimes carry to the target).
    """
    page = new_page(browser)
    result: dict[str, Any] = {"status": "error", "title": "", "html": "", "error": ""}
    try:
        if warmup_url:
            goto_with_retries(page, warmup_url, tries=2)
            page.wait_for_timeout(4000)
        if not goto_with_retries(page, url):
            result["error"] = "goto_failed_after_retries"
            return result
        page.wait_for_timeout(wait_ms)
        title = page.title() or ""
        result["title"] = title
        html = page.content()
        result["html"] = html
        lowered = title.lower()
        if "captcha" in lowered or "radware" in lowered or "perfdrive" in html[:2000].lower():
            result["status"] = "captcha"
        else:
            result["status"] = "ok"
        return result
    except Exception as exc:  # noqa: BLE001 - caller records the failure
        result["error"] = str(exc)[:300]
        return result
    finally:
        page.close()
