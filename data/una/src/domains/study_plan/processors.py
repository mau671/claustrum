"""Stateless study-plan extraction from DSpace plan PDFs.

Turns the downloaded DSpace bitstreams into canonical plans, courses and
levels. PDFs carry the mesh, credits and hours but no prerequisite column
(measured 0% in the spikes), so relations start empty and are filled later
from Banner 8 course details. Rows without a course code (Estudios
Generales generics, "Por asignar" placeholders) are omitted and counted.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_academic_degree
from claustrum_publisher.text import normalize_text
from pypdf import PdfReader

from src.domains.registry import Registry

_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_PREFIX_RE = re.compile(r"^([IVXLCDM]+|\d+)\s+([IVXLCDM]+|\d+)\s+(.*)$")
_CODE_RE = re.compile(r"\b([A-Z]{2,4})\s*-?\s*(\d{3,4}[A-Z]{0,2})\b")
_TRAILING_TOKEN_RE = re.compile(r"^\d+(?:[.,]\d+)?[A-Z]?$")
_DIGITS_PREFIX_RE = re.compile(r"^(\d+)")
_WHITESPACE_RE = re.compile(r"\s+")


def _roman_or_int(token: str) -> int | None:
    text = token.strip().upper()
    if text.isdigit():
        return int(text)
    if not text or any(ch not in _ROMAN_VALUES for ch in text):
        return None
    total = 0
    previous = 0
    for char in reversed(text):
        value = _ROMAN_VALUES[char]
        if value < previous:
            total -= value
        else:
            total += value
            previous = value
    return total


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value or "")
    folded = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _WHITESPACE_RE.sub(" ", folded).strip().upper()


def _token_int(token: str) -> int | None:
    match = _DIGITS_PREFIX_RE.match(str(token or ""))
    return int(match.group(1)) if match else None


def _is_trailing_token(token: str) -> bool:
    folded = token.upper()
    return bool(_TRAILING_TOKEN_RE.match(token)) or folded in {"NO", "SI", "SÍ"}


def parse_plan_text(text: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Parse DSpace plan-PDF text into course rows (pure, fixture tested).

    Header is ``NIVEL | CICLO | CÓDIGO | NOMBRE | CRÉDITOS | HORAS ...``;
    the trailing numeric run is credits plus the hourly columns, whose
    count varies by plan (some add G/I gira or investigación columns), so
    credits is the first trailing token and weekly hours (HT) the
    second-to-last one. Lab rows without a NIVEL/CICLO prefix inherit the
    previous row's level/ciclo.
    """
    rows: list[dict[str, Any]] = []
    diagnostics = {
        "prefix_lines": 0,
        "rows_kept": 0,
        "skipped_no_code": 0,
        "skipped_duplicate": 0,
        "skipped_invalid": 0,
    }
    seen_codes: set[str] = set()
    last_nivel: int | None = None
    last_ciclo: int | None = None
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        folded = _fold(line)
        if "NOMBRE DEL CURSO" in folded and "NIVEL" in folded:
            continue
        prefix = _PREFIX_RE.match(line)
        if prefix:
            diagnostics["prefix_lines"] += 1
            nivel = _roman_or_int(prefix.group(1))
            ciclo = _roman_or_int(prefix.group(2))
            if nivel is not None and ciclo is not None:
                last_nivel, last_ciclo = nivel, ciclo
            remainder = prefix.group(3)
        else:
            nivel, ciclo = last_nivel, last_ciclo
            remainder = line
            if _CODE_RE.search(line) is None or _CODE_RE.search(line).start() > 2:
                continue
            if nivel is None or ciclo is None:
                nivel, ciclo = 1, 1
        code_match = _CODE_RE.search(remainder)
        if code_match is None:
            diagnostics["skipped_no_code"] += 1
            continue
        code = f"{code_match.group(1)}{code_match.group(2)}"
        tokens = remainder[code_match.end() :].strip().split()
        trailing: list[str] = []
        while tokens and _is_trailing_token(tokens[-1]):
            trailing.insert(0, tokens.pop())
        if not trailing:
            diagnostics["skipped_invalid"] += 1
            continue
        name = " ".join(tokens).strip(" -")
        credits = _token_int(trailing[0])
        if not name or credits is None:
            diagnostics["skipped_invalid"] += 1
            continue
        if code in seen_codes:
            diagnostics["skipped_duplicate"] += 1
            continue
        if len(trailing) >= 3:
            weekly_hours = _token_int(trailing[-2]) or 0
        elif len(trailing) == 2:
            weekly_hours = _token_int(trailing[1]) or 0
        else:
            weekly_hours = 0
        seen_codes.add(code)
        rows.append(
            {
                "level": nivel if nivel is not None else 1,
                "ciclo": ciclo if ciclo is not None else 1,
                "code": code,
                "name": name,
                "credits": credits,
                "weekly_hours": weekly_hours,
            }
        )
        diagnostics["rows_kept"] += 1
    return rows, diagnostics


