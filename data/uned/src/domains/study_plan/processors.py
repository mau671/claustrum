"""UNED study-plan extraction from school HTML pages and ficha PDFs.

Two measured source formats are supported:

- HTML (ECEN tabs; ECE «Bloque X» pages): plan tabs (``Licenciatura
  2016-2026`` / ``Licenciatura IIC 2026``) or «Nivel de …» sections, each
  with «Bloque …» headings and items like
  ``Ingeniería de Software Experimental (Semestral) Código: 03399
  (4 créditos) Requisitos: 03085/03086/03087/03303`` (also
  ``Código: 02047. Créditos: 4``). Items may be ``<li>`` or ``<p>`` — the
  ECEN plan viejo puts ``03109`` in a ``<p>``, so both are read.
- Ficha profesiográfica PDF (direct ``requests``, pypdf-clean): table lines
  ``03303 Ingeniería de requerimientos avanzada 4`` under bloque markers.

Semantics (publisher contract): bloques become sequential levels (1..N per
plan); 5-digit codes become courses; requirement codes become
``PREREQUISITE`` relations (4-digit requirement tokens are zero-padded,
e.g. ECE «Requisito: Asignatura 2223» -> ``02223``); requirement text
without a code («Aprobar Solicitud de Tema TFG») and wildcard rows
(``**Asignatura de otra especialidad. Código: *``) produce diagnostics
only — the publisher has no free-text requirement field and a wildcard
has no code to create a course from.

Both plan versions of a career are published as separate plans
(``externalPlanId`` from the tab label: ``2016-2026``, ``IIC-2026``).
Modality is filled later by the catalog processor (SIGOA-majority rule);
HTML is primary and a ficha PDF is used only when the page yields no HTML
plan (measured agreement on ECEN Ing. Informática Licenciatura).
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from claustrum_publisher.text import normalize_academic_degree, normalize_text

from src.domains.registry import Registry
from src.domains.study_plan.flexible_sources import build_flexible_plan_00008

_CODE_RE = re.compile(r"C[oó]digo:\s*(\d{5}|\*)")
_CREDITS_RES = (
    re.compile(r"\(\s*(\d+)\s*cr[eé]ditos?\s*\)"),
    re.compile(r"[Cc]r[eé]ditos?:\s*(\d+)"),
    re.compile(r"[Cc]r[eé]ditos?\s+(\d+)"),
)
_REQ_RE = re.compile(r"[Rr]equisitos?:\s*(.+)$")
_BLOQUE_RE = re.compile(r"^Bloque\b", re.IGNORECASE)
_NIVEL_RE = re.compile(
    r"^Nivel de (Diplomado|Bachillerato|Licenciatura|Profesorado)\b", re.IGNORECASE
)
_DEGREE_WORDS = {
    "LICENCIATURA",
    "BACHILLERATO",
    "DIPLOMADO",
    "PROFESORADO",
    "MAESTRÍA",
    "MAESTRIA",
    "DOCTORADO",
    "TÉCNICO",
    "TECNICO",
}
_REQ_CODE5_RE = re.compile(r"\b\d{5}\b")
_REQ_CODE4_RE = re.compile(r"(?<!\d)\d{4}(?!\d)")


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def _clean_name(name: str) -> str:
    name = name.strip().lstrip("*•-").strip()
    name = re.sub(r"^\d{1,3}[.)]\s*", "", name)
    name = re.sub(r"\s*\(semestral\)\.?$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"[\s.\-:]+$", "", name)
    return _clean(name)


def requirement_codes(raw: str) -> tuple[list[str], str]:
    """Split a requirement string into ``(course codes, remainder text)``."""
    codes = _REQ_CODE5_RE.findall(raw)
    rest = _REQ_CODE5_RE.sub(" ", raw)
    padded = ["0" + token for token in _REQ_CODE4_RE.findall(rest)]
    for token in _REQ_CODE4_RE.findall(rest):
        rest = rest.replace(token, " ", 1)
    remainder = _clean(re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+", " ", rest))
    return codes + padded, remainder


def _parse_item_text(text: str) -> dict[str, Any]:
    """Parse one list/paragraph item into course/wildcard/non-course."""
    match = _CODE_RE.search(text)
    if not match:
        return {"kind": "non_course", "text": text}
    code = match.group(1)
    name = _clean_name(text[: match.start()])
    if code == "*" or not name:
        return {"kind": "wildcard", "text": text}
    tail = text[match.end() :]
    credits: int | None = None
    for pattern in _CREDITS_RES:
        credit_match = pattern.search(tail)
        if credit_match:
            credits = int(credit_match.group(1))
            break
    requirements_raw = ""
    req_match = _REQ_RE.search(text)
    if req_match:
        requirements_raw = _clean(req_match.group(1)).rstrip(".")
    return {
        "kind": "course",
        "code": code,
        "name": name,
        "credits": credits,
        "requirements_raw": requirements_raw,
    }


def _degree_word(label: str) -> str:
    upper = normalize_text(label)
    for word in upper.replace(":", " ").split():
        if word in _DEGREE_WORDS:
            return word
    return ""


def external_plan_id(label: str, source_url: str) -> str:
    """Derive the plan string id from its tab/section label.

    ``Licenciatura 2016-2026`` -> ``2016-2026``; ``Licenciatura IIC 2026``
    -> ``IIC-2026``. Labels that are only a degree («Nivel de Diplomado»)
    fall back to ``<career-slug>-<grado>`` from the source URL.
    """
    tokens = [
        token
        for token in normalize_text(label).replace(":", " ").split()
        if token not in _DEGREE_WORDS
        and token not in ("NIVEL", "DE")
        and any(ch.isalnum() for ch in token)
    ]
    if tokens:
        return "-".join(tokens)
    degree = _degree_word(label).lower()
    slug = (urlparse(source_url).path.rstrip("/").split("/")[-1] or "plan").removesuffix(
        ".pdf"
    )
    return f"{slug}-{degree}" if degree else slug


def _segment_items(scope: Any, diagnostics: dict[str, Any]) -> list[dict[str, Any]]:
    """Walk one plan segment in document order, grouping items by bloque."""
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    seen: set[tuple[str, str, str]] = set()

    def ensure_block(label: str) -> dict[str, Any]:
        nonlocal current
        if current is None:
            current = {"label": label, "items": []}
            blocks.append(current)
        return current

    for element in scope.find_all(["h3", "h4", "li", "p"]):
        text = _clean(element.get_text(" ", strip=True))
        if not text:
            continue
        if element.name in ("h3", "h4") and _BLOQUE_RE.match(text):
            current = {"label": text, "items": []}
            blocks.append(current)
            continue
        if element.name == "p" and element.find("li"):
            continue
        if element.name not in ("li", "p"):
            continue
        has_code = bool(_CODE_RE.search(text))
        has_credits = bool(
            re.search(r"(cr[eé]ditos?:?\s*\d+|\d+\s*cr[eé]ditos?)", text, re.IGNORECASE)
        )
        if not has_code and not has_credits:
            continue
        block = ensure_block("(sin bloque)")
        parsed = _parse_item_text(text)
        if parsed["kind"] == "wildcard":
            diagnostics["wildcard_rows"] += 1
            continue
        if parsed["kind"] == "non_course":
            diagnostics["non_course_items"] += 1
            if parsed["text"] not in diagnostics["non_course_texts"]:
                diagnostics["non_course_texts"].append(parsed["text"][:200])
            continue
        key = (block["label"], parsed["code"], parsed["name"])
        if key in seen:
            continue
        seen.add(key)
        block["items"].append(parsed)
        diagnostics["items_total"] += 1
        if parsed.get("credits") is None:
            diagnostics["items_without_credits"] += 1
        if parsed.get("requirements_raw"):
            diagnostics["items_with_requirements"] += 1
    return [block for block in blocks if block["items"]]


def parse_plan_html(
    html: str, *, school: str, source_url: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse plan segments (label + bloques) from one career page."""
    diagnostics: dict[str, Any] = {
        "items_total": 0,
        "items_without_credits": 0,
        "items_with_requirements": 0,
        "wildcard_rows": 0,
        "non_course_items": 0,
        "non_course_texts": [],
    }
    soup = BeautifulSoup(html, "lxml")
    segments: list[tuple[str, Any]] = []

    tab_buttons = [
        button
        for button in soup.select('[data-bs-toggle="tab"]')
        if (button.get("data-bs-target") or "").startswith("#")
    ]
    for button in tab_buttons:
        pane_id = (button.get("data-bs-target") or "")[1:]
        pane = soup.find(id=pane_id)
        if pane is not None:
            segments.append((_clean(button.get_text(" ", strip=True)), pane))

    if not segments:
        # Nivel split in document order over the whole page.
        current_label: str | None = None
        current_scope: Any = soup
        collected: list[tuple[str, Any]] = []
        for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
            text = _clean(heading.get_text(" ", strip=True))
            nivel = _NIVEL_RE.match(text)
            if nivel:
                if current_label is not None:
                    collected.append((current_label, current_scope))
                current_label = f"Nivel de {nivel.group(1).capitalize()}"
                current_scope = heading.parent or soup
        if current_label is not None:
            collected.append((current_label, current_scope))
        if collected:
            segments = collected
        else:
            h1 = soup.find("h1")
            label = _clean(h1.get_text(" ", strip=True)) if h1 else "Plan de estudios"
            segments = [(label, soup)]

    plans: list[dict[str, Any]] = []
    for label, scope in segments:
        blocks = _segment_items(scope, diagnostics)
        if not blocks:
            continue
        plans.append(
            {
                "label": label,
                "externalPlanId": external_plan_id(label, source_url),
                "degree_word": _degree_word(label),
                "school": school,
                "source_url": source_url,
                "blocks": blocks,
            }
        )
    return plans, diagnostics


