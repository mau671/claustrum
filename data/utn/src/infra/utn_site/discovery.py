"""Discovery of UTN pages: degree fichas, campuses, guide and calendar.

Adapted from the measured expansion spike (scripts 01, 09, 11 and 17): the
guide index is found from the "guía de horarios" anchor on
``/tramites-estudiantiles`` and degree fichas from the area pages linked from
``/carreras``. Plan PDF URLs are normalised to NFC after unquoting so the
NFC/NFD duplicate hrefs on the site collapse to one download each.
"""

from __future__ import annotations

import re
import unicodedata
import urllib.parse
from typing import Any

from bs4 import BeautifulSoup

from src.infra.utn_site.client import UtnSiteClient
from src.infra.utn_site.client import drive_file_id

BASE_URL = "https://www.utn.ac.cr"
TRAMITES_URL = f"{BASE_URL}/tramites-estudiantiles"
CARRERAS_URL = f"{BASE_URL}/carreras"
CALENDARIO_PAGE_URL = f"{BASE_URL}/calendario-institucional-y-de-procesos"

# Fallback only used when /carreras yields no area links.
FALLBACK_AREA_URLS = [
    f"{BASE_URL}/area-conocimiento/artes-humanidades",
    f"{BASE_URL}/area-conocimiento/ciencias-administrativas",
    f"{BASE_URL}/area-conocimiento/ciencias-agropecuarias",
    f"{BASE_URL}/area-conocimiento/educacion",
    f"{BASE_URL}/area-conocimiento/ingenieria",
    f"{BASE_URL}/area-conocimiento/tecnologia",
]

# Canonical campus catalogue (code -> display name).
CAMPUS_NAMES: dict[str, str] = {
    "CENTRAL": "SEDE CENTRAL",
    "ATENAS": "SEDE DE ATENAS",
    "GUANACASTE": "SEDE DE GUANACASTE",
    "SANCARLOS": "SEDE DE SAN CARLOS",
    "PACIFICO": "SEDE DEL PACÍFICO",
    "CFPTE": "CENTRO DE FORMACIÓN PEDAGÓGICA Y TECNOLOGÍA EDUCATIVA",
}


def _ascii_upper(value: object) -> str:
    text = str(value or "").replace("\xa0", " ").strip().upper()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


# Accent-insensitive name variants measured on the ficha pages (spike 17).
_CAMPUS_VARIANTS: dict[str, str] = {}
for _code, _name in [
    ("CENTRAL", "Central"),
    ("CENTRAL", "Sede Central"),
    ("ATENAS", "Atenas"),
    ("ATENAS", "Sede de Atenas"),
    ("ATENAS", "Sede Atenas"),
    ("GUANACASTE", "Guanacaste"),
    ("GUANACASTE", "Sede de Guanacaste"),
    ("GUANACASTE", "Sede Guanacaste"),
    ("SANCARLOS", "San Carlos"),
    ("SANCARLOS", "Sede San Carlos"),
    ("SANCARLOS", "Sede de San Carlos"),
    ("PACIFICO", "Pacífico"),
    ("PACIFICO", "Pacifico"),
    ("PACIFICO", "Sede Pacífico"),
    ("PACIFICO", "Sede Pacifico"),
    ("PACIFICO", "Sede del Pacífico"),
    ("PACIFICO", "Sede de Pacífico"),
    ("CFPTE", "CFPTE"),
    ("CFPTE", "Centro de Formación Pedagógica y Tecnología Educativa"),
    ("CFPTE", "Centro de Formación Pedagógica y Tecnología Educativa (CFPTE)"),
]:
    _CAMPUS_VARIANTS[_ascii_upper(_name)] = _code


def campus_code_from_name(value: object) -> str | None:
    """Map a campus display name (any measured variant) to its code."""
    return _CAMPUS_VARIANTS.get(_ascii_upper(value))


def normalize_plan_url(href: object, base: str = BASE_URL) -> str | None:
    """Absolute plan URL normalised to NFC after percent-decoding."""
    text = str(href or "").strip()
    if not text:
        return None
    absolute = urllib.parse.urljoin(base, text)
    decoded = urllib.parse.unquote(absolute)
    return unicodedata.normalize("NFC", decoded)


def extract_sedes_from_lines(lines: list[str]) -> list[str]:
    """Campus codes for a ficha from its Director table (spike 17).

    Primary source is the Director/Sede/Grado table (lines after the
    ``Director`` line, up to the ``Sedes`` terminator). Fallback is the
    ``Sedes`` taxonomy block later in the page content.
    """
    stripped = [line.strip() for line in lines]
    codes: list[str] = []

    def add(value: str) -> None:
        code = campus_code_from_name(value)
        if code and code not in codes:
            codes.append(code)

    director_idx = next(
        (i for i, line in enumerate(stripped) if line.startswith("Director")),
        None,
    )
    if director_idx is not None:
        for line in stripped[director_idx + 1 : director_idx + 80]:
            if _ascii_upper(line) == "SEDES":
                break
            add(line)
    if not codes:
        for idx, line in enumerate(stripped):
            if idx <= 200 or _ascii_upper(line) != "SEDES":
                continue
            found: list[str] = []
            for extra in stripped[idx + 1 : idx + 6]:
                code = campus_code_from_name(extra)
                if code and code not in found:
                    found.append(code)
            # The site navigation also has a "Sedes" menu listing every
            # campus; the ficha taxonomy lists only its own (1-4).
            if 1 <= len(found) <= 4:
                codes.extend(found)
                break
    return codes