_DEGREE_SHORT = {
    "BACHILLERATO UNIVERSITARIO": "BACHILLERATO",
    "LICENCIATURA": "LICENCIATURA",
    "MAESTRÍA": "MAESTRIA",
    "DOCTORADO ACADÉMICO": "DOCTORADO",
    "DIPLOMADO": "DIPLOMADO",
}


def infer_academic_degree(filename: str, grados: list[str]) -> str:
    """Infer the plan degree from the PDF filename, else the WP grados."""
    folded = _fold(urllib.parse.unquote(str(filename or "")))
    label = ""
    if "DOCT" in folded:
        label = "DOCTORADO ACADEMICO"
    elif (
        "MAESTRI" in folded
        or folded.startswith("MA_")
        or folded.startswith("MA ")
        or "_MA_" in folded
    ):
        label = "MAESTRÍA"
    elif "BACH" in folded:
        label = "BACHILLERATO"
    elif "LIC" in folded:
        label = "LICENCIATURA"
    elif "DIPL" in folded:
        label = "DIPLOMADO"
    elif len(grados) == 1:
        label = grados[0]
    elif grados:
        label = "BACHILLERATO" if any("BACHILLER" in _fold(g) for g in grados) else grados[0]
    return normalize_academic_degree(label)


def _load_dspace_index(raw_dir: Path) -> list[dict[str, Any]]:
    path = raw_dir / "dspace" / "index.json"
    if not path.exists():
        msg = f"DSpace index not found at {path}"
        raise FileNotFoundError(msg)
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, list) else []


