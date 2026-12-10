"""Parser for the UTN JasperReports schedule-guide PDFs.

Adapted from the measured spike parser (script 15). The guide text layer
glues ``<cupo> <mat> <PROFESOR><Aula><CÓDIGO> <MATERIA> <gr> <horario><Tipo>``
into single buffer rows; the course code is recovered by enumerating hyphen
positions and preferring known prefixes. Schedules use day codes
L/M/K/J/V/S/D (K = miércoles because M is martes) in ``K de 18:00 a 21:59``
form, with multiple sessions separated by `` // ``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.infra.utn_site.discovery import campus_code_from_name
from src.infra.utn_site.pdf import pdf_lines

# Versioned prefix catalogue learned from the plans (spike script 15).
KNOWN_PREFIXES = {
    "AAI", "AA", "AC", "AD", "ADC", "CB", "COFI", "ISW", "DG", "FH", "MP",
    "TCU", "AGRH", "AGRHEL", "COEX", "CP", "FP", "GCSC", "IGA", "ILE",
    "IMAIS", "ISOA", "ITA", "ITI", "ME", "GAE", "GEC", "GEE", "IA", "IER",
    "ICFVS", "ISPA", "MV", "ACCI", "ASA", "ASAB", "GEHG", "IEL", "IEM",
    "IMRH", "IPC", "IPRI", "LI", "MT", "TEI", "EH", "IAC", "IEA", "IDCAD",
    "IDITA", "IDTEC", "DEEL", "EL", "TFG", "GAMP", "CPEL", "ILEOPT",
    "IEAOPT", "IMAISEL", "ITAEL", "ITIEL", "ISPAEL", "ICFVSEL", "IEMEL",
    "IGAEL", "AAIEL", "GENIA", "AREZ", "CELA",
}
TIPOS = [
    "Presencial", "Híbrido", "Hibrido", "Virtual", "Aprendizaje", "Tutoría",
    "Tutoria", "Mixto", "Suficiencia", "En línea",
]
WEEKDAY_BY_CODE = {"L": 1, "M": 2, "K": 3, "J": 4, "V": 5, "S": 6, "D": 7}
_ROMAN_PERIODS = {"I": 1, "II": 2, "III": 3, "IV": 4}
_PERIOD_RE = re.compile(r"Periodo\s+(I{1,3}|IV)\s*-\s*(\d{4})")
_HORARIO_RE = re.compile(
    r"([LMKJVS D](?:\s*,\s*[LMKJVS D])?\s+de\s+\d{1,2}:\d{2}\s+a\s+\d{1,2}:\d{2}"
    r"(?:\s*//\s*[LMKJVS D]\s+de\s+\d{1,2}:\d{2}\s+a\s+\d{1,2}:\d{2})*)"
)
_SESSION_RE = re.compile(
    r"^([LMKJVS D])\s+de\s+(\d{1,2}):(\d{2})\s+a\s+(\d{1,2}):(\d{2})$"
)
_AULA_MARKERS = [
    "Aula", "Lab.", "Lab ", "Gim.", "Auditorio", "Corredores", "Guápiles",
    "AulaUNED",
]
_SEDE_LINE_RE = re.compile(
    r"^Sede (de |del )?(Central|Atenas|Guanacaste|San Carlos|Pacífico)$"
)


def find_code(rest: str) -> tuple[int, int, str, str] | None:
    """Find the course code glued inside ``rest`` (spike ``find_code``).

    Enumerates hyphen positions (handles ``402AAI-1011``, ``UNEDAAI-111``,
    ``A-02AA-0311``, ``TCU-104A``, ``MP-TFG``) plus no-hyphen codes such as
    ``IDCAD01``. Prefers known prefixes, then earliest end, then longest
    prefix.
    """
    candidates: list[tuple[int, int, str, str]] = []
    for hyphen in re.finditer(r"-", rest):
        start = hyphen.start()
        suffix_match = re.match(
            r"([A-Z0-9]{1,6})(?=\s+[A-ZÁÉÍÓÚÜÑ])", rest[start + 1 :]
        )
        if not suffix_match:
            continue
        suffix = suffix_match.group(1)
        boundary = start
        while boundary > 0 and rest[boundary - 1].isalpha() and rest[boundary - 1].isascii():
            boundary -= 1
        for length in range(2, 9):
            if start - length < boundary:
                break
            prefix = rest[start - length : start]
            if prefix.isalpha() and prefix.isascii():
                candidates.append(
                    (start - length, start + 1 + len(suffix), f"{prefix}-{suffix}", prefix)
                )
    for match in re.finditer(r"([A-Z]{3,}\d{2})(?=\s+[A-ZÁÉÍÓÚÜÑ])", rest):
        code = match.group(1)
        letters_match = re.match(r"[A-Z]+", code)
        assert letters_match is not None
        letters = letters_match.group(0)
        digits = code[len(letters) :]
        for length in range(3, len(letters) + 1):
            sub = letters[-length:] + digits
            candidates.append((match.end() - len(sub), match.end(), sub, letters[-length:]))
    if not candidates:
        return None
    known = [candidate for candidate in candidates if candidate[3] in KNOWN_PREFIXES]
    pool = known if known else candidates
    pool.sort(key=lambda candidate: (candidate[1], -len(candidate[3])))
    return pool[0]


def is_footer_or_header(line: str) -> bool:
    text = line.strip()
    if not text:
        return True
    if text.startswith("Materia Cupo"):
        return True
    if text.startswith("Impresión:"):
        return True
    if re.match(r"^\d+Impresión:", text):
        return True
    if text in (
        "Sede Central", "Sede de Atenas", "Sede Guanacaste", "Sede de San Carlos",
        "Sede Pacífico", "Sede del Pacífico", "Sede Atenas", "Sede San Carlos",
    ):
        return True
    if _SEDE_LINE_RE.match(text):
        return True
    if (
        text.startswith("UTN Sede")
        or text.startswith("Centro de Formación")
        or text.startswith("Depto. Registro")
        or text.startswith("Reporte de Horarios")
        or _PERIOD_RE.search(text)
    ):
        return True
    return False


def parse_buffers(lines: list[str]) -> list[str]:
    """Join wrapped guide lines into one buffer per row (spike 15)."""
    buffers: list[str] = []
    current: str | None = None
    for raw in lines:
        if is_footer_or_header(raw):
            continue
        line = raw.rstrip()
        if re.match(r"\s*\d{1,3}\s+\d{1,3}(?=[\sA-ZÁÉÍÓÚÜÑ])", line):
            if current is not None:
                buffers.append(current)
            current = line.strip()
        elif current is None:
            if line.strip():
                buffers.append("ORPHAN:" + line.strip())
        elif current.endswith("-"):
            current += line.strip()
        elif line.strip():
            current += " " + line.strip()
    if current is not None:
        buffers.append(current)
    return buffers


def _split_professor_classroom(prefix: str) -> tuple[str, str]:
    idx: int | None = None
    for marker in _AULA_MARKERS:
        found = prefix.find(marker)
        if found != -1 and (idx is None or found < idx):
            idx = found
    if idx is not None and idx > 0:
        return prefix[:idx].strip(), prefix[idx:].strip()
    if idx == 0:
        return "", prefix.strip()
    room_match = re.search(r"([A-Z]-\d{1,3})$", prefix) or re.search(r"(\d{1,4})$", prefix)
    if room_match and len(prefix) > len(room_match.group(1)):
        return prefix[: room_match.start()].strip(), room_match.group(1).strip()
    if room_match and len(prefix) == len(room_match.group(1)):
        return "", prefix.strip()
    return prefix.strip(), ""


def parse_buffer(buffer: str, campus: str) -> dict[str, Any]:
    """Parse one glued guide buffer row into a typed row dict."""
    row: dict[str, Any] = {
        "campus": campus,
        "codigo": "",
        "materia": "",
        "grupo": "",
        "horario_raw": "",
        "tipo": "",
        "aula": "",
        "profesor": "",
        "cupo": "",
        "matriculados": "",
        "raw": buffer,
    }
    match = re.match(r"^(\d{1,3})\s+(\d{1,3})\s*(.*)$", buffer)
    if not match:
        row["parse_error"] = "no_cupo_mat"
        return row
    row["cupo"], row["matriculados"], rest = match.group(1), match.group(2), match.group(3)
    found = find_code(rest)
    if not found:
        row["parse_error"] = "no_code"
        return row
    start, end, code, _prefix = found
    row["codigo"] = code
    prefix = rest[:start].strip()
    suffix = rest[end:].strip()
    row["profesor"], row["aula"] = _split_professor_classroom(prefix)
    suffix_core = suffix
    for tipo in TIPOS:
        if suffix.endswith(tipo):
            row["tipo"] = tipo
            suffix_core = suffix[: -len(tipo)].strip()
            break
    horario_match = _HORARIO_RE.search(suffix_core)
    if horario_match:
        row["horario_raw"] = horario_match.group(1).strip()
        before = suffix_core[: horario_match.start()].strip()
    else:
        before = suffix_core.strip()
    grupo_match = re.search(r"\s(\d{1,2})$", before)
    if grupo_match:
        row["grupo"] = grupo_match.group(1)
        row["materia"] = before[: grupo_match.start()].strip()
    else:
        row["materia"] = before
    return row


def parse_schedule(raw: str) -> tuple[list[dict[str, Any]], int]:
    """Decode ``K de 18:00 a 21:59 // ...`` into meeting sessions.

    Returns ``(sessions, invalid_count)``; a session is invalid when it does
    not match the pattern or ends at or before it starts.
    """
    sessions: list[dict[str, Any]] = []
    invalid = 0
    text = (raw or "").strip()
    if not text:
        return sessions, 0
    for part in text.split(" // "):
        part = part.strip()
        if not part:
            continue
        match = _SESSION_RE.match(part)
        if not match:
            invalid += 1
            continue
        weekday = WEEKDAY_BY_CODE.get(match.group(1).strip())
        start_minutes = int(match.group(2)) * 60 + int(match.group(3))
        end_minutes = int(match.group(4)) * 60 + int(match.group(5))
        if weekday is None or end_minutes <= start_minutes:
            invalid += 1
            continue
        sessions.append(
            {
                "weekday": weekday,
                "startsAt": f"{int(match.group(2)):02d}:{match.group(3)}",
                "endsAt": f"{int(match.group(4)):02d}:{match.group(5)}",
            }
        )
    return sessions, invalid


def guia_period_from_lines(lines: list[str]) -> tuple[int, int] | None:
    """``(period, year)`` from the ``Periodo I - 2027`` header line."""
    for line in lines[:40]:
        match = _PERIOD_RE.search(line)
        if match:
            return _ROMAN_PERIODS[match.group(1)], int(match.group(2))
    return None


def campus_from_guia_lines(lines: list[str], filename: str = "") -> str | None:
    """Campus code from the guide header lines (falling back to filename)."""
    header = " ".join(line.strip() for line in lines[:10] if line.strip())
    for candidate in (header, filename):
        code = campus_code_from_name(candidate) if candidate else None
        # campus_code_from_name needs an exact variant; scan substrings.
        if code:
            return code
        upper = candidate.upper()
        checks = [
            ("CFPTE", ("CENTRO DE FORMACIÓN", "CFPTE")),
            ("SANCARLOS", ("SAN CARLOS",)),
            ("GUANACASTE", ("GUANACASTE",)),
            ("ATENAS", ("ATENAS",)),
            ("PACIFICO", ("PACÍFICO", "PACIFICO")),
            ("CENTRAL", ("CENTRAL",)),
        ]
        for campus_code, needles in checks:
            if any(needle in upper for needle in needles):
                return campus_code
    return None


def parse_guia_lines(lines: list[str]) -> dict[str, Any]:
    """Parse guide PDF text lines into campus/period/rows."""
    campus = campus_from_guia_lines(lines)
    period_info = guia_period_from_lines(lines)
    buffers = parse_buffers(lines)
    rows = [parse_buffer(buffer, campus or "") for buffer in buffers]
    return {
        "campus": campus,
        "period": period_info[0] if period_info else None,
        "year": period_info[1] if period_info else None,
        "rows": rows,
        "buffers": len(buffers),
    }


def parse_guia_pdf(path: Path, filename: str = "") -> dict[str, Any]:
    """Parse a downloaded guide PDF (campus comes from its own header)."""
    lines = pdf_lines(path)
    parsed = parse_guia_lines(lines)
    if not parsed["campus"]:
        parsed["campus"] = campus_from_guia_lines(lines, filename or path.name)
    parsed["filename"] = filename or path.name
    return parsed
