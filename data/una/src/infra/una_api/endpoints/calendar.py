"""Academic calendar client (registro.una.ac.cr fechas importantes).

Protocol measured in spike 12: the page ``fechas-importantes`` groups the
year dates in blocks headed ``I Ciclo``, ``II Ciclo``, ``Anual``, combined
``I Trimestre y I Cuatrimestre`` blocks and ``III Ciclo (Verano)``, each
with padrón, matrícula web, periodo lectivo and exámenes fields.
"""

from __future__ import annotations

import html
import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from src.infra.una_api.client import UnaApiClient

CALENDAR_URL = "https://www.registro.una.ac.cr/index.php/fechas-importantes"

# Heading (accentless upper) -> [(modality, period)] of the Banner terms.
SECTION_TERMS: dict[str, list[tuple[str, int]]] = {
    "I TRIMESTRE Y I CUATRIMESTRE": [("TRIMESTRE", 1), ("CUATRIMESTRE", 1)],
    "II TRIMESTRE Y II CUATRIMESTRE": [("TRIMESTRE", 2), ("CUATRIMESTRE", 2)],
    "III TRIMESTRE Y III CUATRIMESTRE": [("TRIMESTRE", 3), ("CUATRIMESTRE", 3)],
    "I CICLO": [("CICLO", 1)],
    "II CICLO": [("CICLO", 2)],
    "III CICLO (VERANO)": [("VERANO", 1)],
    "ANUAL": [("ANUAL", 1)],
}

_EVENT_FIELDS: list[tuple[str, str]] = [
    ("padron_citas", "Publicación padrón de citas de matrícula"),
    ("matricula_web", "Matrícula vía web"),
    ("periodo_lectivo", "Periodo lectivo"),
    ("examenes_finales", "Exámenes finales"),
]

_YEAR_RE = re.compile(r"matr[ií]cula\s+(20\d{2})", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value or "")
    folded = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _WHITESPACE_RE.sub(" ", folded).strip().upper()


def _clean(value: str) -> str:
    return _WHITESPACE_RE.sub(" ", html.unescape(value or "")).strip()


def _split_periodo_lectivo(value: str, modality: str) -> str:
    """Pick the Trimestre/Cuatrimestre segment of a combined block."""
    if modality not in {"TRIMESTRE", "CUATRIMESTRE"}:
        return value
    marker = modality.title()
    other = "Cuatrimestre" if modality == "TRIMESTRE" else "Trimestre"
    start = value.find(marker)
    if start < 0:
        return value
    segment = value[start + len(marker) :]
    end = segment.find(other)
    if end >= 0:
        segment = segment[:end]
    return segment.strip(" :")


def parse_calendar_html(
    html_text: str, year: int
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse term events from the fechas-importantes page (pure)."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    article = soup.find("article") or soup.body or soup
    text = article.get_text("\n", strip=True) if article else ""
    lines = [_clean(line) for line in text.splitlines() if line.strip()]
    year_match = _YEAR_RE.search(text)
    page_year = int(year_match.group(1)) if year_match else None
    diagnostics: dict[str, Any] = {
        "page_year": page_year,
        "sections_found": [],
        "applies_to_year": page_year == year,
    }
    if page_year != year:
        return [], diagnostics
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines:
        folded = _fold(line)
        if folded in SECTION_TERMS:
            current = folded
            sections[current] = []
            diagnostics["sections_found"].append(folded)
            continue
        if current is not None:
            sections[current].append(line)
    events: list[dict[str, Any]] = []
    for heading, term_list in SECTION_TERMS.items():
        block_lines = sections.get(heading)
        if not block_lines:
            continue
        joined = " ".join(block_lines)
        values: dict[str, str] = {}
        for key, label in _EVENT_FIELDS:
            folded_label = _fold(label)
            folded_joined = _fold(joined)
            start = folded_joined.find(folded_label)
            if start < 0:
                continue
            value_start = start + len(folded_label)
            value = joined[value_start : value_start + 160].strip(" :")
            stop = len(value)
            for _other_key, other_label in _EVENT_FIELDS:
                stop_at = _fold(value).find(_fold(other_label))
                if stop_at > 0:
                    stop = min(stop, stop_at)
            values[key] = _clean(value[:stop])
        for modality, period in term_list:
            term_values = dict(values)
            if "periodo_lectivo" in term_values:
                term_values["periodo_lectivo"] = _split_periodo_lectivo(
                    term_values["periodo_lectivo"], modality
                )
            for key, value in term_values.items():
                if value:
                    events.append(
                        {
                            "year": year,
                            "modality": modality,
                            "period": period,
                            "label": key,
                            "value": value,
                        }
                    )
    events.sort(key=lambda e: (e["modality"], e["period"], e["label"]))
    return events, diagnostics


class CalendarClient(UnaApiClient):
    """Downloader for the UNA academic calendar page."""

    def __init__(self) -> None:
        super().__init__()

    def fetch_events(self, year: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        response = self.get_with_retries(CALENDAR_URL)
        events, diagnostics = parse_calendar_html(response.text, year)
        if not events and not diagnostics.get("applies_to_year"):
            # The registro page occasionally serves a variant without the
            # year heading; retry once after a short pause (measured run
            # produced an empty events file without any error).
            time.sleep(2.0)
            response = self.get_with_retries(CALENDAR_URL)
            events, diagnostics = parse_calendar_html(response.text, year)
        return events, diagnostics

    def download_raw(
        self, raw_dir: Path, year: int
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        events, diagnostics = self.fetch_events(year)
        if not diagnostics.get("applies_to_year"):
            print(
                f"[calendar] WARNING: page year={diagnostics.get('page_year')} "
                f"does not match --year {year}; no events attached",
                flush=True,
            )
        calendar_dir = raw_dir / "calendar"
        calendar_dir.mkdir(parents=True, exist_ok=True)
        (calendar_dir / "events.json").write_text(
            json.dumps(
                {"year": year, "events": events, "diagnostics": diagnostics},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return events, diagnostics
