"""Pure text, classroom, group and calendar normalisation helpers.

Every helper in this module is stateless. The offering extractor and the
catalog extractor share it so a value is normalised exactly once, no matter
which source (HTML guide, JSON offer, study plan) produced it.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

WEEKDAY_BY_NAME = {
    "LUNES": 1,
    "MARTES": 2,
    "MIERCOLES": 3,
    "MIÉRCOLES": 3,
    "JUEVES": 4,
    "VIERNES": 5,
    "SABADO": 6,
    "SÁBADO": 6,
    "DOMINGO": 7,
}

GROUP_TYPE_ALIASES = {
    "GRUPO RN": "RN",
    "RN": "RN",
    "PRESENCIAL": "REGULAR",
    "REGULAR": "REGULAR",
    "CORRIENTE": "REGULAR",
    "SEMIPRESENCIAL": "SEMIPRESENCIAL",
    "VIRTUAL": "VIRTUAL",
    "ASISTIDA": "ASISTIDA",
    "TUTORIA": "TUTORIA",
    "TUTORÍA": "TUTORIA",
    "LABORATORIO": "LABORATORIO",
    "TALLER": "TALLER",
    "ENSEÑANZA REMOTA": "ENSEÑANZA REMOTA",
    "ENSENANZA REMOTA": "ENSEÑANZA REMOTA",
    "TRABAJO FINAL DE GRADUACION": "TRABAJO FINAL DE GRADUACIÓN",
    "TRABAJO FINAL DE GRADUACIÓN": "TRABAJO FINAL DE GRADUACIÓN",
    "TRABAJO FINAL DE GRADUACION (TFG)": "TRABAJO FINAL DE GRADUACIÓN",
    "TRABAJO FINAL DE GRADUACIÓN (TFG)": "TRABAJO FINAL DE GRADUACIÓN",
    "TRABAJO FINAL DE GRADUACION TFG": "TRABAJO FINAL DE GRADUACIÓN",
    "TRABAJO FINAL DE GRADUACIÓN TFG": "TRABAJO FINAL DE GRADUACIÓN",
    "TFG": "TRABAJO FINAL DE GRADUACIÓN",
}

ACADEMIC_DEGREE_ALIASES = {
    "ASOCIADO": "ASOCIADO",
    "BACHILLERATO UNIVERSITARIO": "BACHILLERATO UNIVERSITARIO",
    "BACHILLERATO": "BACHILLERATO UNIVERSITARIO",
    "DIPLOMADO": "DIPLOMADO",
    "DOCTORADO ACADEMICO": "DOCTORADO ACADÉMICO",
    "DOCTORADO ACADÉMICO": "DOCTORADO ACADÉMICO",
    "LICENCIATURA": "LICENCIATURA",
    "MAESTRIA": "MAESTRÍA",
    "MAESTRÍA": "MAESTRÍA",
    "NO OTORGA": "NO OTORGA",
}

PLACEHOLDER_PROFESSORS = {
    "SIN PROFESOR ASIGNADO",
    "(SE IMPARTE EN IDIOMA INGLES)",
    "SE IMPARTE EN IDIOMA INGLES",
    "SE IMPARTE EN IDIOMA INGLÉS",
    "(SE IMPARTE EN IDIOMA INGLÉS)",
}

_GROUP_CODE_RE = re.compile(r"^\d+$")
_GROUP_PREFIXED_RE = re.compile(r"^[A-Za-z]+0*\d+$")
_GROUP_TRAILING_DIGITS_RE = re.compile(r"(\d+)$")
_CLASSROOM_RE = re.compile(r"^([A-Z0-9]{1,5})-([0-9]{1,3})$")


def normalize_text(value: object) -> str:
    """Uppercase and trim a value; ``None`` becomes an empty string."""
    if value is None:
        return ""
    return str(value).upper().strip()


def remove_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def canonical_group_code(value: Any) -> int | str:
    """Return the canonical group code as an ``int`` when it is numeric.

    ``^\\d+$`` (``"001"``) and ``^[A-Za-z]+0*\\d+$`` (``"gr1"``, ``"G01"``)
    collapse to their integer value. Values with interleaved letters (for
    example ``"A1B2"``) are returned trimmed and untouched as strings so an
    unexpected format is reported instead of silently rewritten; the
    per-university processor decides what to do with those (guardrail).
    """
    if isinstance(value, bool):
        return str(value).strip()
    if isinstance(value, int):
        return value
    text = str(value if value is not None else "").strip()
    if _GROUP_CODE_RE.match(text):
        return int(text)
    if _GROUP_PREFIXED_RE.match(text):
        match = _GROUP_TRAILING_DIGITS_RE.search(text)
        if match is not None:
            return int(match.group(1))
    return text


def normalize_group_code(value: Any) -> int | str:
    """Alias for :func:`canonical_group_code`."""
    return canonical_group_code(value)


def group_code_as_int(value: Any) -> int:
    """Return the canonical group code as an integer.

    The public snapshot and REST contract use integer ``groupNumber``
    values. The parser normalises through :func:`canonical_group_code`
    first, which is what keeps ``"001"``, ``"01"``, ``"gr1"`` and ``1``
    from becoming different groups.
    """
    canonical = canonical_group_code(value)
    if isinstance(canonical, bool) or not isinstance(canonical, int):
        msg = f"Group code is not numeric: {value!r}"
        raise ValueError(msg)
    return canonical


def normalize_group_type(value: object) -> str:
    """Map a raw group type to its canonical catalogue value.

    Unknown values are returned normalised and untouched: a new type published
    by the ITCR must never drop a group.
    """
    normalized = remove_accents(normalize_text(value))
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return GROUP_TYPE_ALIASES.get(normalized, normalized)


def normalize_academic_degree(value: object) -> str:
    """Map a raw degree string onto the closed academic-degree catalogue."""
    normalized = remove_accents(normalize_text(value))
    return ACADEMIC_DEGREE_ALIASES.get(normalized, "NO OTORGA")


def normalize_classroom(value: object) -> str | None:
    """Return the canonical ``BUILDING-NNN`` classroom or ``None``.

    Empty values and the placeholder ``NO DISPONIBLE`` mean "no classroom".
    Anything that does not match the ITCR pattern is returned trimmed.
    """
    classroom = str(value or "").strip()
    if not classroom or classroom.upper() == "NO DISPONIBLE":
        return None
    match = _CLASSROOM_RE.fullmatch(classroom)
    if not match:
        return classroom
    building, number = match.group(1), int(match.group(2))
    return f"{building}-{number:03d}"


def weekday_from_name(value: object) -> int | None:
    """Map a Spanish weekday name to the ISO weekday number (1-7)."""
    return WEEKDAY_BY_NAME.get(remove_accents(normalize_text(value)))


def is_placeholder_professor_name(value: object) -> bool:
    normalized = remove_accents(normalize_text(value))
    return normalized in PLACEHOLDER_PROFESSORS


def integer_or_zero(value: Any) -> int:
    text = str(value if value is not None else "").strip()
    if text.lstrip("-").isdigit():
        return int(text)
    return 0
