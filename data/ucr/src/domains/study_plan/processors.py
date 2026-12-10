"""Stateless study-plan PDF extraction.

Adapted from the measured spike parsers (08_parse_planes): course lines
start with a sigla at column 0 of the plain extraction, the current
ano/ciclo context lines give the level, hours are four T-P-L-TP tokens and
credits are the last token of the first line. Requisitos/correquisitos are
separated only when the layout-mode column slicing (header positions per
page) is available; otherwise both relations stay empty (reported via the
catalog coverage manifest). Image-only pages are OCRed when tesseract +
pdftoppm exist in the environment.
"""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.infra.pdf import BLANK_INK_MAX_FRACTION
from src.infra.pdf import OCR_CONFIGS
from src.infra.pdf import extract_layout_texts
from src.infra.pdf import extract_page_texts
from src.infra.pdf import is_zero_text
from src.infra.pdf import ocr_available
from src.infra.pdf import ocr_pdf_page
from src.infra.pdf import page_ink_fraction

COURSE_RE = re.compile(r"^([A-Z]{1,4}(?:-\d{3,4}|-(?:I{1,3}|II|IV|V)?|-))\s+(.+)$")
ANO_RE = re.compile(r"^(PRIMER|SEGUNDO|TERCER|CUARTO|QUINTO|SEXTO|SÉPTIMO|OCTAVO|NOVENO|DÉCIMO)\s+AÑO")
CICLO_RE = re.compile(r"^([IVX]{1,4})\s+CICLO\b")
CICLO_TOKEN_RE = re.compile(r"^([IVX]{1,4})\s+CICLO\b")
# OCR misreads the tilde in AÑO and roman numerals as digits ("1 CICLO",
# "11 CICLO"); OCR pages therefore also accept "ANO" and a numeric ciclo.
OCR_ANO_RE = re.compile(r"^(PRIMER|SEGUNDO|TERCER|CUARTO|QUINTO|SEXTO|SEPTIMO|OCTAVO|NOVENO|DECIMO)\s+ANO\b")
OCR_CICLO_DIGIT_RE = re.compile(r"^(\d{1,2})\s+CICLO\b")
HORAS_RE = re.compile(r"(?<![\dA-Z-])(\d{1,2}|-)\s+(\d{1,2}|-)\s+(\d{1,2}|-)\s+(\d{1,2}|-)(?![\d])")
CREDIT_END_RE = re.compile(r"(\d{1,2}(?:/\s*\d{1,2})?[a-z]?/?)\s*$")
CREDIT_INT_RE = re.compile(r"\d{1,2}")
RELATION_CODE_RE = re.compile(
    r"\b[A-Z]{1,4}-?\d{3,4}\b|\b(?:EG|SR|EF|RP)-(?:I{1,3}|II)\b"
)

STRUCTURAL_STARTS = (
    "SUBTOTAL", "SUB TOTAL", "TOTAL", "Según", "Segun", "ESTRUCTURA", "MALLA",
    "NIVEL", "SIGLA", "NOMBRE", "HORAS", "CRÉDITOS", "CREDITOS", "REQUISITOS",
    "CORREQUISITOS", "T P L", "Conforme", "Actualizado", "Planes Actuales",
    "BLOQUE", "OPTATIVOS LICENCIATURA", "En: Estructuras", "Informa",
    "ÉNFASIS", "ENFASIS",
)

_ROMAN_VALUES = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}


def normalize_course_code(raw: Any) -> str:
    """Canonical course code: uppercase, dashes/spaces removed.

    CEA plan PDFs write ``MA-1101`` while GGH guides write ``MA1101`` (and
    ``F 2002``); removing separators makes both sides collide correctly.
    Purely numeric codes are rejected by the catalog builder, not here.
    """
    return re.sub(r"[^A-Z0-9]", "", str(raw or "").upper())


def _is_structural(stripped: str) -> bool:
    if not stripped:
        return True
    if stripped.isdigit():
        return True
    if ANO_RE.match(stripped) or CICLO_RE.match(stripped):
        return True
    if any(stripped.startswith(prefix) for prefix in STRUCTURAL_STARTS):
        return True
    return stripped in ("T", "P", "L", "TP", "T P", "P L", "---")


def _credits_int(raw: str | None) -> int | None:
    if not raw:
        return None
    match = CREDIT_INT_RE.search(raw)
    return int(match.group(0)) if match else None


def _horas_sum(tokens: list[str] | None) -> int | None:
    if not tokens:
        return None
    total = 0
    for token in tokens:
        if token.isdigit():
            total += int(token)
    return total


