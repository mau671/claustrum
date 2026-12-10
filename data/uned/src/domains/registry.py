"""Source-derived registry: campuses (sedes), schools, modalities and terms.

Campuses come exclusively from the current instructivo PDF (pp. 26-28,
``SEDE UNIVERSITARIA | CÓDIGO | TELÉFONO | FACEBOOK`` plus the subsedes
table): 36 sedes + Estudiantes en el Exterior (31) + 4 subsedes = 41
campuses, each keyed by its numeric instructivo code.

The Horarios selector lists 62 operative venues; 21 of them (inter-
universities, carreras conjuntas, Oficina de Registro, Posgrado, privados
de libertad, the empty ``99 - `` …) are NOT instructivo campuses and are
never created as catalog campuses (see README). Events are mapped to the
consulted sede; non-registry impartición venues become diagnostics.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_text

# (code, official name) — the four UNED schools.
SCHOOLS: list[tuple[str, str]] = [
    ("ECA", "ESCUELA DE CIENCIAS DE LA ADMINISTRACIÓN"),
    ("ECE", "ESCUELA DE CIENCIAS DE LA EDUCACIÓN"),
    ("ECEN", "ESCUELA DE CIENCIAS EXACTAS Y NATURALES"),
    ("ECSH", "ESCUELA DE CIENCIAS SOCIALES Y HUMANIDADES"),
]

# UNED academic modalities: cuatrimestral (3 periods/year) and semestral (2).
MODALITY_CUATRIMESTRE = ("C", "CUATRIMESTRE", 3)
MODALITY_SEMESTRE = ("S", "SEMESTRE", 2)

_SEDE_HEADER = "Información de Sedes Universitarias"
_SEDE_STOP = "OFERTA / Licenciatura"
_CAI_HEADER_PREFIX = "CAI CÓDIGO"
_SUBSEDE_HEADER_PREFIX = "SUB SEDE"
_EMAIL_CODE_RE = re.compile(r"@uned\.ac\.cr\s+(\d{2})(?:\s|$)")
_WRAPPED_CODE_RE = re.compile(r"^(\d{2})\s+Tels?\b")
_SKIP_PREFIXES = ("CAI ", "UAI ", "Formación Juvenil")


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
        return {normalize_text(campus.name): campus.code for campus in self.campuses}


def _clean_sede_name(lines: list[str]) -> str:
    name = " ".join(lines).strip()
    # "La Reforma atiende los estudiantes de CAI ..." -> "La Reforma".
    name = re.split(r"\s+atiende\b", name, maxsplit=1)[0].strip()
    name = re.sub(r"\s+", " ", name)
    return normalize_text(name)


def parse_sedes_from_lines(lines: list[str]) -> list[dict[str, str]]:
    """Parse the instructivo sede table (pp. 26-28) from extracted PDF lines.

    Format per entry: a name line, then one or more e-mail lines carrying
    the 2-digit código (``cuheredia@uned.ac.cr 34 Tel: …``), or a wrapped
    código line (``16 Tels: …``). The CAI sub-table between its header and
    the SUB SEDE header is skipped (CAI entries are attention centers
    adscritos a una sede madre, not campuses).
    """
    start = None
    for index, line in enumerate(lines):
        if line.strip() == _SEDE_HEADER:
            start = index
            break
    if start is None:
        return []
    section = lines[start:]
    stop = len(section)
    for index, line in enumerate(section):
        if _SEDE_STOP in line:
            stop = index
            break
    section = section[:stop]

    sedes: list[dict[str, str]] = []
    seen_codes: set[str] = set()
    name_lines: list[str] = []
    in_cai_table = False
    in_table = False

    def emit(code: str) -> None:
        nonlocal name_lines
        name = _clean_sede_name(name_lines)
        name_lines = []
        if code and code not in seen_codes and name:
            seen_codes.add(code)
            sedes.append({"code": code, "name": name})

    for raw_line in section:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(_CAI_HEADER_PREFIX):
            in_cai_table = True
            name_lines = []
            continue
        if line.startswith(_SUBSEDE_HEADER_PREFIX):
            in_cai_table = False
            in_table = True
            name_lines = []
            continue
        if line.startswith("SEDE UNIVERSITARIA CÓDIGO"):
            in_table = True
            name_lines = []
            continue
        if not in_table:
            # Intro prose between the section title and the first table.
            continue
        if in_cai_table:
            continue
        # Page furniture.
        if line.startswith("Instructivo de matrícula") or line.isdigit():
            continue
        if line in (_SEDE_HEADER, "SEDE UNIVERSITARIA CÓDIGO TELÉFONO FACEBOOK"):
            continue
        if line.startswith("SUB SEDE UNIVERSITARIA"):
            continue
        code_match = _EMAIL_CODE_RE.search(line)
        if code_match:
            emit(code_match.group(1))
            continue
        if "@uned.ac.cr" in line:
            # E-mail line whose código wrapped to the next line.
            continue
        wrapped = _WRAPPED_CODE_RE.match(line)
        if wrapped:
            emit(wrapped.group(1))
            continue
        if line.startswith(_SKIP_PREFIXES):
            continue
        name_lines.append(line)
    return sorted(sedes, key=lambda row: row["code"])


_CAREER_LINE_RE = re.compile(
    r"^(?P<name>.+?)\s+(?P<code>\d{5})\s+"
    r"(?P<grado>Diplomado|Bachillerato|Licenciatura|Profesorado|Maestría|Doctorado)\b"
)
_GRADO_WORDS_RE = re.compile(r"Diplomado|Bachillerato|Licenciatura|Profesorado")
_SCHOOL_HEADING_RE = re.compile(r"^ESCUELA DE (.+?) CÓDIGO")
_CAREER_SKIP_TOKENS = (
    "Acreditada",
    "Certificada",
    "Iberoaméricana",
    "Revisar plan",
    "Para ingresar se requiere",
)


def _school_code_from_heading(heading: str) -> str:
    folded = normalize_text(heading)
    for code, name in SCHOOLS:
        if normalize_text(name) in folded:
            return code
    return ""


def parse_careers_from_lines(lines: list[str]) -> list[dict[str, Any]]:
    """Parse the instructivo «Carreras y programas» grado listings (pp. 21-23).

    Returns one row per declared degree career:
    ``{school, name, code, grados}``. Posgrado sections are skipped;
    wrapped career names are joined; accreditation continuations and
    no-grado program lines (e.g. Programa de Humanidades) are ignored.
    This enumeration drives plan discovery when a school index is blocked.
    """
    careers: list[dict[str, Any]] = []
    school = ""
    in_posgrado = False
    pending: list[str] = []
    started = False
    for raw_line in lines:
        line = re.sub(r"\s+", " ", raw_line.replace("\xa0", " ")).strip()
        if not line:
            continue
        if line == "Carreras y programas":
            started = True
            continue
        if not started:
            continue
        if "Avisos generales" in line and len(line) < 40:
            break
        if line.startswith("POSGRADOS ESCUELA"):
            in_posgrado = True
            pending = []
            continue
        heading = _SCHOOL_HEADING_RE.match(line)
        if heading:
            school = _school_code_from_heading(line)
            in_posgrado = False
            pending = []
            continue
        if not school or in_posgrado:
            continue
        if line.startswith(
            ("Instructivo de matrícula", "(", "CÓDIGO GRADO", "PROGRAMA CÓDIGO")
        ) or line.isdigit():
            continue
        # Career lines may carry accreditation suffixes on the same line;
        # try the career pattern before applying continuation-line skips.
        match = _CAREER_LINE_RE.match(line)
        if match:
            grado_zone = line[match.end("code") :]
            grados = [
                token.capitalize()
                for token in re.findall(
                    r"Diplomado|Bachillerato|Licenciatura|Profesorado",
                    grado_zone,
                    flags=re.IGNORECASE,
                )
            ]
            name = re.sub(r"\s+", " ", " ".join([*pending, match.group("name")])).strip()
            pending = []
            if name:
                careers.append(
                    {
                        "school": school,
                        "name": name,
                        "code": match.group("code"),
                        "grados": grados,
                    }
                )
            continue
        if re.search(r"\d{5}\s*$", line):
            # No-grado program line (e.g. Programa de Humanidades 00119):
            # flush pending wrapped-name fragments without emitting.
            pending = []
            continue
        if any(token in line for token in _CAREER_SKIP_TOKENS):
            # Accreditation continuation of the previous career row.
            continue
        pending.append(line)
    return careers


def load_careers(raw_dir: Path) -> list[dict[str, Any]]:
    """Parse declared degree careers from this run's instructivo PDF."""
    pdf_path = raw_dir / "instructivo" / "instructivo.pdf"
    if not pdf_path.exists():
        return []
    return parse_careers_from_lines(_extract_pdf_lines(pdf_path))