def _pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def process_study_plan_complete(
    raw_dir: Path, registry: Registry
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Return ``(courses, plans, diagnostics)`` from the DSpace downloads."""
    courses: dict[str, dict[str, Any]] = {}
    plans: dict[tuple[str, str], dict[str, Any]] = {}
    diagnostics: dict[str, Any] = {
        "items": 0,
        "failed_handles": [],
        "pdfs_saved": 0,
        "failed_plan_draws": [],
        "plans_without_unit": 0,
        "parse_totals": {
            "rows_kept": 0,
            "skipped_no_code": 0,
            "skipped_duplicate": 0,
            "skipped_invalid": 0,
        },
    }

    def ensure_course(
        code: str, name: str = "", credits: int | None = None, weekly: int | None = None
    ) -> str:
        existing = courses.get(code)
        clean_name = normalize_text(name)
        if existing is None:
            courses[code] = {
                "code": code,
                "name": clean_name or code,
                "defaultCredits": credits or 0,
                "defaultWeeklyHours": weekly or 0,
            }
            return code
        if clean_name and existing["name"] == code:
            existing["name"] = clean_name
        if credits and not existing["defaultCredits"]:
            existing["defaultCredits"] = credits
        if weekly and not existing["defaultWeeklyHours"]:
            existing["defaultWeeklyHours"] = weekly
        return code

    for entry in _load_dspace_index(raw_dir):
        if not isinstance(entry, dict):
            continue
        diagnostics["items"] += 1
        handle = str(entry.get("handle") or "")
        if entry.get("error"):
            diagnostics["failed_handles"].append(
                {"handle": handle, "error": entry["error"]}
            )
            continue
        associations = registry.associations_for_handle(handle)
        unit_code = ""
        for assoc in associations:
            if assoc.get("unit_code"):
                unit_code = str(assoc["unit_code"])
                break
        campuses = sorted(
            {
                campus
                for assoc in associations
                for campus in assoc.get("campus_codes", [])
            }
        )
        grados = sorted(
            {grado for assoc in associations for grado in assoc.get("grados", [])}
        )
        base_title = ""
        for assoc in associations:
            if assoc.get("title"):
                base_title = str(assoc["title"])
                break
        if not base_title:
            base_title = str(entry.get("title") or handle)
        pdf_records = [
            record
            for record in entry.get("pdfs", []) or []
            if isinstance(record, dict)
        ]
        saved_records = [r for r in pdf_records if r.get("status") == "saved"]
        for record in pdf_records:
            external_plan_id = str(record.get("externalPlanId") or "")
            if record.get("status") != "saved":
                diagnostics["failed_plan_draws"].append(
                    {
                        "unit": unit_code,
                        "externalPlanId": external_plan_id,
                        "error": record.get("error") or "pdf_not_downloaded",
                        "complete": False,
                    }
                )
                continue
            diagnostics["pdfs_saved"] += 1
            if not unit_code:
                diagnostics["plans_without_unit"] += 1
                continue
            pdf_path = raw_dir / str(record.get("path") or "")
            try:
                rows, parse_diag = parse_plan_text(_pdf_text(pdf_path))
            except Exception as exc:  # noqa: BLE001 - recorded per PDF
                diagnostics["failed_plan_draws"].append(
                    {
                        "unit": unit_code,
                        "externalPlanId": external_plan_id,
                        "error": f"{type(exc).__name__}: {exc}",
                        "complete": False,
                    }
                )
                continue
            for key_name in diagnostics["parse_totals"]:
                diagnostics["parse_totals"][key_name] += int(
                    parse_diag.get(key_name, 0)
                )
            degree = infer_academic_degree(str(record.get("file") or ""), grados)
            plan_name = normalize_text(base_title) or external_plan_id
            if len(saved_records) > 1 and degree != "NO OTORGA":
                plan_name = f"{plan_name} ({_DEGREE_SHORT.get(degree, degree)})"
            plan_key = (unit_code, external_plan_id)
            if plan_key in plans:
                continue
            rows_sorted = sorted(
                rows, key=lambda r: (r["level"], r["ciclo"], r["code"])
            )
            levels: dict[int, dict[str, Any]] = {}
            sort_orders: dict[int, int] = {}
            for row in rows_sorted:
                ensure_course(
                    row["code"], row["name"], row["credits"], row["weekly_hours"]
                )
                level_number = int(row["level"])
                level = levels.setdefault(
                    level_number,
                    {
                        "number": level_number,
                        "label": f"NIVEL {level_number}",
                        "courses": [],
                    },
                )
                order = sort_orders.get(level_number, 0)
                level["courses"].append(
                    {
                        "code": row["code"],
                        "credits": int(row["credits"]),
                        "weeklyHours": int(row["weekly_hours"]),
                        "sortOrder": order,
                    }
                )
                sort_orders[level_number] = order + 10
            plan_levels = [levels[number] for number in sorted(levels)]
            for level in plan_levels:
                level["courses"].sort(
                    key=lambda item: (item["sortOrder"], item["code"])
                )
            plans[plan_key] = {
                "unit": unit_code,
                "externalPlanId": external_plan_id,
                "name": plan_name,
                "modality": "CICLO",
                "academicDegree": degree,
                "firstLevel": min(levels) if levels else 0,
                "campuses": campuses,
                "levels": plan_levels,
                "relations": [],
            }

    diagnostics["failed_plan_draws"] = [
        entry
        for entry in diagnostics["failed_plan_draws"]
        if entry.get("externalPlanId")
    ]
    return (
        [courses[code] for code in sorted(courses)],
        [plans[key] for key in sorted(plans)],
        diagnostics,
    )


def add_stub_courses(
    courses: list[dict[str, Any]], details: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Add stub courses for prerequisite codes discovered in details."""
    by_code = {str(course["code"]): course for course in courses if course.get("code")}
    for code, detail in sorted(details.items()):
        if code in by_code:
            continue
        by_code[code] = {
            "code": code,
            "name": normalize_text(detail.get("name")) or code,
            "defaultCredits": int(detail.get("credits") or 0),
            "defaultWeeklyHours": 0,
        }
    return [by_code[code] for code in sorted(by_code)]


def apply_course_enrichment(
    courses: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    details: dict[str, dict[str, Any]],
    errors: dict[str, str],
) -> dict[str, Any]:
    """Apply Banner 8 credits/prerequisites onto courses and plans.

    Disjunction prerequisite expressions (``A o B``) are recorded as plain
    PREREQUISITE relations for every code mentioned; the lost or-semantics
    is counted in the returned diagnostics.
    """
    by_code: dict[str, dict[str, Any]] = {}
    for course in courses:
        code = normalize_text(course.get("code"))
        if code:
            by_code[code] = course
    for code, detail in sorted(details.items()):
        course = by_code.get(code)
        if course is None:
            course = {
                "code": code,
                "name": normalize_text(detail.get("name")) or code,
                "defaultCredits": int(detail.get("credits") or 0),
                "defaultWeeklyHours": 0,
            }
            by_code[code] = course
            courses.append(course)
        if detail.get("credits") is not None:
            course["defaultCredits"] = int(detail["credits"])
        detail_name = normalize_text(detail.get("name"))
        if detail_name and (not course.get("name") or course["name"] == code):
            course["name"] = detail_name

    relations_added = 0
    for plan in plans:
        known = {
            (rel["from"], rel["to"], rel["type"]) for rel in plan.get("relations", [])
        }
        for level in plan.get("levels", []):
            for level_course in level.get("courses", []):
                code = str(level_course.get("code") or "")
                detail = details.get(code)
                if not detail:
                    continue
                for target in detail.get("prereq_codes", []) or []:
                    if target == code:
                        continue
                    if target not in by_code:
                        target_detail = details.get(target, {})
                        stub = {
                            "code": target,
                            "name": normalize_text(target_detail.get("name"))
                            or target,
                            "defaultCredits": int(
                                target_detail.get("credits") or 0
                            ),
                            "defaultWeeklyHours": 0,
                        }
                        by_code[target] = stub
                        courses.append(stub)
                    relation = {
                        "from": code,
                        "to": target,
                        "type": "PREREQUISITE",
                    }
                    key = (relation["from"], relation["to"], relation["type"])
                    if key not in known:
                        known.add(key)
                        plan["relations"].append(relation)
                        relations_added += 1
        plan["relations"].sort(
            key=lambda rel: (rel["from"], rel["type"], rel["to"])
        )
    courses.sort(key=lambda course: str(course.get("code") or ""))
    return {
        "fetched": len(details),
        "errors": len(errors),
        "error_codes": sorted(errors)[:100],
        "disjunction_courses": sum(
            1
            for detail in details.values()
            if detail.get("has_disjunction") and detail.get("prereq_codes")
        ),
        "relations_added": relations_added,
    }
