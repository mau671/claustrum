"""Source-derived registry: campuses, academic units, modalities and terms.

The registry is built exclusively from the ITCR source responses downloaded in
the current run. Nothing is read from a previously persisted ``data.json``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_text

_CAMPUS_HTML_RE = re.compile(r"<span value='([^']+)'>([^<]+)</span>")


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

    def campus_by_name(self) -> dict[str, str]:
        """Map the source ``DSC_SEDE`` name to the campus code."""
        return {normalize_text(campus.name): campus.code for campus in self.campuses}


def _read_json(path: Path) -> Any:
    if not path.exists():
        msg = f"Required source file not found: {path}"
        raise FileNotFoundError(msg)
    return json.loads(path.read_text(encoding="utf-8"))


def _read_campus_names(raw_dir: Path) -> dict[str, str]:
    """Merge the JSON and HTML campus catalogues, as the old processor did.

    The HTML catalogue sometimes carries the long official name while the JSON
    endpoint carries a short one. Preferring the longer value keeps the
    ``DSC_SEDE`` join used by the offering guide working.
    """
    json_payload = _read_json(raw_dir / "campus" / "carga_sedes_json.json")
    json_sedes = {
        str(item["key"]).strip(): normalize_text(item.get("data", ""))
        for item in json_payload.get("sedes", [])
        if item.get("key")
    }

    html_path = raw_dir / "campus" / "carga_sedes_tds_lib.html"
    html_sedes: dict[str, str] = {}
    if html_path.exists():
        html_sedes = {
            code.strip(): normalize_text(name)
            for code, name in _CAMPUS_HTML_RE.findall(
                html_path.read_text(encoding="utf-8")
            )
        }

    merged: dict[str, str] = dict(html_sedes)
    for code, name in json_sedes.items():
        current = merged.get(code)
        if current is None or len(name) > len(current):
            merged[code] = name
    return merged


def _read_units_by_campus(raw_dir: Path) -> dict[str, list[dict[str, Any]]]:
    payload = _read_json(raw_dir / "academic_unit" / "carga_carreras_json.json")
    units_by_campus: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(payload, dict):
        return units_by_campus
    for campus_code, response in payload.items():
        if not isinstance(response, dict):
            continue
        carreras = response.get("carreras", [])
        if isinstance(carreras, list):
            units_by_campus[str(campus_code)] = [
                carrera for carrera in carreras if isinstance(carrera, dict)
            ]
    return units_by_campus


def _read_modalities(raw_dir: Path) -> list[ModalityRecord]:
    payload = _read_json(raw_dir / "academic_period" / "carga_modalidad_periodos.json")
    raw_modalities = payload if isinstance(payload, list) else payload.get("modalidad", [])

    by_code: dict[str, ModalityRecord] = {}
    for item in raw_modalities:
        if not isinstance(item, dict):
            continue
        code = normalize_text(item.get("IDE_MODALIDAD"))
        if not code:
            continue
        periods_raw = item.get("CANT_PERIODOS", 0)
        try:
            periods = int(periods_raw)
        except (TypeError, ValueError):
            periods = 0
        by_code[code] = ModalityRecord(
            code=code,
            name=normalize_text(item.get("NOMBRE", code)) or code,
            periods=max(periods, 0),
        )
    return [by_code[code] for code in sorted(by_code)]


def build_registry(raw_dir: Path, year: int) -> Registry:
    """Build the registry from the raw source snapshot of this run."""
    campus_names = _read_campus_names(raw_dir)
    units_by_campus = _read_units_by_campus(raw_dir)

    unit_names: dict[str, str] = {}
    campuses: list[CampusRecord] = []
    for campus_code in sorted(campus_names):
        campus_units: set[str] = set()
        for carrera in units_by_campus.get(campus_code, []):
            code = normalize_text(carrera.get("key"))
            if not code:
                continue
            campus_units.add(code)
            name = normalize_text(carrera.get("data"))
            current = unit_names.get(code)
            if name and (current is None or len(name) > len(current)):
                unit_names[code] = name
        campuses.append(
            CampusRecord(
                code=campus_code,
                name=campus_names[campus_code],
                units=sorted(campus_units),
            )
        )

    unit_campuses: dict[str, set[str]] = {}
    for campus in campuses:
        for unit_code in campus.units:
            unit_campuses.setdefault(unit_code, set()).add(campus.code)

    units = [
        UnitRecord(
            code=code,
            name=unit_names.get(code, code) or code,
            campuses=sorted(unit_campuses.get(code, set())),
        )
        for code in sorted(unit_names)
    ]

    modalities = _read_modalities(raw_dir)
    terms = [
        TermRecord(key=TermKey(year=year, modality=modality.code, period=period))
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
