"""Study-plan discovery and download (multi-route, Radware-resilient).

Routes tried in order per career, recorded in the manifest ``route``
field and propagated to each published plan (``sourceRoute``):

1. ``html-requests`` — plain ``requests`` to the career HTML page. Radware
   verdicts flip per IP/time (measured: the ECEN Licenciatura page passed
   ``requests`` once on 2026-12-10 and captcha'd minutes later).
2. ``html-browser`` — Firefox headless (the spike driver) when the
   challenge is detected by *content* (perfdrive/Radware markers in the
   HTML/title/final URL, see :func:`detect_challenge`), with host warmup.
3. ``pdf`` — ficha profesiográfica PDFs download directly by ``requests``
   even when HTML is blocked (measured: ECEN/ECA/ECE fichas 200 direct).
   URLs come from (a) known confirmed ficha URLs, (b) per-school filename
   templates probed against the server (first ``%PDF`` hit wins, recorded
   in the manifest), and (c) PDF links harvested from any page that did
   load (seed/index/career footers and menus).

Careers are enumerated from the instructivo «Carreras y programas»
section (see ``domains/registry.parse_careers_from_lines``), so discovery
does not depend on a single school index passing Radware. A school that
stays blocked lands in ``catalogCoverage`` as incomplete (no deletes);
the next run retries it — see README «Reintento entre corridas».
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from src.domains.registry import SCHOOLS
from src.infra.uned_api.browser import fetch_html, launch_firefox, stop_browser
from src.infra.uned_api.client import UnedApiClient, pace

MAX_CANDIDATES_PER_SCHOOL = 90
MAX_PDFS_PER_PAGE = 3
MAX_BROWSER_FETCHES_PER_SCHOOL = 30
FETCH_PACE_SECONDS = 1.2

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
        "https://eca.uned.ac.cr/administracion-de-empresas-con-enfasis-en-banca-y-finanzas",
    ],
    "ECE": [
        "https://www.uned.ac.cr/oferta-educativa/carreras",
        "https://uned.ac.cr/oferta-educativa/carreras",
        "https://uned.ac.cr/index.php/ece/educacion-preescolar",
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

_CHALLENGE_MARKERS = (
    "perfdrive",
    "radware bot manager",
    "bot manager captcha",
    "validate.perfdrive",
)


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def detect_challenge(html: str, title: str = "", final_url: str = "") -> bool:
    """True when a response is a Radware Bot Manager challenge page.

    Content-based (not status-based): Radware answers HTTP 200 with a
    captcha page pointing at ``validate.perfdrive.com``.
    """
    title_lower = (title or "").lower()
    if "captcha" in title_lower or "radware" in title_lower:
        return True
    if "perfdrive" in (final_url or "").lower():
        return True
    head = (html or "")[:8000].lower()
    return any(marker in head for marker in _CHALLENGE_MARKERS)


def _page_title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.IGNORECASE | re.DOTALL)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def _fetch_requests(url: str) -> dict[str, Any]:
    client = UnedApiClient()
    try:
        response = client.get(url, timeout=90)
        html = response.text
        title = _page_title(html)
        if detect_challenge(html, title, response.url):
            return {
                "status": "captcha",
                "route": "captcha",
                "html": "",
                "title": title,
                "error": "radware_challenge",
                "http_status": response.status_code,
            }
        return {
            "status": "ok",
            "route": "html-requests",
            "html": html,
            "title": title,
            "error": "",
            "http_status": response.status_code,
        }
    except Exception as exc:  # noqa: BLE001 - caller falls back to browser
        return {
            "status": "error",
            "route": "error",
            "html": "",
            "title": "",
            "error": str(exc)[:300],
            "http_status": None,
        }
    finally:
        client.close()


def fetch_page(browser: Any, url: str, allow_browser: bool = True) -> dict[str, Any]:
    """Try ``html-requests`` first, then ``html-browser`` on challenge.

    The browser attempt warms up on the host root and is retried once
    (Radware verdicts are intermittent). Returns a dict with ``status``
    (``ok``/``captcha``/``error``), ``route`` actually used, ``html``,
    ``title`` and ``http_status``.
    """
    via_requests = _fetch_requests(url)
    if via_requests["status"] == "ok":
        return via_requests
    if not allow_browser:
        return via_requests
    parsed = urlparse(url)
    warmup = f"{parsed.scheme}://{parsed.netloc}/" if parsed.netloc else None
    last: dict[str, Any] = via_requests
    for _attempt in range(2):
        via_browser = fetch_html(browser, url, warmup_url=warmup)
        if via_browser["status"] == "ok" and not detect_challenge(
            via_browser.get("html", ""), via_browser.get("title", ""), url
        ):
            via_browser["route"] = "html-browser"
            via_browser["http_status"] = None
            return via_browser
        last = via_browser
        pace(3.0)
    if via_requests["status"] == "captcha" or last.get("status") == "captcha":
        return {
            "status": "captcha",
            "route": "captcha",
            "html": "",
            "title": last.get("title", ""),
            "error": "radware_challenge",
            "http_status": via_requests.get("http_status"),
        }
    last["route"] = last.get("status", "error")
    return last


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
    """Ficha profesiográfica PDF links harvested from a loaded page."""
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


# ---------------------------------------------------------------------------
# Career-driven candidates (instructivo enumeration -> HTML/PDF routes)
# ---------------------------------------------------------------------------

_PARTICLES = {"en", "de", "del", "la", "el", "y", "e", "con"}


def _name_words(name: str) -> list[str]:
    folded = _fold(name)
    return re.findall(r"[a-z0-9]+", folded)


def slugify(name: str) -> str:
    return "-".join(_name_words(name))


def slugify_variants(name: str) -> list[str]:
    words = _name_words(name)
    full = "-".join(words)
    compact_words = [w for w in words if w not in _PARTICLES]
    variants = [full]
    compact = "-".join(compact_words)
    if compact and compact != full:
        variants.append(compact)
    return variants


def _snake(name: str) -> str:
    return "_".join(_name_words(name))


def _title_name(name: str) -> str:
    return "_".join(word.capitalize() for word in _name_words(name))


def _sentence_name(name: str) -> str:
    words = _name_words(name)
    if not words:
        return ""
    return "_".join([words[0].capitalize(), *words[1:]])


# Ficha URLs confirmed live by direct probe (2026-12-10/11). They are still
# probed at runtime; a 404 simply moves on to the next template.
KNOWN_FICHA_URLS: dict[str, str] = {
    "00089": "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_profesiografica_Ingenieria_informatica_licenciatura_edicion_2024.pdf",
    "00075": "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_Ing_Agroindustrial2026.pdf",
    "00022": "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Manejo_de_recursos_naturales.pdf",
    "00002": "https://www.uned.ac.cr/sites/default/files/2023-03/ECA-Ficha-profesiografica-Administracion-banca-finanzas-edicion-2023.pdf",
    "00067": "https://www.uned.ac.cr/sites/default/files/2026-03/educacion%20_preescolar_profesiografica2026.pdf",
    "00070": "https://www.uned.ac.cr/sites/default/files/2026-03/educacion_general_basica_profesiografica2026.pdf",
    "00069": "https://www.uned.ac.cr/sites/default/files/2026-03/administracion_educativa_profesiografica2026.pdf",
    "00074": "https://www.uned.ac.cr/sites/default/files/2023-02/ficha_profesiografica_educacion%20especial_2023.pdf",
    "00073": "https://www.uned.ac.cr/sites/default/files/2025-06/ficha-profesiografica-informatica-educativa2025.pdf",
    "00093": "https://uned.ac.cr/sites/default/files/2025-05/Fichas%20Bibliotecologia%20nuevas%20tecnologias-2025.pdf",
}

_ECEN_DOCS = "https://ecen.uned.ac.cr/sites/ecen/files/content/documents/"
_ECA_FICHAS = "https://eca.uned.ac.cr/sites/eca/files/content/documents/fichas-profesiograficas/"
_WWW_FILES = "https://www.uned.ac.cr/sites/default/files/"


def career_html_candidates(school: str, career: dict[str, Any]) -> list[str]:
    """Ordered career-page HTML URLs to try (requests, then browser)."""
    name = str(career.get("name", ""))
    grados = [str(g).lower() for g in career.get("grados", [])]
    slugs = slugify_variants(name)
    urls: list[str] = []

    def add(url: str) -> None:
        if url not in urls:
            urls.append(url)

    if school == "ECE":
        for base in (
            "https://www.uned.ac.cr/ece/",
            "https://uned.ac.cr/ece/",
            "https://uned.ac.cr/index.php/ece/",
        ):
            add(base + slugs[0])
        if grados:
            add(f"https://www.uned.ac.cr/ece/{slugs[0]}-{grados[0]}")
        return urls
    host = {
        "ECEN": "https://ecen.uned.ac.cr/",
        "ECSH": "https://ecsh.uned.ac.cr/",
        "ECA": "https://eca.uned.ac.cr/",
    }.get(school, "")
    if not host:
        return urls
    if school == "ECSH":
        for grado in grados:
            add(f"{host}{slugs[0]}-{grado}")
        add(host + slugs[0])
    else:
        add(host + slugs[0])
        for grado in grados:
            add(f"{host}{slugs[0]}-{grado}")
    for extra_slug in slugs[1:]:
        add(host + extra_slug)
    return urls


def ficha_pdf_candidates(school: str, career: dict[str, Any]) -> list[str]:
    """Ordered ficha PDF URLs to probe by direct ``requests`` download."""
    name = str(career.get("name", ""))
    code = str(career.get("code", ""))
    grados = [str(g).lower() for g in career.get("grados", [])]
    urls: list[str] = []

    def add(url: str) -> None:
        if url not in urls:
            urls.append(url)

    known = KNOWN_FICHA_URLS.get(code)
    if known:
        add(known)
    snake = _snake(name)
    if school == "ECEN":
        add(_ECEN_DOCS + f"{_title_name(name)}.pdf")
        add(_ECEN_DOCS + f"{_sentence_name(name)}.pdf")
        for grado in grados[:2]:
            for year in (2026, 2024, 2025):
                add(
                    _ECEN_DOCS
                    + f"Ficha_profesiografica_{_sentence_name(name)}_{grado}_edicion_{year}.pdf"
                )
        add(_ECEN_DOCS + f"Ficha_{''.join(w.capitalize() for w in _name_words(name))}2026.pdf")
    elif school == "ECA":
        add(_ECA_FICHAS + f"FP_{_title_name(name)}.pdf")
        compact = "_".join(
            w.capitalize() for w in _name_words(name) if w not in _PARTICLES
        )
        if compact and compact != _title_name(name):
            add(_ECA_FICHAS + f"FP_{compact}.pdf")
    elif school == "ECE":
        for year in (2026, 2025, 2023):
            add(_WWW_FILES + f"{year}-03/{snake}_profesiografica{year}.pdf")
            add(_WWW_FILES + f"{year}-02/ficha_profesiografica_{snake}_{year}.pdf")
            add(_WWW_FILES + f"{year}-06/ficha-profesiografica-{snake}{year}.pdf")
    return urls


def ficha_candidates_with_route(
    school: str, career: dict[str, Any]
) -> list[tuple[str, str]]:
    """Ordered ``(route, url)`` ficha probes: verified seeds first.

    Seed URLs (``seed-pdf``, see ``domains/study_plan/seed_sources.py``)
    take precedence over filename-pattern guessing (``pdf``), per the
    multi-route contract documented in the README.
    """
    from src.domains.study_plan.seed_sources import SEED_FICHA_URLS

    code = str(career.get("code", ""))
    combined: list[tuple[str, str]] = [
        ("seed-pdf", url) for url in SEED_FICHA_URLS.get(code, [])
    ]
    seen = {url for _route, url in combined}
    for url in ficha_pdf_candidates(school, career):
        if url not in seen:
            combined.append(("pdf", url))
            seen.add(url)
    return combined


def edition_year_of(url: str) -> int | None:
    """Last 4-digit year in a ficha URL (edition/upload hint), if any."""
    years = re.findall(r"\b(20\d{2})\b", url)
    return int(years[-1]) if years else None


def _download_pdf(url: str, target: Path) -> bool:
    client = UnedApiClient()
    try:
        response = client.get(url, timeout=180)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        return True
    except Exception:  # noqa: BLE001 - recorded by caller via False
        return False
    finally:
        client.close()


def download_study_plans(
    raw_dir: Path,
    schools: list[str] | None = None,
    careers: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Discover and download plan HTML/PDF sources for the given schools.

    Per career: HTML candidates (requests -> browser, route recorded),
    then ficha PDF template probes (``pdf`` route). Seed/index pages are
    also harvested for candidate and PDF links. Every outcome lands in
    ``planes_manifest.json`` with its route for coverage reporting.
    """
    out_dir = raw_dir / "planes"
    out_dir.mkdir(parents=True, exist_ok=True)
    school_codes = schools or [code for code, _name in SCHOOLS]
    careers_by_school: dict[str, list[dict[str, Any]]] = {}
    for career in careers or []:
        careers_by_school.setdefault(str(career.get("school", "")), []).append(career)
    manifest: list[dict[str, Any]] = []
    playwright, browser = launch_firefox()
    counter = 0
    browser_budget = {school: MAX_BROWSER_FETCHES_PER_SCHOOL for school in school_codes}

    def save_manifest() -> None:
        (out_dir / "planes_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def next_pdf_name(school: str) -> str:
        nonlocal counter
        counter += 1
        return f"plan_{school}_{counter:03d}.pdf"

    def next_html_name(school: str) -> str:
        nonlocal counter
        counter += 1
        return f"plan_{school}_{counter:03d}.html"

    def record(entry: dict[str, Any]) -> None:
        manifest.append(entry)
        save_manifest()

    try:
        for school in school_codes:
            started = time.time()
            harvested_candidates: list[str] = []
            harvested_pdfs: list[str] = []
            seen_urls: set[str] = set()

            def harvest(
                html: str,
                page_url: str,
                school_code: str,
                candidates_out: list[str],
                pdfs_out: list[str],
                seen: set[str],
            ) -> None:
                for candidate in discover_candidates(html, page_url, school_code):
                    if candidate not in seen and candidate not in candidates_out:
                        candidates_out.append(candidate)
                for pdf_url in discover_pdf_links(html, page_url):
                    if pdf_url not in pdfs_out:
                        pdfs_out.append(pdf_url)

            # -- Seeds: indexes that pass give candidates + ficha links.
            for seed_url in SCHOOL_SEEDS.get(school, []):
                allow = browser_budget[school] > 0
                fetched = fetch_page(browser, seed_url, allow_browser=allow)
                if allow and fetched.get("route") == "html-browser":
                    browser_budget[school] -= 1
                record(
                    {
                        "school": school,
                        "url": seed_url,
                        "kind": "seed",
                        "route": fetched.get("route", fetched["status"]),
                        "status": f"seed_{fetched['status']}",
                        "http_status": fetched.get("http_status"),
                        "title": fetched.get("title", ""),
                        "html_file": "",
                        "pdf_files": [],
                        "career_code": "",
                        "error": fetched.get("error", ""),
                    }
                )
                print(
                    f"[planes] {school} seed {seed_url}: {fetched['status']}"
                    f" route={fetched.get('route')}",
                    flush=True,
                )
                seen_urls.add(seed_url.rstrip("/"))
                if fetched["status"] == "ok":
                    harvest(
                        fetched["html"],
                        seed_url,
                        school,
                        harvested_candidates,
                        harvested_pdfs,
                        seen_urls,
                    )
                pace(FETCH_PACE_SECONDS)

            # -- Career-driven routes (instructivo enumeration).
            school_careers = careers_by_school.get(school, [])
            print(
                f"[planes] {school}: {len(school_careers)} declared careers,"
                f" {len(harvested_candidates)} harvested candidates,"
                f" {len(harvested_pdfs)} harvested pdfs",
                flush=True,
            )
            covered_urls: set[str] = set()
            for career in school_careers:
                code = str(career.get("code", ""))
                cname = str(career.get("name", ""))
                entry: dict[str, Any] | None = None
                html_attempts: list[str] = []
                for position, cand_url in enumerate(
                    career_html_candidates(school, career)
                ):
                    allow = position == 0 and browser_budget[school] > 0
                    fetched = fetch_page(browser, cand_url, allow_browser=allow)
                    if allow and fetched.get("route") == "html-browser":
                        browser_budget[school] -= 1
                    html_attempts.append(f"{fetched['status']}/{fetched.get('route')}")
                    covered_urls.add(cand_url.rstrip("/"))
                    pace(FETCH_PACE_SECONDS)
                    if fetched["status"] != "ok":
                        continue
                    html_name = next_html_name(school)
                    (out_dir / html_name).write_text(fetched["html"], encoding="utf-8")
                    pdf_files: list[str] = []
                    for pdf_index, pdf_url in enumerate(
                        discover_pdf_links(fetched["html"], cand_url)
                    ):
                        pdf_name = f"plan_{school}_{counter:03d}_{pdf_index}.pdf"
                        if _download_pdf(pdf_url, out_dir / pdf_name):
                            pdf_files.append(pdf_name)
                    entry = {
                        "school": school,
                        "url": cand_url,
                        "kind": "html",
                        "route": fetched.get("route", "html-requests"),
                        "status": "ok",
                        "http_status": fetched.get("http_status"),
                        "title": fetched.get("title", ""),
                        "html_file": html_name,
                        "pdf_files": pdf_files,
                        "career_code": code,
                        "career_name": cname,
                        "error": "",
                    }
                    harvest(
                        fetched["html"],
                        cand_url,
                        school,
                        harvested_candidates,
                        harvested_pdfs,
                        seen_urls,
                    )
                    break
                if entry is None:
                    for pdf_route, pdf_url in ficha_candidates_with_route(
                        school, career
                    ):
                        pdf_name = next_pdf_name(school)
                        if _download_pdf(pdf_url, out_dir / pdf_name):
                            entry = {
                                "school": school,
                                "url": pdf_url,
                                "kind": "pdf",
                                "route": pdf_route,
                                "edition_year": edition_year_of(pdf_url),
                                "status": "ok",
                                "http_status": 200,
                                "title": "",
                                "html_file": "",
                                "pdf_files": [pdf_name],
                                "career_code": code,
                                "career_name": cname,
                                "error": "",
                            }
                            break
                        pace(0.6)
                if entry is None:
                    entry = {
                        "school": school,
                        "url": career_html_candidates(school, career)[0]
                        if career_html_candidates(school, career)
                        else "",
                        "kind": "career",
                        "route": "captcha"
                        if any("captcha" in item for item in html_attempts)
                        else "not_found",
                        "status": "captcha"
                        if any("captcha" in item for item in html_attempts)
                        else "not_found",
                        "http_status": None,
                        "title": "",
                        "html_file": "",
                        "pdf_files": [],
                        "career_code": code,
                        "career_name": cname,
                        "error": ";".join(html_attempts),
                    }
                record(entry)
                print(
                    f"[planes] {school} {code} {cname[:44]}:"
                    f" {entry['status']} route={entry['route']}",
                    flush=True,
                )

            # -- Harvested PDF links from pages that did load.
            for pdf_url in harvested_pdfs:
                pdf_name = next_pdf_name(school)
                if _download_pdf(pdf_url, out_dir / pdf_name):
                    record(
                        {
                            "school": school,
                            "url": pdf_url,
                            "kind": "pdf",
                            "route": "pdf-harvested",
                            "status": "ok",
                            "http_status": 200,
                            "title": "",
                            "html_file": "",
                            "pdf_files": [pdf_name],
                            "career_code": "",
                            "error": "",
                        }
                    )
                pace(0.6)

            # -- Remaining harvested candidates (index expansion).
            extra_fetches = 0
            for cand_url in harvested_candidates:
                if extra_fetches >= MAX_CANDIDATES_PER_SCHOOL:
                    break
                if cand_url.rstrip("/") in covered_urls | seen_urls:
                    continue
                extra_fetches += 1
                allow = browser_budget[school] > 0
                fetched = fetch_page(browser, cand_url, allow_browser=allow)
                if allow and fetched.get("route") == "html-browser":
                    browser_budget[school] -= 1
                if fetched["status"] != "ok":
                    record(
                        {
                            "school": school,
                            "url": cand_url,
                            "kind": "html",
                            "route": fetched.get("route", fetched["status"]),
                            "status": fetched["status"],
                            "http_status": fetched.get("http_status"),
                            "title": fetched.get("title", ""),
                            "html_file": "",
                            "pdf_files": [],
                            "career_code": "",
                            "error": fetched.get("error", ""),
                        }
                    )
                    pace(FETCH_PACE_SECONDS)
                    continue
                html_name = next_html_name(school)
                (out_dir / html_name).write_text(fetched["html"], encoding="utf-8")
                pdf_files = []
                for pdf_index, pdf_url in enumerate(
                    discover_pdf_links(fetched["html"], cand_url)
                ):
                    pdf_name = f"plan_{school}_{counter:03d}_{pdf_index}.pdf"
                    if _download_pdf(pdf_url, out_dir / pdf_name):
                        pdf_files.append(pdf_name)
                record(
                    {
                        "school": school,
                        "url": cand_url,
                        "kind": "html",
                        "route": fetched.get("route", "html-requests"),
                        "status": "ok",
                        "http_status": fetched.get("http_status"),
                        "title": fetched.get("title", ""),
                        "html_file": html_name,
                        "pdf_files": pdf_files,
                        "career_code": "",
                        "error": "",
                    }
                )
                pace(FETCH_PACE_SECONDS)
            print(
                f"[planes] {school} done in {time.time() - started:.0f}s",
                flush=True,
            )
    finally:
        stop_browser(playwright, browser)
        save_manifest()
    return manifest
