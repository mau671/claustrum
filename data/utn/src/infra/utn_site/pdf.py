"""PDF text and link extraction helpers (pypdf)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

# Header variants seen in the wild: "Ref.: P_ISW B06-2025", "Réf. : P_COEX
# B08-2024" and bare "P_GEC B04-2021" / "P_ISOA L04B-2021Bach" first lines.
_REF_RE = re.compile(r"P_([A-Z]+)\s+(\S+)")
_GLUED_DEGREE_RE = re.compile(
    r"^([A-Z0-9]+-\d{4})(?:Bach|Diplomado|Licenciatura).*$"
)


def clean_plan_code(token: str) -> str:
    """Strip glued degree words (``L04B-2021Bach`` -> ``L04B-2021``)."""
    text = token.strip().strip(",;")
    match = _GLUED_DEGREE_RE.match(text)
    return match.group(1) if match else text
_PLAN_LINE_RE = re.compile(r"^Plan:\s*(.+)$")
_GRADO_RE = re.compile(r"^Grado Acad[eé]mico:\s*(.+)$")
_CARRERA_RE = re.compile(r"^Carrera:\s*(.+)$")
_ENFASIS_RE = re.compile(r"^Énfasis:\s*(.+)$|^Enfasis:\s*(.+)$")


def pdf_lines(path: Path, max_pages: int | None = None) -> list[str]:
    """Return all text lines of a PDF (page order, blank pages skipped)."""
    reader = PdfReader(str(path))
    lines: list[str] = []
    pages = reader.pages if max_pages is None else reader.pages[:max_pages]
    for page in pages:
        text = page.extract_text() or ""
        lines.extend(text.splitlines())
    return lines


def pdf_page_count(path: Path) -> int:
    return len(PdfReader(str(path)).pages)


def annot_uris(path: Path) -> list[str]:
    """Return link URIs from the ``/Annots`` of every page, in order."""
    reader = PdfReader(str(path))
    uris: list[str] = []
    for page in reader.pages:
        annots = page.get("/Annots")
        if not annots:
            continue
        for annot in annots:
            obj = annot.get_object()
            action = obj.get("/A")
            uri = action.get("/URI") if action else None
            if uri:
                uris.append(str(uri))
    return uris


def parse_plan_header(lines: list[str]) -> dict[str, str]:
    """Parse the header block of a study-plan PDF (Ref/Carrera/Plan/Grado)."""
    header: dict[str, str] = {
        "ref_sigla": "",
        "plan_code": "",
        "carrera_line": "",
        "plan_line": "",
        "grado_raw": "",
        "enfasis": "",
    }
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        ref = _REF_RE.search(line)
        if ref and not header["plan_code"]:
            header["ref_sigla"] = ref.group(1)
            header["plan_code"] = clean_plan_code(ref.group(2))
        match = _CARRERA_RE.match(line)
        if match and not header["carrera_line"]:
            header["carrera_line"] = match.group(1).strip()
        match = _PLAN_LINE_RE.match(line)
        if match and not header["plan_line"]:
            header["plan_line"] = match.group(1).strip()
        match = _GRADO_RE.match(line)
        if match and not header["grado_raw"]:
            header["grado_raw"] = match.group(1).strip()
        match = _ENFASIS_RE.match(line)
        if match and not header["enfasis"]:
            header["enfasis"] = (match.group(1) or match.group(2) or "").strip()
        if header["plan_code"] and header["carrera_line"] and header["grado_raw"]:
            break
    if not header["plan_code"] and header["plan_line"]:
        # Fallback: "Plan: B06 Ingeniería del Software 2025" -> "B06-2025".
        tokens = header["plan_line"].split()
        year_match = re.search(r"(\d{4})", header["plan_line"])
        if tokens and re.fullmatch(r"[A-Z0-9]+", tokens[0]):
            header["plan_code"] = (
                f"{tokens[0]}-{year_match.group(1)}" if year_match else tokens[0]
            )
    return header


def plan_header_for_pdf(path: Path) -> dict[str, Any]:
    """Header dict plus the source path, reading only the first pages."""
    header = parse_plan_header(pdf_lines(path, max_pages=2))
    header["path"] = str(path)
    return header
