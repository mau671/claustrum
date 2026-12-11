"""Source-derived registry: campuses, academic units, modality and terms.

The registry is built exclusively from this run's downloads: the degree
fichas (matriz carrera x sede) and the study-plan PDF headers, which carry
the unit sigla (``Carrera: ISW ...``). Nothing is read from a previous run.
UTN teaches in cuatrimestres: one ``CUATRIMESTRE`` modality with 3 periods
per year.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_text

from src.infra.utn_site.discovery import CAMPUS_NAMES
from src.infra.utn_site.discovery import normalize_plan_url
from src.infra.utn_site.pdf import pdf_lines
from src.infra.utn_site.pdf import parse_plan_header

MODALITY_CODE = "CUATRIMESTRE"
PERIODS_PER_YEAR = 3

_ROMAN_PERIODS = {"I": 1, "II": 2, "III": 3, "IV": 4}
_MONTHS = {
    "ENERO": 1,
    "FEBRERO": 2,
    "MARZO": 3,
    "ABRIL": 4,
    "MAYO": 5,
    "JUNIO": 6,
    "JULIO": 7,
    "AGOSTO": 8,
    "SETIEMBRE": 9,
    "SEPTIEMBRE": 9,
    "OCTUBRE": 10,
    "NOVIEMBRE": 11,
    "DICIEMBRE": 12,
}
_SPANISH_DATE_RE = re.compile(
    r"(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚÚÑ]+)(?:\s+DE\s+(\d{4}))?", re.I
)
_CAL_HEADER_RE = re.compile(r"^(I{1,3}|IV)\s+CUATRIMESTRE\s+(\d{4})\s*$")
_CAL_RANGE_RE = re.compile(r"^DEL\s+.+\s+AL\s+.+$")


@dataclass(frozen=True)
class TermKey:
    year: int
    modality: str
    period: int

    @property
    def external_key(self) -> str:
        return f"{self.year}_{self.modality}_{self.period}"

    def as_dict(self) -> dict[str, Any]:
        return {"year": self.year, "modality": self.modality, "period": self.period}


@dataclass
class CampusRecord:
    code: str
    name: str
    units: list[str] = field(default_factory=list)


@dataclass
class UnitRecord:
    code: str
    name: str
    campuses: list[str] = field(default_factory=list)


@dataclass
class ModalityRecord:
    code: str
    name: str
    periods: int


@dataclass
class TermRecord:
    key: TermKey
    events: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Registry:
    year: int
    campuses: list[CampusRecord]
    units: list[UnitRecord]
    modalities: list[ModalityRecord]
    terms: list[TermRecord]
    # ficha URL -> unit code (internal wiring for catalog coverage).
    ficha_units: dict[str, str] = field(default_factory=dict)

    def campus_codes(self) -> list[str]:
        return [campus.code for campus in self.campuses]

    def unit_codes(self) -> list[str]:
        return [unit.code for unit in self.units]

    def campus_by_name(self) -> dict[str, str]:
        """Map the source campus name to the campus code."""
        return {normalize_text(campus.name): campus.code for campus in self.campuses}


def _read_json(path: Path) -> Any:
    if not path.exists():
        msg = f"Required source file not found: {path}"
        raise FileNotFoundError(msg)
    return json.loads(path.read_text(encoding="utf-8"))


def _plain_month(value: str) -> str:
    """Uppercase month name without accents (accent-insensitive lookup)."""
    text = value.upper()
    for accented, plain in (("ÁÀÄ", "A"), ("ÉÈË", "E"), ("ÍÌÏ", "I"), ("ÓÒÖ", "O"), ("ÚÙÜ", "U")):
        for ch in accented:
            text = text.replace(ch, plain)
    return text.strip()


def _parse_spanish_date(text: str, default_year: int) -> date | None:
    match = _SPANISH_DATE_RE.search(text.upper())
    if not match:
        return None
    month = _MONTHS.get(_plain_month(match.group(2)))
    if month is None:
        return None
    year = int(match.group(3)) if match.group(3) else default_year
    try:
        return date(year, month, int(match.group(1)))
    except ValueError:
        return None


def parse_calendar_events(
    lines: list[str], year: int
) -> dict[tuple[int, int], list[dict[str, Any]]]:
    """Parse term events from institutional-calendar PDF text lines.

    Returns ``{(year, period): [events]}`` for the requested ``year`` only,
    using the repeated ``<ROMAN> CUATRIMESTRE <year>`` / ``DEL .. AL ..``
    headers plus the ``Inicio/Fin del periodo lectivo`` activity dates.
    """
    events: dict[tuple[int, int], list[dict[str, Any]]] = {}
    seen: set[tuple[int, int, str]] = set()

    def add(period: int, event_year: int, kind: str, value: date | None) -> None:
        if value is None or event_year != year:
            return
        key = (event_year, period, kind)
        if key in seen:
            return
        seen.add(key)
        events.setdefault((event_year, period), []).append(
            {"type": kind, "date": value.isoformat()}
        )

    current_period: int | None = None
    current_year: int | None = None
    pending_kind: str | None = None
    for raw in lines:
        line = raw.strip()
        upper = line.upper()
        header = _CAL_HEADER_RE.match(upper)
        if header:
            current_period = _ROMAN_PERIODS.get(header.group(1))
            current_year = int(header.group(2))
            pending_kind = None
            continue
        if current_period is None or current_year is None:
            continue
        if _CAL_RANGE_RE.match(upper):
            matches = list(_SPANISH_DATE_RE.finditer(upper))
            if len(matches) >= 2:
                add(
                    current_period,
                    current_year,
                    "PERIOD_START",
                    _parse_spanish_date(matches[0].group(0), current_year),
                )
                add(
                    current_period,
                    current_year,
                    "PERIOD_END",
                    _parse_spanish_date(matches[1].group(0), current_year),
                )
            pending_kind = None
            continue
        if upper == "INICIO DEL PERIODO LECTIVO":
            pending_kind = "LECTIVE_START"
            continue
        if upper == "FIN DEL PERIODO LECTIVO":
            pending_kind = "LECTIVE_END"
            continue
        if pending_kind:
            parsed = _parse_spanish_date(upper, current_year)
            if parsed is not None:
                add(current_period, current_year, pending_kind, parsed)
                pending_kind = None
    for term_events in events.values():
        term_events.sort(key=lambda event: (event["date"], event["type"]))
    return events


def calendar_file_priority(lines: list[str], year: int) -> tuple[int, int, int]:
    """Lower sorts first: official calendar of the requested year wins."""
    title = " ".join(line.strip().upper() for line in lines[:8])
    title_year_matches = 0 if f"CALENDARIO INSTITUCIONAL {year}" in title else 1
    is_summary = 1 if ("POR PROCESOS" in title or "EXTENSI" in title) else 0
    is_official = 0 if "CALENDARIO INSTITUCIONAL" in title else 1
    return (title_year_matches, is_summary, is_official)


def _calendar_events_from_raw(raw_dir: Path, year: int) -> dict[tuple[int, int], list[dict[str, Any]]]:
    calendar_dir = raw_dir / "calendar"
    merged: dict[tuple[int, int], list[dict[str, Any]]] = {}
    if not calendar_dir.exists():
        return merged
    pdf_paths = sorted(calendar_dir.glob("*.pdf"))
    lines_by_path: dict[Path, list[str]] = {}
    for path in pdf_paths:
        try:
            lines_by_path[path] = pdf_lines(path)
        except Exception:  # noqa: BLE001 - events are best effort
            lines_by_path[path] = []
    pdf_paths.sort(
        key=lambda path: (calendar_file_priority(lines_by_path[path], year), path.name)
    )
    for path in pdf_paths:
        parsed = parse_calendar_events(lines_by_path[path], year)
        for key, term_events in parsed.items():
            existing = merged.setdefault(key, [])
            known_types = {event["type"] for event in existing}
            for event in term_events:
                # First calendar file wins per event type (later summary
                # tables repeat ranges with different dates).
                if event["type"] not in known_types:
                    existing.append(event)
                    known_types.add(event["type"])
    for term_events in merged.values():
        term_events.sort(key=lambda event: (event["date"], event["type"]))
    return merged


def _sigla_from_carrera_line(carrera_line: str) -> tuple[str, str]:
    """Split ``ISW Ingeniería del Software`` into (sigla, name)."""
    text = normalize_text(carrera_line)
    parts = text.split(None, 1)
    if not parts:
        return "", ""
    sigla = parts[0]
    if re.fullmatch(r"[A-Z][A-Z0-9]{1,7}", sigla) and len(parts) == 2:
        return sigla, parts[1].strip()
    return "", text


def _plan_headers_by_ficha(
    raw_dir: Path, fichas: list[dict[str, Any]]
) -> tuple[dict[str, Counter], dict[str, Counter]]:
    """Vote, per ficha URL, the unit sigla/name from its plan PDF headers."""
    manifest_path = raw_dir / "plans" / "manifest.json"
    manifests: list[dict[str, Any]] = []
    if manifest_path.exists():
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifests = loaded if isinstance(loaded, list) else []
    by_url = {
        normalize_plan_url(str(item.get("url", ""))) or str(item.get("url", "")): item
        for item in manifests
    }
    votes_by_ficha: dict[str, Counter] = {}
    names_by_ficha: dict[str, Counter] = {}
    for ficha in fichas:
        ficha_url = str(ficha.get("url", ""))
        votes: Counter = Counter()
        names: Counter = Counter()
        for plan_url in ficha.get("plan_urls", []) or []:
            entry = by_url.get(normalize_plan_url(str(plan_url)) or str(plan_url))
            if not entry or entry.get("status") != "saved" or not entry.get("path"):
                continue
            path = raw_dir / str(entry["path"])
            if not path.exists():
                continue
            try:
                header = parse_plan_header(pdf_lines(path, max_pages=2))
            except Exception:  # noqa: BLE001 - unreadable PDF votes nothing
                continue
            sigla, name = _sigla_from_carrera_line(header.get("carrera_line", ""))
            if not sigla:
                sigla = normalize_text(header.get("ref_sigla", ""))
            if sigla:
                votes[sigla] += 1
                if name:
                    names[(sigla, name)] += 1
        votes_by_ficha[ficha_url] = votes
        names_by_ficha[ficha_url] = names
    return votes_by_ficha, names_by_ficha


def build_registry(raw_dir: Path, year: int) -> Registry:
    """Build the registry from this run's fichas and plan PDF headers."""
    fichas_payload = _read_json(raw_dir / "carreras" / "fichas.json")
    fichas = fichas_payload if isinstance(fichas_payload, list) else []
    votes_by_ficha, names_by_ficha = _plan_headers_by_ficha(raw_dir, fichas)

    unit_names: dict[str, str] = {}
    unit_campuses: dict[str, set[str]] = {}
    ficha_units: dict[str, str] = {}
    for ficha in fichas:
        ficha_url = str(ficha.get("url", ""))
        title = normalize_text(ficha.get("title", "")) or ficha_url
        votes = votes_by_ficha.get(ficha_url) or Counter()
        if votes:
            # Most voted sigla; ties resolve to the smallest code.
            sigla = sorted(votes.items(), key=lambda item: (-item[1], item[0]))[0][0]
        else:
            slug = re.sub(r"[^A-Z0-9]+", "_", title).strip("_")[:24]
            sigla = slug or "UNKNOWN"
        ficha_units[ficha_url] = sigla
        names = names_by_ficha.get(ficha_url) or Counter()
        unit_name = title
        sigla_names = [
            (count, name)
            for (code, name), count in names.items()
            if code == sigla and name
        ]
        if sigla_names:
            sigla_names.sort(key=lambda item: (-item[0], item[1]))
            unit_name = sigla_names[0][1]
        current = unit_names.get(sigla)
        if current is None or len(unit_name) > len(current):
            unit_names[sigla] = unit_name
        for campus_code in ficha.get("campus_codes", []) or []:
            code = normalize_text(campus_code)
            if code in CAMPUS_NAMES:
                unit_campuses.setdefault(sigla, set()).add(code)

    # Taxonomy union: every sigla voted by any plan header becomes a unit,
    # even when it lost its ficha's majority vote (plans are keyed by their
    # own header sigla, e.g. ACOEX/CP/DE/LI). Implied campuses come from the
    # matriz of the fichas whose plans voted the sigla — the same source
    # plan.campuses is built from. Names: most-voted header name for the
    # sigla across fichas, else the voting ficha's title, else the code
    # (surfaced in catalog coverage as units_named_by_code).
    aggregated_header_names: dict[str, Counter] = {}
    for names_counter in names_by_ficha.values():
        for (code, name), count in names_counter.items():
            if name:
                aggregated_header_names.setdefault(code, Counter())[name] += count
    for ficha in fichas:
        ficha_url = str(ficha.get("url", ""))
        ficha_title = normalize_text(ficha.get("title", "")) or ficha_url
        for sigla in votes_by_ficha.get(ficha_url) or {}:
            if sigla not in unit_names:
                header_names = aggregated_header_names.get(sigla) or Counter()
                if header_names:
                    unit_names[sigla] = sorted(
                        header_names.items(), key=lambda item: (-item[1], item[0])
                    )[0][0]
                else:
                    unit_names[sigla] = ficha_title or sigla
            for campus_code in ficha.get("campus_codes", []) or []:
                code = normalize_text(campus_code)
                if code in CAMPUS_NAMES:
                    unit_campuses.setdefault(sigla, set()).add(code)

    campus_units: dict[str, set[str]] = {code: set() for code in CAMPUS_NAMES}
    for sigla, campuses in unit_campuses.items():
        for campus in campuses:
            campus_units[campus].add(sigla)
    campuses = [
        CampusRecord(
            code=code,
            name=CAMPUS_NAMES[code],
            units=sorted(campus_units[code]),
        )
        for code in sorted(CAMPUS_NAMES)
    ]
    units = [
        UnitRecord(
            code=code,
            name=unit_names.get(code, code) or code,
            campuses=sorted(unit_campuses.get(code, set())),
        )
        for code in sorted(unit_names)
    ]

    modality = ModalityRecord(
        code=MODALITY_CODE, name=MODALITY_CODE, periods=PERIODS_PER_YEAR
    )
    events_by_term = _calendar_events_from_raw(raw_dir, year)
    terms = [
        TermRecord(
            key=TermKey(year=year, modality=MODALITY_CODE, period=period),
            events=list(events_by_term.get((year, period), [])),
        )
        for period in range(1, PERIODS_PER_YEAR + 1)
    ]
    return Registry(
        year=year,
        campuses=campuses,
        units=units,
        modalities=[modality],
        terms=terms,
        ficha_units=ficha_units,
    )
