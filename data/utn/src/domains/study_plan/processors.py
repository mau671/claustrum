"""Stateless study-plan extraction from UTN plan PDFs.

Adapted from the measured spike parser (script 16): each plan PDF carries a
header (``Ref.: P_<SIGLA> <COD>-<año>``, ``Carrera:``, ``Grado Académico:``)
and courses grouped by ``Nivel`` with columns Código/Materia/Créditos/
Requisitos, plus trailing elective blocks. One canonical plan is built per
``(unit sigla, plan code)`` merging the degree PDFs that share the code
(e.g. Diplomado levels 1-6 + Bachillerato levels 7-11 of ``B06-2025``).
Requirement code lists become PREREQUISITE relations (AND); level phrases
such as "Niveles anteriores aprobados" create no relation and are counted
in the diagnostics.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_academic_degree
from claustrum_publisher.text import normalize_text

from src.domains.registry import MODALITY_CODE
from src.domains.registry import Registry
from src.domains.registry import _sigla_from_carrera_line
from src.infra.utn_site.pdf import pdf_lines
from src.infra.utn_site.pdf import parse_plan_header

# Course start at line start: code token then an uppercase name (spike 16).
START_RE = re.compile(
    r"^([A-Z][A-Z0-9]{1,7}-(?:[A-Z0-9]{1,5})|[A-Z]{3,}\d{2}|[A-Z]{2,}EL-[A-Z0-9]+|[A-Z]+EL\d+)\s+(.+)$"
)
_REQ_CODE_RE = re.compile(r"[A-Z][A-Z0-9]{1,7}-[A-Z0-9]{1,5}|[A-Z]{3,}\d{2}")
_FRASE_NIVELES_RE = re.compile(r"Niveles \d+ y \d+ aprobados")
_ELECTIVA_BLOCK_RE = re.compile(r"^ELECTIV[OA]\b\s*(I{1,3}|IV)?\b")
_DEGREE_RANK = {
    "NO OTORGA": 0,
    "DIPLOMADO": 1,
    "BACHILLERATO UNIVERSITARIO": 2,
    "LICENCIATURA": 3,
    "MAESTRÍA": 4,
    "DOCTORADO ACADÉMICO": 5,
    "ASOCIADO": 1,
}
# Institutional prefixes that never own a degree plan by themselves.
_TRANSVERSAL_PREFIXES = {
    "AC", "AD", "ADC", "CB", "FH", "ME", "TCU", "IDCAD", "IDTEC", "IDITA",
}


def is_pure_code_line(value: str) -> bool:
    tokens = value.strip().split()
    if not tokens:
        return False
    return all(
        re.fullmatch(r"[A-Z][A-Z0-9]*-[A-Z0-9\-]+|[A-Z]+\d+|[A-Z]+-[A-Z]+", token)
        for token in tokens
    )


def parse_course_buffer(
    buf: str,
    nivel: int | None,
    seccion: str,
    electiva_block: str | None = None,
) -> dict[str, Any] | None:
    """Parse one buffered course row (spike 16 ``parse_buffer``)."""
    buf = re.sub(r"([A-Z]+)-\s+(\d)", r"\1-\2", buf)
    buf = re.sub(r"\s+", " ", buf).strip()
    match = re.match(r"^(\S+)\s+(.*)$", buf)
    if not match:
        return None
    code, rest = match.group(1), match.group(2)
    if not re.search(r"\d", code) and code != "MP-TFG" and "EL" not in code:
        return {
            "codigo": code,
            "materia": rest,
            "creditos": None,
            "requisitos_raw": "",
            "requisitos_codigos": [],
            "requisito_frase": "",
            "nivel": nivel,
            "seccion": seccion,
            "electiva_block": electiva_block,
            "raw": buf,
            "parse_error": "code_sin_digito",
        }
    candidates = [
        (found, rest[found.end() :].strip())
        for found in re.finditer(r"\s(\d{1,2})(?=\s|$)", rest)
    ]
    if not candidates:
        return {
            "codigo": code,
            "materia": rest,
            "creditos": None,
            "requisitos_raw": "",
            "requisitos_codigos": [],
            "requisito_frase": "",
            "nivel": nivel,
            "seccion": seccion,
            "electiva_block": electiva_block,
            "raw": buf,
            "parse_error": "sin_creditos",
        }
    if seccion == "electivos":
        found, after = candidates[-1]
        return _course_dict(
            code, rest[: found.start()], int(found.group(1)), after, nivel, seccion, electiva_block, buf
        )
    chosen = None
    for found, after in candidates:
        if (
            after == ""
            or after.startswith(("Niveles", "Nivel"))
            or re.match(r"^[A-Z][A-Z0-9]*-", after)
            or re.fullmatch(r"[A-Z0-9\-\s]+", after)
        ):
            chosen = (found, after)
            break
    if chosen is None:
        chosen = candidates[0]
    found, after = chosen
    return _course_dict(
        code, rest[: found.start()], int(found.group(1)), after, nivel, seccion, electiva_block, buf
    )


def _course_dict(
    code: str,
    materia: str,
    creditos: int,
    requisitos_raw: str,
    nivel: int | None,
    seccion: str,
    electiva_block: str | None,
    raw: str,
) -> dict[str, Any]:
    req_codes = _REQ_CODE_RE.findall(requisitos_raw)
    frase = ""
    if "Niveles anteriores aprobados" in requisitos_raw:
        frase = "Niveles anteriores aprobados"
    else:
        frase_match = _FRASE_NIVELES_RE.search(requisitos_raw)
        if frase_match:
            frase = frase_match.group(0)
        elif "Niveles anteriores" in requisitos_raw:
            frase = "Niveles anteriores aprobados"
    # A course never requires itself through a wrapped duplicate code.
    req_codes = [req for req in req_codes if req != code]
    return {
        "codigo": code,
        "materia": materia.strip(),
        "creditos": creditos,
        "requisitos_raw": requisitos_raw.strip(),
        "requisitos_codigos": req_codes,
        "requisito_frase": frase,
        "nivel": nivel,
        "seccion": seccion,
        "electiva_block": electiva_block,
        "raw": raw,
    }


def extract_plan_lines(lines: list[str]) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """State machine over plan PDF lines (spike 16), header + courses."""
    header = parse_plan_header(lines)
    buffers: list[tuple[int | None, str, str | None, str]] = []
    nivel: int | None = None
    seccion = "principal"
    electiva_block: str | None = None
    cur: str | None = None
    cur_nivel: int | None = None
    cur_sec = seccion
    cur_block: str | None = None

    def flush() -> None:
        nonlocal cur
        if cur is not None:
            buffers.append((cur_nivel, cur_sec, cur_block, cur))
            cur = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if (
            line.startswith("Ref.:")
            or line.startswith("Ref:")
            or line.startswith("DGEC")
            or line.startswith("Universidad Técnica")
            or line.startswith("Carrera:")
            or line.startswith("Énfasis:")
            or line.startswith("Plan:")
            or line.startswith("Grado Académico:")
        ):
            continue
        nivel_match = re.match(r"^Nivel\s+(\d+)\s*$", line)
        if nivel_match:
            flush()
            nivel = int(nivel_match.group(1))
            seccion = "principal"
            electiva_block = None
            continue
        if line == "Código Materia Créditos Requisitos" or line.upper() in (
            "CÓDIGO MATERIA CRÉDITOS",
            "CÓDIGO NOMBRE DEL CURSO CRÉDITOS",
        ):
            continue
        if re.match(r"^(CÓDIGO|Codigo)\b", line) and "CRÉDITOS" in line.upper():
            continue
        if line.startswith("Cursos Electivo"):
            flush()
            seccion = "electivos"
            nivel = None
            electiva_block = None
            continue
        electiva_match = _ELECTIVA_BLOCK_RE.match(line.upper())
        if electiva_match and (
            re.match(r"^(ELECTIVA|ELECTIVO)\s+[IV0-9\-\s]*$", line.upper())
            or electiva_match.group(1)
            or line.upper().startswith("ELECTIV")
        ):
            flush()
            seccion = "electivos"
            electiva_block = electiva_match.group(1)
            continue
        if re.search(r"\d+\s+(Subtotal|Total) de Créditos", line) or "Subtotal de Créditos" in line:
            flush()
            continue
        if line.startswith(("La persona", "Los estudiantes", "Para optar", "Asimismo")):
            flush()
            continue
        if cur is not None and is_pure_code_line(line):
            cur += " " + line
            continue
        start_match = START_RE.match(line)
        if start_match and not is_pure_code_line(line):
            flush()
            cur = line
            cur_nivel = nivel
            cur_sec = seccion
            cur_block = electiva_block
            continue
        if cur is not None:
            cur += " " + line
    flush()

    courses: list[dict[str, Any]] = []
    for buf_nivel, buf_sec, buf_block, buf in buffers:
        parsed = parse_course_buffer(buf, buf_nivel, buf_sec, buf_block)
        if parsed:
            courses.append(parsed)
    return header, courses


def extract_plan_pdf(path: Path) -> tuple[dict[str, str], list[dict[str, Any]]]:
    return extract_plan_lines(pdf_lines(path))


def normalize_plan_degree(grado_raw: object) -> str:
    """Map a raw ``Grado Académico`` value (``02 Bachillerato``) to the catalogue."""
    text = normalize_text(grado_raw)
    text = re.sub(r"^\d+\s+", "", text).strip()
    return normalize_academic_degree(text)


def _manifest_entries(raw_dir: Path) -> list[dict[str, Any]]:
    path = raw_dir / "plans" / "manifest.json"
    if not path.exists():
        return []
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, list) else []


def _fichas_by_url(raw_dir: Path) -> dict[str, dict[str, Any]]:
    path = raw_dir / "carreras" / "fichas.json"
    if not path.exists():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    fichas = loaded if isinstance(loaded, list) else []
    return {str(item.get("url", "")): item for item in fichas if isinstance(item, dict)}


def _fallback_sigla(courses: list[dict[str, Any]]) -> str:
    prefixes: Counter = Counter()
    for course in courses:
        if course.get("parse_error") or course.get("seccion") != "principal":
            continue
        prefix = str(course.get("codigo", "")).split("-")[0]
        prefix = re.sub(r"\d+$", "", prefix)
        if prefix and prefix not in _TRANSVERSAL_PREFIXES:
            prefixes[prefix] += 1
    if not prefixes:
        return "UNKNOWN"
    return sorted(prefixes.items(), key=lambda item: (-item[1], item[0]))[0][0]


@dataclass
class PlanExtraction:
    courses: list[dict[str, Any]] = field(default_factory=list)
    plans: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    failed_draws: list[dict[str, Any]] = field(default_factory=list)


def process_study_plans(raw_dir: Path, registry: Registry) -> PlanExtraction:
    """Return canonical courses/plans plus diagnostics and failed draws."""
    entries = _manifest_entries(raw_dir)
    fichas_by_url = _fichas_by_url(raw_dir)
    diagnostics: dict[str, Any] = {
        "plan_pdfs_total": len(entries),
        "plan_pdfs_parsed": 0,
        "plan_pdfs_failed": 0,
        "courses_main": 0,
        "courses_electivos": 0,
        "phrase_requirements": 0,
        "stub_courses": 0,
        "credit_conflicts": 0,
        "duplicate_level_courses": 0,
        "unleveled_electives": 0,
        "parse_errors": 0,
    }
    failed_draws: list[dict[str, Any]] = []
    catalog: dict[str, dict[str, Any]] = {}
    # (sigla, plan_code) -> accumulator
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    def ensure_course(code_raw: Any, name_raw: Any = None, credits: int | None = None) -> str | None:
        code = normalize_text(code_raw)
        if not code or code.isdigit():
            return None
        name = normalize_text(name_raw)
        existing = catalog.get(code)
        if existing is None:
            catalog[code] = {
                "code": code,
                "name": name or code,
                "defaultCredits": credits or 0,
                "defaultWeeklyHours": 0,
            }
            return code
        if name and name != code and len(name) > len(existing["name"]):
            existing["name"] = name
        if credits:
            if not existing["defaultCredits"]:
                existing["defaultCredits"] = credits
            elif existing["defaultCredits"] != credits:
                diagnostics["credit_conflicts"] += 1
        return code

    saved_entries = [
        entry
        for entry in entries
        if isinstance(entry, dict) and entry.get("status") == "saved" and entry.get("path")
    ]
    for entry in sorted(saved_entries, key=lambda item: str(item.get("path", ""))):
        path = raw_dir / str(entry["path"])
        if not path.exists():
            diagnostics["plan_pdfs_failed"] += 1
            failed_draws.append(
                {"unit": "", "externalPlanId": None, "error": "missing_pdf", "url": entry.get("url")}
            )
            continue
        try:
            header, courses = extract_plan_pdf(path)
        except Exception as exc:  # noqa: BLE001 - per-PDF isolation
            diagnostics["plan_pdfs_failed"] += 1
            failed_draws.append(
                {
                    "unit": "",
                    "externalPlanId": None,
                    "error": f"{type(exc).__name__}: {exc}",
                    "url": entry.get("url"),
                }
            )
            continue
        principal = [c for c in courses if not c.get("parse_error")]
        diagnostics["parse_errors"] += sum(1 for c in courses if c.get("parse_error"))
        plan_code = normalize_text(header.get("plan_code", ""))
        sigla, carrera_name = _sigla_from_carrera_line(header.get("carrera_line", ""))
        if not sigla:
            sigla = normalize_text(header.get("ref_sigla", ""))
        if not sigla:
            sigla = _fallback_sigla(courses)
        if not plan_code or not principal:
            diagnostics["plan_pdfs_failed"] += 1
            failed_draws.append(
                {
                    "unit": sigla,
                    "externalPlanId": plan_code or None,
                    "error": "missing_plan_code_or_no_courses",
                    "url": entry.get("url"),
                }
            )
            continue
        diagnostics["plan_pdfs_parsed"] += 1
        key = (sigla, plan_code)
        group = groups.setdefault(
            key,
            {
                "unit": sigla,
                "externalPlanId": plan_code,
                "name": carrera_name or header.get("plan_line", "") or plan_code,
                "degrees": [],
                "levels": {},  # (nivel, code) -> level course
                "level_order": [],
                "relations": set(),
                "phrase_courses": set(),
                "campuses": set(),
                "elective_slots": {},  # roman block -> nivel of EL-<roman> slot
                "pending_electives": [],
            },
        )
        if carrera_name and len(carrera_name) > len(group["name"]):
            group["name"] = carrera_name
        group["degrees"].append(normalize_plan_degree(header.get("grado_raw", "")))
        for ficha_url in entry.get("ficha_urls", []) or []:
            ficha = fichas_by_url.get(str(ficha_url), {})
            for campus in ficha.get("campus_codes", []) or []:
                code = normalize_text(campus)
                if code:
                    group["campuses"].add(code)
        # Elective slot levels from this PDF's principal EL-<roman> courses.
        for course in principal:
            code = normalize_text(course.get("codigo", ""))
            slot = re.search(r"EL-?(I{1,3}|IV)$", code)
            if slot and course.get("seccion") == "principal" and course.get("nivel") is not None:
                group["elective_slots"].setdefault(slot.group(1), int(course["nivel"]))

        for course in principal:
            code = ensure_course(course.get("codigo"), course.get("materia"), course.get("creditos"))
            if not code:
                continue
            if course.get("seccion") == "electivos":
                diagnostics["courses_electivos"] += 1
                group["pending_electives"].append((code, course))
                continue
            diagnostics["courses_main"] += 1
            nivel = course.get("nivel")
            if nivel is None:
                diagnostics["unleveled_electives"] += 1
                continue
            level_key = (int(nivel), code)
            if level_key in group["levels"]:
                diagnostics["duplicate_level_courses"] += 1
                continue
            group["levels"][level_key] = {
                "code": code,
                "credits": int(course.get("creditos") or 0),
                "weeklyHours": 0,
                "sortOrder": 0,
            }
            if course.get("requisito_frase"):
                group["phrase_courses"].add(code)
            for req in course.get("requisitos_codigos", []) or []:
                req_code = normalize_text(req)
                if req_code and req_code not in catalog and req_code != code:
                    diagnostics["stub_courses"] += 1
                target = ensure_course(req)
                if target and target != code:
                    group["relations"].add((code, target, "PREREQUISITE"))

    plans: list[dict[str, Any]] = []
    for key in sorted(groups):
        group = groups[key]
        # Attach electives to the level of their EL-<roman> slot when known.
        for code, course in group["pending_electives"]:
            block = course.get("electiva_block")
            nivel = group["elective_slots"].get(block) if block else None
            if nivel is None and group["levels"]:
                nivel = max(level_number for level_number, _ in group["levels"])
            if nivel is None:
                diagnostics["unleveled_electives"] += 1
                continue
            level_key = (int(nivel), code)
            if level_key in group["levels"]:
                diagnostics["duplicate_level_courses"] += 1
                continue
            group["levels"][level_key] = {
                "code": code,
                "credits": int(course.get("creditos") or 0),
                "weeklyHours": 0,
                "sortOrder": 0,
            }
            if course.get("requisito_frase"):
                group["phrase_courses"].add(code)
            for req in course.get("requisitos_codigos", []) or []:
                target = ensure_course(req)
                if target and target != code:
                    group["relations"].add((code, target, "PREREQUISITE"))
        diagnostics["phrase_requirements"] += len(group["phrase_courses"])

        levels_by_number: dict[int, list[dict[str, Any]]] = {}
        for (nivel, _code), level_course in group["levels"].items():
            levels_by_number.setdefault(nivel, []).append(level_course)
        levels: list[dict[str, Any]] = []
        for nivel in sorted(levels_by_number):
            level_courses = sorted(
                levels_by_number[nivel], key=lambda item: item["code"]
            )
            for position, level_course in enumerate(level_courses):
                level_course["sortOrder"] = (position + 1) * 10
            levels.append(
                {
                    "number": nivel,
                    "label": f"NIVEL {nivel}",
                    "courses": level_courses,
                }
            )
        best_degree = "NO OTORGA"
        best_rank = -1
        for degree in group["degrees"]:
            rank = _DEGREE_RANK.get(degree, 0)
            if rank > best_rank:
                best_rank = rank
                best_degree = degree
        campuses = sorted(group["campuses"])
        if not campuses:
            unit_record = next(
                (unit for unit in registry.units if unit.code == group["unit"]), None
            )
            campuses = sorted(unit_record.campuses) if unit_record else []
        relations = [
            {"from": source, "to": target, "type": rel_type}
            for source, target, rel_type in sorted(group["relations"])
        ]
        plans.append(
            {
                "unit": group["unit"],
                "externalPlanId": group["externalPlanId"],
                "name": group["name"] or group["externalPlanId"],
                "modality": MODALITY_CODE,
                "academicDegree": best_degree,
                "firstLevel": min(levels_by_number) if levels_by_number else 0,
                "campuses": campuses,
                "levels": levels,
                "relations": relations,
            }
        )
    plans.sort(key=lambda plan: (plan["unit"], plan["externalPlanId"]))
    courses_out = [catalog[code] for code in sorted(catalog)]
    diagnostics["courses_total"] = len(courses_out)
    diagnostics["plans_total"] = len(plans)
    return PlanExtraction(
        courses=courses_out,
        plans=plans,
        diagnostics=diagnostics,
        failed_draws=failed_draws,
    )


def process_study_plan_complete(
    raw_dir: Path, registry: Registry
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """ITCR-shaped wrapper returning ``(courses, plans)``."""
    extraction = process_study_plans(raw_dir, registry)
    return extraction.courses, extraction.plans