def _extract_pdf_lines(pdf_path: Path) -> list[str]:
    from pypdf import PdfReader  # deferred: only registry build needs it

    reader = PdfReader(str(pdf_path))
    lines: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        lines.extend(text.splitlines())
    return lines


def build_registry(raw_dir: Path, year: int) -> Registry:
    """Build the registry from this run's instructivo download."""
    pdf_path = raw_dir / "instructivo" / "instructivo.pdf"
    if not pdf_path.exists():
        msg = f"Instructivo PDF not found at {pdf_path}"
        raise FileNotFoundError(msg)
    sede_rows = parse_sedes_from_lines(_extract_pdf_lines(pdf_path))
    if not sede_rows:
        msg = "No sedes parsed from the instructivo sede table (pp. 26-28)"
        raise RuntimeError(msg)
    print(f"[registry] parsed {len(sede_rows)} sedes from instructivo", flush=True)

    unit_codes = [code for code, _name in SCHOOLS]
    campuses = [
        CampusRecord(code=row["code"], name=row["name"], units=list(unit_codes))
        for row in sede_rows
    ]
    campus_codes = [campus.code for campus in campuses]
    units = [
        UnitRecord(code=code, name=name, campuses=list(campus_codes))
        for code, name in SCHOOLS
    ]
    modalities = [
        ModalityRecord(
            code=MODALITY_CUATRIMESTRE[0],
            name=MODALITY_CUATRIMESTRE[1],
            periods=MODALITY_CUATRIMESTRE[2],
        ),
        ModalityRecord(
            code=MODALITY_SEMESTRE[0],
            name=MODALITY_SEMESTRE[1],
            periods=MODALITY_SEMESTRE[2],
        ),
    ]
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