_FICHA_COURSE_RE = re.compile(
    r"^(?:Módulo\s+(?P<mod>\S+)\s+)?(?P<code>\d{5})\s+(?P<rest>.+)$"
)
# BIT estructura curricular format: "<créditos> <nombre> (<código>) <req…>".
_FICHA_CREDITS_FIRST_RE = re.compile(r"^(\d{1,2})\s+(.+?)\s*\((\d{5})\)\s*(.*)$")
_FICHA_CREDIT_PAREN_RE = re.compile(r"\(\s*(\d+)\s*cr[eé]ditos?\s*\)")
_FICHA_CREDIT_TOKEN_RE = re.compile(r"(?<!\d)(\d{1,2})(?!\d)")


def _parse_ficha_rest(rest: str) -> tuple[str, int | None, str]:
    """Split ``<nombre> [<créditos>] [<requisitos>]`` from a ficha row tail.

    Credits are a standalone 1-2 digit token (``… avanzada 4``,
    ``… (semestral) 4 03085/…``); a trailing 5-digit code is a requirement,
    never credits (``… (Semestral) 03109`` has no credits).
    """
    paren = _FICHA_CREDIT_PAREN_RE.search(rest)
    if paren:
        tail = rest[paren.end() :].strip()
        return _clean_name(rest[: paren.start()]), int(paren.group(1)), _clean(tail)
    for token in _FICHA_CREDIT_TOKEN_RE.finditer(rest):
        after = rest[token.end() :].strip()
        if not after or _REQ_CODE5_RE.match(after) or after[:1].isalpha():
            return _clean_name(rest[: token.start()]), int(token.group(1)), _clean(after)
    code_match = _REQ_CODE5_RE.search(rest)
    if code_match:
        return (
            _clean_name(rest[: code_match.start()]),
            None,
            _clean(rest[code_match.start() :]),
        )
    return _clean_name(rest), None, ""


