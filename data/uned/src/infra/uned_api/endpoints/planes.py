"""Study-plan discovery and download (school sites behind Radware).

Dual strategy measured in the spike:

- HTML plan pages: ``requests`` is bounced to a Radware captcha on
  ``*.uned.ac.cr`` HTML routes, but Firefox headless passes ECEN. Every
  fetch therefore tries ``requests`` first and falls back to the shared
  Firefox driver when a captcha marker is detected.
- Ficha profesiográfica PDFs (``/sites/.../documents/*.pdf``): plain
  ``requests`` works directly (613 KB measured for ECEN Ing. Informática).

Discovery is seed-based: per school, seed index pages are fetched and
their same-host links filtered by career/plan keywords become candidates.
Pages that yield no parseable plan are kept in the manifest with their
status; the study-plan processor decides what is a real plan.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from src.domains.registry import SCHOOLS
from src.infra.uned_api.browser import fetch_html, launch_firefox, stop_browser
from src.infra.uned_api.client import UnedApiClient

MAX_CANDIDATES_PER_SCHOOL = 90
MAX_PDFS_PER_PAGE = 3

SCHOOL_SEEDS: dict[str, list[str]] = {
    "ECEN": [
        "https://ecen.uned.ac.cr/oferta-educativa/carreras",
        "https://ecen.uned.ac.cr/oferta-academica/planes-de-estudio",
        "https://ecen.uned.ac.cr/planes-de-estudio",
        "https://ecen.uned.ac.cr/",
    ],
    "ECSH": [
        "https://ecsh.uned.ac.cr/oferta-educativa/carreras",
        "https://ecsh.uned.ac.cr/",
    ],
    "ECA": [
        "https://eca.uned.ac.cr/oferta-educativa/carreras",
        "https://eca.uned.ac.cr/",
    ],
    # ECE careers live under www.uned.ac.cr/ece/...; discovery starts at the
    # global careers index and keeps only /ece/ links.
    "ECE": [
        "https://www.uned.ac.cr/oferta-educativa/carreras",
        "https://uned.ac.cr/oferta-educativa/carreras",
    ],
}

_KEYWORDS = (
    "plan",
    "licenciatura",
    "bachillerato",
    "diplomado",
    "profesorado",
    "carrera",
    "ingenier",
    "educac",
    "administrac",
    "bibliotecolog",
    "turismo",
    "ensenanza",
    "matematic",
    "agropecuar",
    "agronom",
    "criminolog",
    "secretarial",
    "musical",
)


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _looks_like_captcha(html: str, final_url: str = "") -> bool:
    head = html[:6000].lower()
    return (
        "perfdrive" in head
        or "radware bot manager" in head
        or "validate.perfdrive.com" in final_url.lower()
    )


def _fetch_requests(url: str) -> dict[str, Any]:
    client = UnedApiClient()
    try:
        response = client.get(url, timeout=90)
        html = response.text
        if _looks_like_captcha(html, response.url):
            return {"status": "captcha", "html": html, "title": "", "error": ""}
        return {
            "status": "ok",
            "html": html,
            "title": "",
            "error": "",
            "http_status": response.status_code,
        }
    except Exception as exc:  # noqa: BLE001 - caller falls back to browser
        return {"status": "error", "html": "", "title": "", "error": str(exc)[:300]}
    finally:
        client.close()


def fetch_page(browser: Any, url: str) -> dict[str, Any]:
    """Requests-first fetch with Firefox fallback on Radware markers.

    Radware verdicts are intermittent per IP/time (measured: the same ECEN
    index passed once and captcha'd minutes later), so the browser attempt
    is retried once before recording a captcha.
    """
    via_requests = _fetch_requests(url)
    if via_requests["status"] == "ok":
        return via_requests
    via_browser = fetch_html(browser, url)
    if via_browser["status"] == "ok":
        return via_browser
    retry = fetch_html(browser, url)
    if retry["status"] == "ok":
        return retry
    if via_requests["status"] == "captcha" or "Radware" in retry.get("title", ""):
        return {"status": "captcha", "html": "", "title": retry.get("title", ""), "error": "radware_captcha"}
    return retry if retry["status"] != "error" else via_requests


def discover_candidates(seed_html: str, seed_url: str, school: str) -> list[str]:
    """Extract career-page candidate URLs from one seed/index page."""
    soup = BeautifulSoup(seed_html, "lxml")
    seed_host = urlparse(seed_url).netloc
    found: list[str] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href") or ""
        absolute = urljoin(seed_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https"):
            continue
        path = parsed.path or ""
        if school == "ECE":
            if "/ece/" not in path:
                continue
        elif parsed.netloc != seed_host:
            continue
        if path.endswith((".pdf", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".docx")):
            continue
        if "/sites/" in path or "/admin" in path:
            continue
        text = anchor.get_text(" ", strip=True)
        haystack = _fold(f"{path} {text}")
        if not any(keyword in haystack for keyword in _KEYWORDS):
            continue
        normalized = absolute.split("#")[0].rstrip("/")
        if normalized in seen or normalized == seed_url.rstrip("/"):
            continue
        seen.add(normalized)
        found.append(normalized)
    return found[:MAX_CANDIDATES_PER_SCHOOL]


def discover_pdf_links(html: str, page_url: str) -> list[str]:
    """Ficha profesiográfica PDF links on a career page."""
    soup = BeautifulSoup(html, "lxml")
    links: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href") or ""
        absolute = urljoin(page_url, href)
        parsed = urlparse(absolute)
        if not parsed.path.lower().endswith(".pdf"):
            continue
        folded = _fold(parsed.path)
        if any(token in folded for token in ("ficha", "profesio", "plan")):
            links.append(absolute.split("#")[0])
    return links[:MAX_PDFS_PER_PAGE]


def _download_pdf(url: str, target: Path) -> bool:
    client = UnedApiClient()
    try:
        response = client.get(url, timeout=180)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            return False
        target.write_bytes(response.content)
        return True
    except Exception:  # noqa: BLE001 - recorded by caller via False
        return False
    finally:
        client.close()


def download_study_plans(
    raw_dir: Path,
    schools: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Discover and download plan HTML/PDF sources for the given schools."""
    out_dir = raw_dir / "planes"
    out_dir.mkdir(parents=True, exist_ok=True)
    school_codes = schools or [code for code, _name in SCHOOLS]
    manifest: list[dict[str, Any]] = []
    playwright, browser = launch_firefox()
    counter = 0
    try:
        for school in school_codes:
            candidates: list[str] = []
            seen: set[str] = set()
            for seed_url in SCHOOL_SEEDS.get(school, []):
                fetched = fetch_page(browser, seed_url)
                if fetched["status"] != "ok":
                    manifest.append(
                        {
                            "school": school,
                            "url": seed_url,
                            "status": f"seed_{fetched['status']}",
                            "html_file": "",
                            "pdf_files": [],
                            "error": fetched.get("error", ""),
                        }
                    )
                    print(
                        f"[planes] {school} seed {seed_url}: {fetched['status']}",
                        flush=True,
                    )
                    continue
                for candidate in discover_candidates(
                    fetched["html"], seed_url, school
                ):
                    if candidate not in seen:
                        seen.add(candidate)
                        candidates.append(candidate)
                candidates = candidates[:MAX_CANDIDATES_PER_SCHOOL]
                if candidates:
                    break
            print(
                f"[planes] {school}: {len(candidates)} candidate pages",
                flush=True,
            )
            # Two-level discovery: an index-style candidate (e.g. the
            # /oferta-educativa/carreras listing) expands into career pages
            # when fetched; those links join the queue (cap applies to the
            # number of fetched pages per school).
            queue: list[str] = list(candidates)
            queued: set[str] = set(queue)
            fetched_count = 0
            while queue and fetched_count < MAX_CANDIDATES_PER_SCHOOL:
                url = queue.pop(0)
                fetched_count += 1
                counter += 1
                entry: dict[str, Any] = {
                    "school": school,
                    "url": url,
                    "status": "error",
                    "html_file": "",
                    "pdf_files": [],
                    "error": "",
                }
                fetched = fetch_page(browser, url)
                if fetched["status"] != "ok":
                    entry["status"] = fetched["status"]
                    entry["error"] = fetched.get("error", "")
                    manifest.append(entry)
                    print(f"[planes] {school} {url}: {fetched['status']}", flush=True)
                    continue
                html_name = f"plan_{school}_{counter:03d}.html"
                (out_dir / html_name).write_text(fetched["html"], encoding="utf-8")
                entry["html_file"] = html_name
                entry["status"] = "ok"
                for pdf_index, pdf_url in enumerate(
                    discover_pdf_links(fetched["html"], url)
                ):
                    pdf_name = f"plan_{school}_{counter:03d}_{pdf_index}.pdf"
                    if _download_pdf(pdf_url, out_dir / pdf_name):
                        entry["pdf_files"].append(pdf_name)
                for extra in discover_candidates(fetched["html"], url, school):
                    if extra not in queued:
                        queued.add(extra)
                        queue.append(extra)
                manifest.append(entry)
                (out_dir / "planes_manifest.json").write_text(
                    json.dumps(manifest, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                print(
                    f"[planes] {school} {url}: ok "
                    f"pdfs={len(entry['pdf_files'])}",
                    flush=True,
                )
    finally:
        stop_browser(playwright, browser)
        (out_dir / "planes_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return manifest