def parse_plan_plain_pages(
    page_texts: list[str],
    guarded_pages: set[int] | None = None,
    ocr_pages: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Parse course rows from plain-extracted page texts (spike 08 logic).

    ``guarded_pages`` (1-based) require the column-0 start guard; OCR pages
    should be excluded from it and listed in ``ocr_pages`` so their
    ano/ciclo context lines accept the usual OCR misreads. Returns course
    dicts with raw parse fields.
    """
    if guarded_pages is None:
        guarded_pages = set(range(1, len(page_texts) + 1))
    ocr_pages = ocr_pages or set()
    courses: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    ano: str | None = None
    ciclo: str | None = None
    ciclo_number: int | None = None

    def _level() -> tuple[int, str]:
        if ciclo_number:
            label = f"{ano} {ciclo}".strip() if ano else (ciclo or "")
            return ciclo_number, label
        return 0, (ano or "SIN CICLO")

    for page_number, text in enumerate(page_texts, 1):
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            col0 = raw_line[:1].isalpha()
            is_ocr_page = page_number in ocr_pages
            ano_match = ANO_RE.match(line) or (
                OCR_ANO_RE.match(line) if is_ocr_page else None
            )
            if ano_match:
                ano = line
                current = None
                continue
            ciclo_match = CICLO_RE.match(line)
            if ciclo_match and len(line) < 40:
                ciclo = line
                token_match = CICLO_TOKEN_RE.match(line)
                ciclo_number = (
                    _ROMAN_VALUES.get(token_match.group(1), 0) if token_match else 0
                ) or None
                current = None
                continue
            if is_ocr_page and len(line) < 40:
                digit_match = OCR_CICLO_DIGIT_RE.match(line)
                if digit_match and 1 <= int(digit_match.group(1)) <= 10:
                    ciclo = line
                    ciclo_number = int(digit_match.group(1))
                    current = None
                    continue
            course_match = COURSE_RE.match(line)
            guarded = page_number in guarded_pages
            if (
                course_match
                and (col0 or not guarded)
                and not line.startswith(("SIGLA", "NIVEL"))
                and not re.match(r"^(o|y)\s", course_match.group(2))
                and re.match(r"^[A-ZÁÉÍÓÚÑ]", course_match.group(2))
            ):
                level_number, level_label = _level()
                current = {
                    "sigla": course_match.group(1),
                    "code": normalize_course_code(course_match.group(1)),
                    "rest_first_line": course_match.group(2).strip(),
                    "ano": ano,
                    "ciclo": ciclo,
                    "level_number": level_number,
                    "level_label": level_label,
                    "page": page_number,
                    "continuation_lines": [],
                    "raw_first_line": line,
                }
                courses.append(current)
                continue
            if current is not None and not _is_structural(line):
                current["continuation_lines"].append(line)
            elif _is_structural(line) and line.startswith(("SUBTOTAL", "SUB TOTAL", "TOTAL")):
                current = None

    for course in courses:
        first = course["rest_first_line"]
        horas_match = HORAS_RE.search(first)
        if horas_match:
            course["horas_tokens"] = [horas_match.group(i) for i in range(1, 5)]
        else:
            course["horas_tokens"] = None
        course["weekly_hours"] = _horas_sum(course["horas_tokens"])
        credit_match = CREDIT_END_RE.search(first)
        credits_raw = credit_match.group(1) if credit_match else None
        if not credits_raw:
            for continuation in course["continuation_lines"]:
                wrapped = re.search(r"---\s*(\d{1,2}(?:/\s*\d{1,2})?)\s*$", continuation)
                if wrapped:
                    credits_raw = wrapped.group(1)
                    break
        course["credits_raw"] = credits_raw
        course["credits"] = _credits_int(credits_raw)
        if horas_match:
            course["name"] = first[: horas_match.start()].strip()
        elif credit_match:
            course["name"] = first[: credit_match.start()].strip()
        else:
            course["name"] = first.strip()
    return courses


def parse_plan_layout_slices(layout_texts: list[str]) -> list[dict[str, Any]]:
    """Column-sliced req/corr/credit per course using layout extraction."""
    out: list[dict[str, Any]] = []
    for page_number, layout_text in enumerate(layout_texts, 1):
        lines = layout_text.splitlines()
        cols: tuple[int, int, int] | None = None
        for line in lines:
            if "REQUISITOS" in line and "CORREQUISITOS" in line and (
                "CRÉDITOS" in line or "CREDITOS" in line
            ):
                req_at = line.index("REQUISITOS")
                corr_at = line.index("CORREQUISITOS")
                cred_at = line.index("CRÉDITOS") if "CRÉDITOS" in line else line.index("CREDITOS")
                cols = (req_at, corr_at, cred_at)
                break
        if not cols:
            continue
        req_at, corr_at, cred_at = cols
        current: dict[str, Any] | None = None
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            course_match = COURSE_RE.match(stripped)
            if course_match and not stripped.startswith("SIGLA"):
                current = {
                    "sigla": course_match.group(1),
                    "page": page_number,
                    "req_slice": line[req_at:corr_at].strip() if len(line) > req_at else "",
                    "corr_slice": line[corr_at:cred_at].strip() if len(line) > corr_at else "",
                    "cred_slice": line[cred_at:].strip() if len(line) > cred_at else "",
                }
                out.append(current)
                continue
            if (
                current is not None
                and not _is_structural(stripped)
                and not ANO_RE.match(stripped)
                and not CICLO_RE.match(stripped)
            ):
                req_slice = line[req_at:corr_at].strip() if len(line) > req_at else ""
                corr_slice = line[corr_at:cred_at].strip() if len(line) > corr_at else ""
                cred_slice = line[cred_at:].strip() if len(line) > cred_at else ""
                if req_slice:
                    current["req_slice"] = f"{current['req_slice']} {req_slice}".strip()
                if corr_slice:
                    current["corr_slice"] = f"{current['corr_slice']} {corr_slice}".strip()
                if cred_slice and not current["cred_slice"]:
                    current["cred_slice"] = cred_slice
    return out


def extract_relation_codes(text: str | None) -> list[str]:
    """Course codes mentioned in a requisitos/correquisitos slice."""
    if not text:
        return []
    codes: list[str] = []
    for match in RELATION_CODE_RE.findall(text):
        code = normalize_course_code(match)
        if code and not code.isdigit() and code not in codes:
            codes.append(code)
    return codes


@dataclass
class PlanParseResult:
    courses: list[dict[str, Any]] = field(default_factory=list)
    pages: int = 0
    zero_text_pages: int = 0
    ocr_pages: list[int] = field(default_factory=list)
    ocr_available: bool = False
    unresolved_zero_pages: list[int] = field(default_factory=list)
    # Zero-text pages proven blank (white or table-rule remnants only) by
    # the rendered-ink check. They never block completeness when the
    # document shows its closing TOTAL, but a truncated PDF whose missing
    # pages are blank (e.g. CEA 420201-2 pp. 6-10) stays incomplete so the
    # caller can fall back to an alternative source.
    blank_pages: list[int] = field(default_factory=list)
    pages_with_text: int = 0
    has_closing_total: bool = False

    @property
    def has_text(self) -> bool:
        """True when at least one page has text after any OCR recovery."""
        return self.pages_with_text > 0

    @property
    def complete(self) -> bool:
        """True when the draw is fully readable.

        Blank pages are tolerated only when the document closes with a
        TOTAL line; otherwise blank trailing pages may mean a truncated
        source and the draw stays incomplete.
        """
        if self.pages <= 0 or self.unresolved_zero_pages:
            return False
        if self.blank_pages and not self.has_closing_total:
            return False
        return True


CLOSING_TOTAL_RE = re.compile(r"^TOTAL\b", re.M)
SUBTOTAL_LINE_RE = re.compile(r"^SUBTOTAL\b", re.M)


def _attach_layout(courses: list[dict[str, Any]], path: Path) -> None:
    layout_texts = extract_layout_texts(path)
    layout_slices = parse_plan_layout_slices(layout_texts)
    queues: dict[str, deque[dict[str, Any]]] = {}
    for entry in layout_slices:
        queues.setdefault(entry["sigla"], deque()).append(entry)
    for course in courses:
        queue = queues.get(course["sigla"])
        layout = queue.popleft() if queue else None
        course["layout_req"] = layout["req_slice"] if layout else None
        course["layout_corr"] = layout["corr_slice"] if layout else None
        course["layout_cred"] = layout["cred_slice"] if layout else None
        if course["credits"] is None and layout:
            course["credits"] = _credits_int(layout["cred_slice"]) or _credits_int(
                layout["cred_slice"].split()[-1] if layout["cred_slice"].split() else None
            )


def process_plan_pdf(path: Path, *, use_ocr: bool = True) -> PlanParseResult:
    """Parse one plan PDF (plain + layout, OCR ladder for image pages).

    Zero-text pages are OCRed with the measured config ladder
    (``OCR_CONFIGS``); a page whose OCR text yields no courses at all is
    retried with the next config (e.g. CEA 120307: psm 3 returns garbage
    sideways text, psm 6 at 300 dpi recovers the table). Pages still empty
    after the ladder are ink-checked: blank/template-remnant pages are
    recorded in ``blank_pages`` instead of blocking the draw (see
    ``PlanParseResult.complete``).
    """
    page_texts = extract_page_texts(path)
    result = PlanParseResult(pages=len(page_texts), ocr_available=ocr_available())
    zero_pages = [idx + 1 for idx, text in enumerate(page_texts) if is_zero_text(text)]
    result.zero_text_pages = len(zero_pages)
    result.unresolved_zero_pages = list(zero_pages)
    result.pages_with_text = len(page_texts) - len(zero_pages)

    guarded_pages = set(range(1, len(page_texts) + 1))
    config_index: dict[int, int] = {}

    def _ocr_at(page_number: int, index: int) -> str:
        dpi, psm = OCR_CONFIGS[index]
        return ocr_pdf_page(path, page_number, dpi=dpi, psm=psm) or ""

    if zero_pages and use_ocr and result.ocr_available:
        for page_number in zero_pages:
            for index in range(len(OCR_CONFIGS)):
                ocr_text = _ocr_at(page_number, index)
                if ocr_text and not is_zero_text(ocr_text):
                    page_texts[page_number - 1] = ocr_text
                    config_index[page_number] = index
                    if page_number not in result.ocr_pages:
                        result.ocr_pages.append(page_number)
                    guarded_pages.discard(page_number)
                    if page_number in result.unresolved_zero_pages:
                        result.unresolved_zero_pages.remove(page_number)
                    break

    def _parse() -> list[dict[str, Any]]:
        return parse_plan_plain_pages(
            page_texts,
            guarded_pages=guarded_pages,
            ocr_pages=set(result.ocr_pages),
        )

    courses = _parse()

    # Parse-aware retry: OCR text that parses to zero courses may be a bad
    # config's garbage (wrong orientation/blocking), and OCR that collapses
    # every course into one level while the document shows several
    # SUBTOTAL blocks has probably mangled the ciclo context lines.
    # Advance each OCR page one ladder step and re-parse (keeping the best
    # result by distinct levels, then course count).
    def _score(parsed: list[dict[str, Any]]) -> tuple[int, int]:
        return (len({course["level_number"] for course in parsed}), len(parsed))

    def _needs_retry(parsed: list[dict[str, Any]]) -> bool:
        if not parsed:
            return True
        if len({course["level_number"] for course in parsed}) > 1:
            return False
        return len(SUBTOTAL_LINE_RE.findall("\n".join(page_texts))) >= 2

    if use_ocr and result.ocr_available and _needs_retry(courses):
        best_courses = courses
        best_texts = list(page_texts)
        best_config = dict(config_index)
        for _round in range(len(OCR_CONFIGS) - 1):
            advanced = False
            for page_number in list(result.ocr_pages):
                index = config_index.get(page_number, 0)
                if index + 1 >= len(OCR_CONFIGS):
                    continue
                ocr_text = _ocr_at(page_number, index + 1)
                if ocr_text and not is_zero_text(ocr_text):
                    page_texts[page_number - 1] = ocr_text
                    config_index[page_number] = index + 1
                    advanced = True
            if not advanced:
                break
            retried = _parse()
            if _score(retried) > _score(best_courses):
                best_courses = retried
                best_texts = list(page_texts)
                best_config = dict(config_index)
            if retried and not _needs_retry(retried):
                best_courses = retried
                best_texts = list(page_texts)
                best_config = dict(config_index)
                break
        page_texts = best_texts
        config_index = best_config
        courses = best_courses

    result.pages_with_text = sum(1 for text in page_texts if not is_zero_text(text))
    result.has_closing_total = bool(
        CLOSING_TOTAL_RE.search("\n".join(page_texts))
    )

    # Blank-page check for pages OCR could not read at all.
    if result.unresolved_zero_pages:
        still_unresolved: list[int] = []
        for page_number in result.unresolved_zero_pages:
            ink = page_ink_fraction(path, page_number)
            if ink is not None and ink < BLANK_INK_MAX_FRACTION:
                result.blank_pages.append(page_number)
            else:
                still_unresolved.append(page_number)
        result.unresolved_zero_pages = still_unresolved

    _attach_layout(courses, path)
    result.courses = courses
    return result
