"""Source-derived registry: campuses, academic units, modalities and terms.

The registry is built exclusively from the UCR source responses downloaded in
the current run (CEA page, Cortes historicos, GGH historicas index and the
official academic calendar PDF). Nothing is read from a previous run.

Campaign/campus codes and names are the 13 official GGH/Cortes recintos
(``"11".."81"``). Academic units do not exist as codes in any UCR source: the
CEA table names an Escuela/Facultad per carrera and the GGH guides name an
Escuela per ficha. Both go through :func:`unit_slug`, a stable ASCII slug
derived from the name, so catalog and offering units stay consistent.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claustrum_publisher.text import remove_accents

# (code, display name) in official code order. Display names are accent-free
# uppercase, as they appear in the GGH link texts and Cortes combo.
RECINTOS: tuple[tuple[str, str], ...] = (
    ("11", "CIUDAD UNIVERSITARIA RODRIGO FACIO"),
    ("21", "RECINTO DE SAN RAMON"),
    ("22", "RECINTO DE GRECIA"),
    ("31", "RECINTO DE TURRIALBA"),
    ("32", "RECINTO DE PARAISO"),
    ("33", "RECINTO DE GUAPILES"),
    ("41", "RECINTO DE LIBERIA"),
    ("42", "RECINTO DE SANTA CRUZ"),
    ("51", "RECINTO DE LIMON"),
    ("52", "RECINTO SIQUIRRES"),
    ("61", "RECINTO DE PUNTARENAS"),
    ("71", "RECINTO DE GOLFITO"),
    ("81", "RECINTO ALAJUELA"),
)

RECINTO_CODES: tuple[str, ...] = tuple(code for code, _name in RECINTOS)

# CEA SEDES column fallback map: (phrase matched accent-free in the SEDES
# cell, recintos of that sede in preference order). The Cortes matrix is
# authoritative by carrera code; this map is only used when a carrera code is
# absent from Cortes, and then only the FIRST recinto of each matched sede is
# used (with a diagnostic in the catalog coverage manifest):
#   Rodrigo Facio               -> 11
#   Sede de Occidente           -> 21 (San Ramon; Grecia 22 also belongs to
#                                  Occidente but is reached via Cortes)
#   Recinto de Tacares          -> 22 (Tacares is the Grecia campus of the
#                                  Sede de Occidente)
#   Sede del Atlantico          -> 31 (Turrialba; Paraiso 32 / Guapiles 33
#                                  belong to the Atlantico too)
#   Sede de Guanacaste          -> 41 (Liberia; Santa Cruz 42 exists too)
#   Sede del Caribe             -> 51 (Limon; Siquirres 52 exists too)
#   Sede del Pacifico           -> 61
#   Sede del Sur                -> 71
#   Alajuela (interuniversitaria) -> 81
SEDE_PHRASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("RODRIGO FACIO", ("11",)),
    ("TACARES", ("22",)),
    ("GRECIA", ("22",)),
    ("SEDE DE OCCIDENTE", ("21", "22")),
    ("SEDE DEL ATLANTICO", ("31", "32", "33")),
    ("PARAISO", ("32",)),
    ("GUAPILES", ("33",)),
    # The CEA page also spells it once without the accent ("Gupiles").
    ("GUPILES", ("33",)),
    ("SEDE DE GUANACASTE", ("41", "42")),
    ("SANTA CRUZ", ("42",)),
    ("SEDE DEL CARIBE", ("51", "52")),
    ("SIQUIRRES", ("52",)),
    ("SEDE DEL PACIFICO", ("61",)),
    ("SEDE DEL SUR", ("71",)),
    ("ALAJUELA", ("81",)),
)

_SLUG_SEP_RE = re.compile(r"[^A-Z0-9]+")


def unit_slug(name: str) -> str:
    """Stable academic-unit code derived from an Escuela/Facultad name.

    Accent-free uppercase with every run of non-alphanumerics collapsed to a
    single ``-`` (``"Administracion de Negocios"`` ->
    ``"ADMINISTRACION-DE-NEGOCIOS"``). The same function is used for CEA
    Escuela values (catalog) and GGH guide header Escuela values
    (offerings), which keeps both sides consistent.
    """
    slug = _SLUG_SEP_RE.sub("-", remove_accents(name or "").upper()).strip("-")
    return slug or "SIN-ESCUELA"


def map_sedes_to_recintos(sedes_text: str) -> list[str]:
    """Fallback sede->recinto mapping for the CEA SEDES column.

    The SEDES cell concatenates sede names without separators
    (``"Rodrigo Facio Sede de Occidente Sede Interun. de Alajuela"``). For
    each known phrase present in the cell only the first (preferred) recinto
    is returned; the Cortes matrix stays the authoritative source.
    """
    haystack = remove_accents(sedes_text or "").upper()
    found: list[str] = []
    for phrase, recintos in SEDE_PHRASES:
        if phrase in haystack and recintos[0] not in found:
            found.append(recintos[0])
    return sorted(found)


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

    def campus_codes(self) -> list[str]:
        return [campus.code for campus in self.campuses]

    def unit_codes(self) -> list[str]:
        return [unit.code for unit in self.units]


def _read_json(path: Path) -> Any:
    if not path.exists():
        msg = f"Required source file not found: {path}"
        raise FileNotFoundError(msg)
    return json.loads(path.read_text(encoding="utf-8"))


def _load_cea_rows(raw_dir: Path) -> list[dict[str, Any]]:
    payload = _read_json(raw_dir / "cea" / "cea.json")
    rows = payload.get("rows") if isinstance(payload, dict) else None
    return rows if isinstance(rows, list) else []


def _load_guia_index(raw_dir: Path) -> dict[str, Any]:
    path = raw_dir / "guia" / "guia_index.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


MODALITY_SEMESTRE = ModalityRecord(code="SEMESTRE", name="SEMESTRE", periods=2)
MODALITY_VERANO = ModalityRecord(code="VERANO", name="VERANO", periods=1)


def build_registry(raw_dir: Path, year: int) -> Registry:
    """Build the registry from the raw source snapshot of this run.

    Modalities: ``SEMESTRE`` (periods 1-2, from GGH ciclos I-II) always;
    ``VERANO`` (period 1, from GGH ciclo III) only when the GGH historicas
    index for this run lists a ciclo 3 of ``year`` under tipo
    ``1_1 SEMESTRAL-ORDIARIA``. The cuatrimestral tipo ``2_1`` is not
    downloaded in this version, so no ``CUATRIMESTRE`` modality is created.

    Units start as the CEA Escuela/Facultad values (slug -> name); offering
    units discovered later in the guides are merged by the pipeline.
    """
    campuses = [
        CampusRecord(code=code, name=name) for code, name in RECINTOS
    ]

    unit_names: dict[str, str] = {}
    for row in _load_cea_rows(raw_dir):
        escuela = str(row.get("escuela") or "").strip()
        if not escuela:
            continue
        slug = unit_slug(escuela)
        current = unit_names.get(slug)
        if current is None or len(escuela) > len(current):
            unit_names[slug] = escuela
    units = [
        UnitRecord(code=code, name=name)
        for code, name in sorted(unit_names.items())
    ]

    index = _load_guia_index(raw_dir)
    ciclos = index.get("ciclos_por_anio", {}).get(str(year), [])
    modalities = [MODALITY_SEMESTRE]
    if 3 in ciclos:
        modalities.append(MODALITY_VERANO)

    events_by_term = _load_calendario_events(raw_dir, year)
    terms = [
        TermRecord(
            key=TermKey(year=year, modality=modality.code, period=period),
            events=list(events_by_term.get((modality.code, period), [])),
        )
        for modality in modalities
        for period in range(1, modality.periods + 1)
    ]

    return Registry(
        year=year,
        campuses=campuses,
        units=units,
        modalities=modalities,
        terms=terms,
    )


# ---------------------------------------------------------------------------
# Official academic calendar (ORI PDF): term events for the snapshot terms.
# ---------------------------------------------------------------------------

_DATE_RE = re.compile(r"\d{2}-\d{2}-\d{4}")

# (label prefix in the ORI table, event type, name, dates per term kind)
# "single" rows carry 3 dates (I, II, III ciclo); "range" rows carry 6
# (inicio/fin per ciclo).
_CALENDARIO_EVENTS: tuple[tuple[str, str, str, str], ...] = (
    ("GUÍA DE HORARIOS (Publicación)", "guia_horarios", "Guía de horarios (publicación)", "single"),
    ("PREMATRÍCULA ORDINARIA", "prematricula_ordinaria", "Prematrícula ordinaria", "range"),
    ("MATRÍCULA ORDINARIA", "matricula_ordinaria", "Matrícula ordinaria", "range"),
    ("PUBLICACIÓN DE CUPOS DISPONIBLES PARA LA PREMATRÍCULA DE INCLUSIÓN WEB", "publicacion_cupos_inclusion", "Publicación de cupos para prematrícula de inclusión web", "single"),
    ("PREMATRÍCULA DE INCLUSIÓN WEB", "prematricula_inclusion_web", "Prematrícula de inclusión web", "range"),
    ("MATRÍCULA DE INCLUSIÓN WEB", "matricula_inclusion_web", "Matrícula de inclusión web", "range"),
    ("INICIO DE LECCIONES", "inicio_lecciones", "Inicio de lecciones", "single"),
    ("FIN DE LECCIONES", "fin_lecciones", "Fin de lecciones", "single"),
    ("EXÁMENES FINALES", "examenes_finales", "Exámenes finales", "range"),
    ("PREMATRÍCULA DE APROVECHAMIENTO DE CUPOS", "prematricula_aprovechamiento", "Prematrícula de aprovechamiento de cupos", "range"),
    ("MATRÍCULA DE APROVECHAMIENTO DE CUPOS", "matricula_aprovechamiento", "Matrícula de aprovechamiento de cupos", "range"),
)

_TERM_BY_CICLO_INDEX: tuple[tuple[str, int], ...] = (
    ("SEMESTRE", 1),
    ("SEMESTRE", 2),
    ("VERANO", 1),
)


def _iso_date(raw: str) -> str:
    day, month, year = raw.split("-")
    return f"{year}-{month}-{day}"


def parse_calendario_events(
    page_texts: list[str],
) -> dict[tuple[str, int], list[dict[str, Any]]]:
    """Extract term events from the ORI calendar PDF page texts.

    Only section 3.1 (ORI, "Calendario de matrícula semestral") is read: the
    slice between its heading and the 3.2 heading. Each known row label is
    searched line by line inside the slice and dates are collected until the
    expected count (3 single / 6 range) is reached or the next known label
    starts. Returns ``{(modality, period): [event, ...]}`` with events in
    API shape (``type``/``name``/``startsOn``/``endsOn``).
    """
    lines: list[str] = []
    for text in page_texts:
        lines.extend(text.splitlines())

    start = None
    for idx, line in enumerate(lines):
        if line.strip().startswith("3.1. Oficina de Registro"):
            window = " ".join(lines[idx : idx + 8]).lower()
            if "calendario de matrícula semestral" in window:
                start = idx
                break
    if start is None:
        return {}
    end = len(lines)
    for idx in range(start + 1, len(lines)):
        if lines[idx].strip().startswith("3.2."):
            end = idx
            break
    section = lines[start:end]

    labels = tuple(label for label, _t, _n, _k in _CALENDARIO_EVENTS)

    def _is_label(line: str) -> bool:
        stripped = line.strip()
        return any(stripped.startswith(label) for label in labels)

    raw_events: dict[str, dict[str, Any]] = {}
    for label, ev_type, ev_name, kind in _CALENDARIO_EVENTS:
        expected = 3 if kind == "single" else 6
        dates: list[str] = []
        for idx, line in enumerate(section):
            if not line.strip().startswith(label):
                continue
            for following in section[idx : idx + 10]:
                if dates and _is_label(following) and following is not line:
                    break
                dates.extend(_DATE_RE.findall(following))
                if len(dates) >= expected:
                    break
            break
        if dates:
            raw_events[ev_type] = {
                "name": ev_name,
                "kind": kind,
                "dates": dates[:expected],
            }

    by_term: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for ev_type, info in raw_events.items():
        kind = info["kind"]
        for ciclo_idx, term_key in enumerate(_TERM_BY_CICLO_INDEX):
            if kind == "single":
                if ciclo_idx >= len(info["dates"]):
                    continue
                starts = ends = _iso_date(info["dates"][ciclo_idx])
            else:
                pair = info["dates"][ciclo_idx * 2 : ciclo_idx * 2 + 2]
                if len(pair) < 2:
                    continue
                starts, ends = _iso_date(pair[0]), _iso_date(pair[1])
            by_term.setdefault(term_key, []).append(
                {
                    "type": ev_type,
                    "name": info["name"],
                    "startsOn": starts,
                    "endsOn": ends,
                }
            )
    return by_term


def _load_calendario_events(
    raw_dir: Path, year: int
) -> dict[tuple[str, int], list[dict[str, Any]]]:
    path = raw_dir / "calendario" / "calendario.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("year") != year:
        return {}
    events = payload.get("events") or {}
    parsed: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for key, rows in events.items():
        modality, _, period = str(key).partition("|")
        if modality and period.isdigit() and isinstance(rows, list):
            parsed[(modality, int(period))] = list(rows)
    return parsed