def _plan_links(soup: BeautifulSoup, base: str) -> list[str]:
    """Original absolute plan URLs, deduplicated by NFC-normalised key.

    The server stores several filenames in NFD form, so downloads must use
    the href exactly as published; NFC is only the dedupe identity.
    """
    urls: list[str] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        text = anchor.get_text(" ", strip=True)
        is_plan = (
            "field_plan" in href
            or ("/carreras/" in href and ".pdf" in href.lower())
            or (".pdf" in href.lower() and "plan" in f"{text} {href}".lower())
        )
        if not is_plan:
            continue
        absolute = urllib.parse.urljoin(base, href)
        key = normalize_plan_url(absolute) or absolute
        if key not in seen:
            seen.add(key)
            urls.append(absolute)
    return urls


def _area_pages(client: UtnSiteClient) -> list[tuple[str, str]]:
    """(area label, URL) pairs linked from /carreras, with fallback."""
    areas: list[tuple[str, str]] = []
    seen: set[str] = set()
    try:
        _, html = client.get_text(CARRERAS_URL)
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"])
            if "/area-conocimiento/" not in href:
                continue
            url = urllib.parse.urljoin(BASE_URL, href)
            if url in seen:
                continue
            seen.add(url)
            label = anchor.get_text(" ", strip=True) or url.rsplit("/", 1)[-1]
            areas.append((label, url))
    except Exception:  # noqa: BLE001 - fall back to the measured area URLs
        areas = []
    if not areas:
        areas = [(url.rsplit("/", 1)[-1], url) for url in FALLBACK_AREA_URLS]
    return areas


def discover_fichas(client: UtnSiteClient) -> list[dict[str, Any]]:
    """Discover every degree ficha with its campuses and plan PDF URLs."""
    fichas: dict[str, dict[str, Any]] = {}
    for area_label, area_url in _area_pages(client):
        try:
            _, html = client.get_text(area_url)
        except Exception:  # noqa: BLE001 - recorded per-area below via fichas
            continue
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.select("article.node--type-carrera a[rel='bookmark']"):
            href = str(anchor.get("href") or "")
            url = urllib.parse.urljoin(BASE_URL, href)
            if url in fichas:
                continue
            fichas[url] = {
                "title": anchor.get_text(" ", strip=True),
                "url": url,
                "area": area_label,
            }
    details: list[dict[str, Any]] = []
    for ficha in fichas.values():
        record: dict[str, Any] = {**ficha, "campus_codes": [], "plan_urls": []}
        try:
            _, html = client.get_text(ficha["url"])
            soup = BeautifulSoup(html, "html.parser")
            lines = [
                line.strip()
                for line in soup.get_text("\n").splitlines()
                if line.strip()
            ]
            record["campus_codes"] = extract_sedes_from_lines(lines)
            record["plan_urls"] = _plan_links(soup, ficha["url"])
        except Exception as exc:  # noqa: BLE001 - coverage records the failure
            record["error"] = f"{type(exc).__name__}: {exc}"
        details.append(record)
    details.sort(key=lambda item: str(item.get("url", "")))
    return details


def discover_guia_index_file_id(client: UtnSiteClient) -> tuple[str, str]:
    """Drive file id of the current guide index from the trámites page."""
    _, html = client.get_text(TRAMITES_URL)
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[tuple[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        text = anchor.get_text(" ", strip=True)
        href = str(anchor["href"])
        file_id = drive_file_id(href)
        if not file_id:
            continue
        if re.search(r"gu[ií]a de horarios", text, re.I):
            candidates.append((file_id, text))
        elif "horario" in text.lower():
            candidates.append((file_id, text))
    if not candidates:
        msg = (
            "Could not find the 'guía de horarios' Drive link on "
            f"{TRAMITES_URL}"
        )
        raise RuntimeError(msg)
    return candidates[0]


def calendario_candidates(client: UtnSiteClient) -> list[str]:
    """Candidate institutional-calendar PDF/Drive URLs (best effort)."""
    urls: list[str] = []
    seen: set[str] = set()

    def collect(html: str, base: str, *, require_calendario: bool) -> None:
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"])
            text = anchor.get_text(" ", strip=True).lower()
            is_drive = drive_file_id(href) is not None
            is_pdf = ".pdf" in href.lower()
            if not (is_drive or is_pdf):
                continue
            if require_calendario and "calendario" not in text and "calendario" not in href.lower():
                continue
            if not require_calendario and not is_pdf and "calendario" not in text:
                continue
            absolute = urllib.parse.urljoin(base, href)
            key = normalize_plan_url(absolute, base) or absolute
            if key not in seen:
                seen.add(key)
                urls.append(absolute)

    for page_url, require in (
        (TRAMITES_URL, True),
        (CALENDARIO_PAGE_URL, False),
    ):
        try:
            _, html = client.get_text(page_url)
        except Exception:  # noqa: BLE001 - calendar events are best effort
            continue
        collect(html, page_url, require_calendario=require)
    return urls