def _ficha_block_label(line: str) -> str | None:
    text = line.strip()
    folded = _fold(text)
    if "codigo" in folded and "asignatura" in folded:
        return None  # table header row, not a bloque heading
    if re.match(r"^Bloque\s+\S+", text, re.IGNORECASE):
        return text
    if (
        re.match(r"^[IVX]{1,4}$", text)
        or re.match(r"^[A-Z]$", text)
        or re.match(r"^[A-Z]\d$", text)
    ):
        return f"Bloque {text}"
    if text.lower().startswith("modalidad de trabajo final"):
        return text
    return None


def parse_ficha_lines(
    lines: list[str], *, school: str, source_url: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse ficha profesiográfica table lines (pypdf text layout)."""
    diagnostics: dict[str, Any] = {
        "items_total": 0,
        "items_without_credits": 0,
        "items_with_requirements": 0,
        "wildcard_rows": 0,
        "non_course_items": 0,
        "non_course_texts": [],
    }
    # Pre-join wrapped «Módulo X <código>» rows whose name/credits spill
    # onto following lines (Licenciatura en Docencia ficha layout).
    joined_lines: list[str] = []
    idx = 0
    while idx < len(lines):
        current = lines[idx].strip()
        if re.match(r"^Módulo\s+\S+\s+\d{5}\s*$", current):
            parts = [current]
            idx += 1
            steps = 0
            while idx < len(lines) and steps < 6:
                nxt = lines[idx].strip()
                steps += 1
                if not nxt:
                    idx += 1
                    continue
                if (
                    _NIVEL_RE.match(nxt)
                    or _ficha_block_label(nxt)
                    or _FICHA_COURSE_RE.match(nxt)
                    or _FICHA_CREDITS_FIRST_RE.match(nxt)
                    or nxt.startswith(("Total", "("))
                ):
                    break
                parts.append(nxt)
                idx += 1
                if re.fullmatch(r"\d{1,2}", nxt):
                    break
            joined_lines.append(" ".join(parts))
            continue
        joined_lines.append(lines[idx])
        idx += 1
    lines = joined_lines

    # nivel -> blocks
    segments: dict[str, dict[str, Any]] = {}

    def ensure_segment(nivel_label: str) -> dict[str, Any]:
        segment = segments.get(nivel_label)
        if segment is None:
            segment = {
                "label": nivel_label,
                "blocks": [],
                "_current": None,
            }
            segments[nivel_label] = segment
        return segment

    current_nivel = ""
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        nivel_match = _NIVEL_RE.match(line)
        if nivel_match:
            current_nivel = f"Nivel de {nivel_match.group(1).capitalize()}"
            ensure_segment(current_nivel)
            continue
        block_label = _ficha_block_label(line)
        if block_label:
            segment = ensure_segment(current_nivel)
            block: dict[str, Any] = {"label": block_label, "items": []}
            segment["blocks"].append(block)
            segment["_current"] = block
            continue
        if line.startswith("**"):
            diagnostics["wildcard_rows"] += 1
            continue
        course_match = _FICHA_COURSE_RE.match(line)
        credits_first = None
        if not course_match:
            credits_first = _FICHA_CREDITS_FIRST_RE.match(line)
            if not credits_first:
                continue
        if credits_first is not None:
            code = credits_first.group(3)
            name = _clean_name(credits_first.group(2))
            credits_value = int(credits_first.group(1))
            requirements_raw = _clean(credits_first.group(4) or "").rstrip(".")
            module_tag = None
        else:
            assert course_match is not None
            code = course_match.group("code")
            module_tag = course_match.group("mod")
            rest = course_match.group("rest").strip()
            name, credits_value, requirements_raw = _parse_ficha_rest(rest)
            requirements_raw = requirements_raw.rstrip(".")
        credits_text = str(credits_value) if credits_value is not None else ""
        if not name:
            diagnostics["non_course_items"] += 1
            continue
        segment = ensure_segment(current_nivel)
        block = segment["_current"]
        if module_tag:
            module_label = f"Módulo {module_tag}"
            if block is None or block["label"] != module_label:
                block = {"label": module_label, "items": []}
                segment["blocks"].append(block)
                segment["_current"] = block
        if block is None:
            block = {"label": "(sin bloque)", "items": []}
            segment["blocks"].append(block)
            segment["_current"] = block
        block["items"].append(
            {
                "kind": "course",
                "code": code,
                "name": name,
                "credits": int(credits_text) if credits_text else None,
                "requirements_raw": requirements_raw,
            }
        )
        diagnostics["items_total"] += 1
        if not credits_text:
            diagnostics["items_without_credits"] += 1
        if requirements_raw:
            diagnostics["items_with_requirements"] += 1

    # Rows extracted before the first «Nivel de …» heading belong to the
    # first nivel segment (pypdf page order); merge them in instead of
    # emitting a duplicate unlabeled plan. Duplicates by (bloque, código)
    # are dropped.
    if "" in segments and len(segments) > 1:
        empty_segment = segments.pop("")
        target_label = next(iter(segments))
        target = segments[target_label]
        existing = {
            item["code"] for block in target["blocks"] for item in block["items"]
        }
        merged_blocks: list[dict[str, Any]] = []
        for block in empty_segment["blocks"]:
            kept = [
                item for item in block["items"] if item["code"] not in existing
            ]
            if kept:
                merged_blocks.append({"label": block["label"], "items": kept})
        target["blocks"] = merged_blocks + target["blocks"]

    plans: list[dict[str, Any]] = []
    for segment in segments.values():
        blocks = [b for b in segment["blocks"] if b["items"]]
        if not blocks:
            continue
        label = (
            segment["label"]
            or urlparse(source_url).path.rstrip("/").split("/")[-1].removesuffix(".pdf")
        )
        plans.append(
            {
                "label": label,
                "externalPlanId": external_plan_id(label, source_url),
                "degree_word": _degree_word(label),
                "school": school,
                "source_url": source_url,
                "blocks": blocks,
            }
        )
    return plans, diagnostics


def parse_ficha_pdf(
    pdf_path: Path, *, school: str, source_url: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    lines: list[str] = []
    for page in reader.pages:
        lines.extend((page.extract_text() or "").splitlines())
    return parse_ficha_lines(lines, school=school, source_url=source_url)


def _merge_diagnostics(target: dict[str, Any], source: dict[str, Any]) -> None:
    for key in (
        "items_total",
        "items_without_credits",
        "items_with_requirements",
        "wildcard_rows",
        "non_course_items",
    ):
        target[key] = target.get(key, 0) + int(source.get(key, 0) or 0)
    for text in source.get("non_course_texts", []):
        if text not in target["non_course_texts"] and len(target["non_course_texts"]) < 50:
            target["non_course_texts"].append(text)


def _canonical_plan(
    raw_plan: dict[str, Any],
    registry: Registry,
    courses: dict[str, dict[str, Any]],
    diagnostics: dict[str, Any],
) -> dict[str, Any]:
    levels: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    seen_relations: set[tuple[str, str, str]] = set()
    for index, block in enumerate(raw_plan["blocks"], start=1):
        level_courses: list[dict[str, Any]] = []
        for sort_order, item in enumerate(block["items"], start=0):
            credits = int(item.get("credits") or 0)
            code = item["code"]
            existing = courses.get(code)
            if existing is None:
                courses[code] = {
                    "code": code,
                    "name": normalize_text(item.get("name")) or code,
                    "defaultCredits": credits,
                    "defaultWeeklyHours": 0,
                }
            else:
                name = normalize_text(item.get("name"))
                if name and name != code:
                    existing["name"] = name
                if credits and not existing["defaultCredits"]:
                    existing["defaultCredits"] = credits
            level_courses.append(
                {
                    "code": code,
                    "credits": credits,
                    "weeklyHours": 0,
                    "sortOrder": sort_order * 10,
                }
            )
            raw_requirements = item.get("requirements_raw") or ""
            if raw_requirements:
                codes, remainder = requirement_codes(raw_requirements)
                for required in codes:
                    if required == code:
                        continue
                    key = (code, required, "PREREQUISITE")
                    if key not in seen_relations:
                        seen_relations.add(key)
                        relations.append(
                            {"from": code, "to": required, "type": "PREREQUISITE"}
                        )
                    if required not in courses:
                        courses[required] = {
                            "code": required,
                            "name": required,
                            "defaultCredits": 0,
                            "defaultWeeklyHours": 0,
                        }
                if remainder and len(remainder) >= 4:
                    diagnostics["requirements_non_course"] += 1
                    text = raw_requirements[:200]
                    if (
                        text not in diagnostics["requirements_non_course_texts"]
                        and len(diagnostics["requirements_non_course_texts"]) < 50
                    ):
                        diagnostics["requirements_non_course_texts"].append(text)
        levels.append(
            {
                "number": index,
                "label": normalize_text(block["label"]),
                "courses": level_courses,
            }
        )
    relations.sort(key=lambda row: (row["from"], row["to"], row["type"]))
    degree_raw = raw_plan.get("degree_word") or _degree_word(raw_plan.get("label", ""))
    return {
        "unit": raw_plan["school"],
        "externalPlanId": raw_plan["externalPlanId"],
        "name": normalize_text(raw_plan.get("label")) or raw_plan["externalPlanId"],
        "modality": None,
        "academicDegree": normalize_academic_degree(degree_raw),
        "firstLevel": levels[0]["number"] if levels else 0,
        "campuses": sorted(registry.campus_codes()),
        "levels": levels,
        "relations": relations,
        "sourceRoute": raw_plan.get("route", ""),
    }


def process_study_plans(
    raw_dir: Path, registry: Registry
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Return ``(plan_courses, plans, diagnostics)`` from the raw downloads.

    Plans carry ``modality=None`` here; the catalog processor fills it from
    SIGOA course/term evidence before publishing (the publisher refuses to
    create a plan without a modality).
    """
    manifest_path = raw_dir / "planes" / "planes_manifest.json"
    diagnostics: dict[str, Any] = {
        "pages_ok": 0,
        "pages_error": 0,
        "pages_captcha": 0,
        "plans": 0,
        "items_total": 0,
        "items_without_credits": 0,
        "items_with_requirements": 0,
        "wildcard_rows": 0,
        "non_course_items": 0,
        "non_course_texts": [],
        "requirements_non_course": 0,
        "requirements_non_course_texts": [],
        "duplicate_plan_keys": [],
        "pdf_fallback_pages": 0,
        "failed_plan_draws": [],
        "plans_by_route": {},
        "duplicate_sources": 0,
        "flexible_plan_codes": [],
        "flexible_elective_block": 0,
    }
    courses: dict[str, dict[str, Any]] = {}
    plans: list[dict[str, Any]] = []
    seen_plan_keys: set[tuple[str, str]] = set()
    seen_pdf_source_urls: set[str] = set()
    if not manifest_path.exists():
        diagnostics["failed_plan_draws"].append(
            {"unit": "", "externalPlanId": None, "error": "planes_manifest_missing"}
        )
        return [], [], diagnostics
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in manifest:
        school = str(entry.get("school", ""))
        url = str(entry.get("url", ""))
        if entry.get("status") == "captcha":
            diagnostics["pages_captcha"] += 1
            continue
        if entry.get("status") != "ok":
            diagnostics["pages_error"] += 1
            continue
        # One ficha PDF often covers several career codes (e.g. Ciencias
        # Policiales 00068/00102/00103): parse each source URL once.
        if entry.get("kind") == "pdf" and url:
            if url in seen_pdf_source_urls:
                diagnostics["duplicate_sources"] += 1
                continue
            seen_pdf_source_urls.add(url)
        entry_route = str(entry.get("route") or "html-browser")
        raw_plans: list[dict[str, Any]] = []
        if entry.get("html_file"):
            html = (raw_dir / "planes" / entry["html_file"]).read_text(
                encoding="utf-8", errors="ignore"
            )
            raw_plans, page_diag = parse_plan_html(html, school=school, source_url=url)
            _merge_diagnostics(diagnostics, page_diag)
            for raw_plan in raw_plans:
                raw_plan["route"] = entry_route
        if not raw_plans and entry.get("pdf_files"):
            diagnostics["pdf_fallback_pages"] += 1
            pdf_route = entry_route if "pdf" in entry_route else "pdf"
            for pdf_name in entry["pdf_files"]:
                pdf_plans, page_diag = parse_ficha_pdf(
                    raw_dir / "planes" / pdf_name, school=school, source_url=url
                )
                _merge_diagnostics(diagnostics, page_diag)
                for raw_plan in pdf_plans:
                    raw_plan["route"] = pdf_route
                raw_plans.extend(pdf_plans)
        if not raw_plans:
            diagnostics["pages_error"] += 1
            continue
        diagnostics["pages_ok"] += 1
        for raw_plan in raw_plans:
            key = (school, raw_plan["externalPlanId"])
            if key in seen_plan_keys:
                diagnostics["duplicate_plan_keys"].append(
                    {"unit": school, "externalPlanId": raw_plan["externalPlanId"]}
                )
                continue
            seen_plan_keys.add(key)
            plan = _canonical_plan(raw_plan, registry, courses, diagnostics)
            plans.append(plan)
            diagnostics["plans"] += 1
            by_route = diagnostics["plans_by_route"]
            by_route[plan["sourceRoute"]] = by_route.get(plan["sourceRoute"], 0) + 1
    # Declarative flexible plan (00008 Estudios Universitarios): its
    # official plan is free-choice by design, so it is published from the
    # registered flexible source, never as a failed draw.
    flexible_plan = build_flexible_plan_00008(registry, courses, diagnostics)
    flexible_key = (flexible_plan["unit"], flexible_plan["externalPlanId"])
    if flexible_key not in seen_plan_keys:
        seen_plan_keys.add(flexible_key)
        plans.append(flexible_plan)
        diagnostics["plans"] += 1
        by_route = diagnostics["plans_by_route"]
        route_name = flexible_plan["sourceRoute"]
        by_route[route_name] = by_route.get(route_name, 0) + 1
        diagnostics["flexible_plan_codes"].append("00008")

    plans.sort(key=lambda row: (row["unit"], row["externalPlanId"]))
    return [courses[code] for code in sorted(courses)], plans, diagnostics
