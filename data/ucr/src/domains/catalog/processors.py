"""Stateless catalog extraction from CEA rows, Cortes and plan PDFs.

Plans are grouped by externalPlanId (``"<codigoCarrera>-<plan>"`` text).
Every CEA row contributes its PDF URLs; rows repeating the same plan (the
CEA page lists several sedes variants) merge into one plan preferring the
row that carries an Escuela value. Plan campuses come from the Cortes
carrera x recinto matrix (authoritative) and fall back to the CEA SEDES
column map (:func:`map_sedes_to_recintos`) with a diagnostic. Plans whose
PDF could not be fully read (download failure, image-only without OCR,
partially unreadable) are published as shells (name/campuses only, in
``failed_plan_draws``) so the publisher never replaces their levels
destructively.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from urllib.parse import urlparse

from claustrum_publisher.text import normalize_text

from src.domains.registry import Registry
from src.domains.registry import map_sedes_to_recintos
from src.domains.registry import unit_slug
from src.domains.study_plan.processors import extract_relation_codes
from src.domains.study_plan.processors import normalize_course_code
from src.domains.study_plan.processors import process_plan_pdf

PLAN_MODALITY = "SEMESTRE"

_FILENAME_PLAN_RE = re.compile(r"(\d{6})-(\d+)")
_FILENAME_CODE_RE = re.compile(r"(\d{6})")


def derive_external_plan_id(row: dict[str, Any], pdf_url: str) -> tuple[str, str]:
    """Return ``(codigo_carrera, external_plan_id)`` for one CEA PDF URL.

    Prefer the ``<codigo>-<plan>`` pair in the file name (handles
    ``420201-1_rotated.pdf`` and ``?rvn=1`` suffixes); otherwise use the
    row CODIGO cell plus the first plan number of the row plan label.
    """
    basename = unquote(urlparse(pdf_url).path.rsplit("/", 1)[-1])
    match = _FILENAME_PLAN_RE.search(basename)
    if match:
        return match.group(1), f"{match.group(1)}-{match.group(2)}"
    code_match = _FILENAME_CODE_RE.search(basename)
    codigo = code_match.group(1) if code_match else (row.get("codigo") or "").strip()
    plan_match = re.search(r"(\d+)", row.get("plan_label") or "")
    plan_number = plan_match.group(1) if plan_match else "1"
    codigo = codigo or "000000"
    return codigo, f"{codigo}-{plan_number}"


def _url_preference(url: str) -> tuple[int, str]:
    basename = unquote(urlparse(url).path.rsplit("/", 1)[-1])
    pattern = 0 if _FILENAME_PLAN_RE.search(basename) else 1
    return (pattern, url)


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _group_plan_candidates(
    cea_rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in cea_rows:
        for pdf_url in row.get("pdf_urls") or []:
            codigo, external_id = derive_external_plan_id(row, pdf_url)
            group = groups.get(external_id)
            if group is None:
                group = {
                    "codigo": codigo,
                    "external_plan_id": external_id,
                    "carreras": [],
                    "grados": [],
                    "sedes": [],
                    "escuela": "",
                    "area": "",
                    "urls": [],
                }
                groups[external_id] = group
            carrera = (row.get("carrera") or "").strip()
            if carrera and carrera not in group["carreras"]:
                group["carreras"].append(carrera)
            grado = (row.get("grado") or "").strip()
            if grado and grado not in group["grados"]:
                group["grados"].append(grado)
            sedes = (row.get("sedes") or "").strip()
            if sedes and sedes not in group["sedes"]:
                group["sedes"].append(sedes)
            escuela = (row.get("escuela") or "").strip()
            if escuela and len(escuela) > len(group["escuela"]):
                group["escuela"] = escuela
            if not group["area"]:
                group["area"] = (row.get("area") or "").strip()
            if pdf_url not in group["urls"]:
                group["urls"].append(pdf_url)
    for group in groups.values():
        group["urls"].sort(key=_url_preference)
        group["name"] = max(group["carreras"], key=len) if group["carreras"] else group["external_plan_id"]
        # Rows without an ESCUELA column (Sedes Regionales table) fall back
        # to the faculty/area heading as the academic unit name.
        group["unit_name"] = group["escuela"] or group["area"] or "SIN ESCUELA"
        group["unit"] = unit_slug(group["unit_name"])
    return groups


def _plan_campuses(
    codigo: str,
    sedes_values: list[str],
    cortes_by_code: dict[str, list[str]],
) -> tuple[list[str], str]:
    """(campuses, source) where source is cortes|cea_sedes|none."""
    if codigo in cortes_by_code:
        return sorted(cortes_by_code[codigo]), "cortes"
    campuses: set[str] = set()
    for sedes in sedes_values:
        campuses.update(map_sedes_to_recintos(sedes))
    if campuses:
        return sorted(campuses), "cea_sedes"
    return [], "none"


def process_catalog(
    registry: Registry,
    raw_dir: Path,
    alt_manifest: dict[str, Any] | None = None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
]:
    """Return ``(courses, plans, unit_campuses, draw_outcomes, diagnostics)``.

    Per plan, sources are tried in order: CEA PDF (text + OCR ladder via
    ``process_plan_pdf``), then each external alternative from
    ``alt_manifest`` (text + OCR). The first complete draw with courses
    wins; its source is recorded in the draw outcome. If nothing parses
    completely the plan stays a shell (see module docstring).
    """
    cea_payload = _load_json(raw_dir / "cea" / "cea.json") or {}
    cea_rows = cea_payload.get("rows") or []
    cortes_payload = _load_json(raw_dir / "cortes" / "cortes.json") or {}
    planes_manifest = _load_json(raw_dir / "cea" / "planes_manifest.json") or {}

    cortes_by_code: dict[str, set[str]] = {}
    for recinto, entry in (cortes_payload.get("per_recinto") or {}).items():
        for row in (entry or {}).get("rows") or []:
            codigo = str(row.get("codigo") or "").strip()
            if codigo:
                cortes_by_code.setdefault(codigo, set()).add(str(recinto))

    groups = _group_plan_candidates(cea_rows)

    courses: dict[str, dict[str, Any]] = {}
    plans: dict[tuple[str, str], dict[str, Any]] = {}
    draw_outcomes: list[dict[str, Any]] = []

    def ensure_course(
        raw_code: Any,
        raw_name: Any = None,
        credits: int | None = None,
        weekly_hours: int | None = None,
    ) -> str | None:
        code = normalize_course_code(
            normalize_text(raw_code) if isinstance(raw_code, str) else raw_code
        )
        if not code or code.isdigit():
            return None
        name = normalize_text(raw_name)
        existing = courses.get(code)
        if existing is None:
            courses[code] = {
                "code": code,
                "name": name or code,
                "defaultCredits": credits or 0,
                "defaultWeeklyHours": weekly_hours or 0,
            }
            return code
        if name and name != code:
            existing["name"] = name
        if credits and not existing["defaultCredits"]:
            existing["defaultCredits"] = credits
        if weekly_hours and not existing["defaultWeeklyHours"]:
            existing["defaultWeeklyHours"] = weekly_hours
        return code

    def add_relation(
        plan: dict[str, Any], from_code: str, to_code: Any, relation_type: str
    ) -> None:
        target = ensure_course(to_code)
        if not target or target == from_code:
            return
        relation = {"from": from_code, "to": target, "type": relation_type}
        known = {(r["from"], r["to"], r["type"]) for r in plan["relations"]}
        if (relation["from"], relation["to"], relation["type"]) not in known:
            plan["relations"].append(relation)

    diagnostics = {
        "plans_total": len(groups),
        "plans_from_cortes": 0,
        "plans_from_cea_sedes": 0,
        "plans_without_campus": 0,
        "image_only_plans": 0,
        "ocr_recovered_plans": 0,
        "partial_plans": 0,
        "download_failed_plans": 0,
        "courses_without_layout_relations": 0,
        "alt_recovered_plans": 0,
        "alt_attempted_plans": 0,
        "url_variant_recovered": sum(
            1
            for record in planes_manifest.values()
            if isinstance(record, dict) and record.get("variant_url")
        ),
    }

    for external_id in sorted(groups):
        group = groups[external_id]
        unit = group["unit"]
        campuses, campus_source = _plan_campuses(
            group["codigo"], group["sedes"], cortes_by_code
        )
        if campus_source == "cortes":
            diagnostics["plans_from_cortes"] += 1
        elif campus_source == "cea_sedes":
            diagnostics["plans_from_cea_sedes"] += 1
        else:
            diagnostics["plans_without_campus"] += 1

        plan = {
            "unit": unit,
            "externalPlanId": external_id,
            "name": group["name"],
            "modality": PLAN_MODALITY,
            "academicDegree": normalize_text(group["grados"][0]) if group["grados"] else "NO OTORGA",
            "firstLevel": 0,
            "campuses": campuses,
            "levels": [],
            "relations": [],
        }
        plans[(unit, external_id)] = plan

        # Candidate sources in fallback order: CEA first (text + OCR ladder
        # inside process_plan_pdf), then registered external alternatives.
        candidates: list[tuple[str, str, Path]] = []
        for url in group["urls"]:
            entry = planes_manifest.get(url) or {}
            if entry.get("is_pdf") and entry.get("path"):
                candidates.append(("cea", url, Path(entry["path"])))
                break
        for alt in (alt_manifest or {}).get(external_id) or []:
            if isinstance(alt, dict) and alt.get("is_pdf") and alt.get("path"):
                candidates.append(
                    (f"alt:{alt.get('label', '')}", str(alt.get("url", "")), Path(alt["path"]))
                )

        outcome: dict[str, Any] = {
            "unit": unit,
            "externalPlanId": external_id,
            "campuses": campuses,
            "campus_source": campus_source,
            "complete": False,
            "error": None,
            "source": None,
            "source_url": None,
        }
        parsed = None
        cea_error: str | None = (
            None
            if any(label == "cea" for label, _url, _path in candidates)
            else "download_failed"
        )
        attempts: list[dict[str, Any]] = []
        for label, url, candidate_path in candidates:
            try:
                result = process_plan_pdf(candidate_path)
            except Exception as exc:  # noqa: BLE001 - per-plan isolation
                error = f"parse_error:{type(exc).__name__}"
                attempts.append({"source": label, "url": url, "error": error})
                if label == "cea":
                    cea_error = error
                continue
            if not result.has_text:
                error = (
                    "image_only_ocr_failed"
                    if result.ocr_available
                    else "image_only_no_ocr"
                )
            elif not result.complete:
                # Partially readable PDF (unreadable pages remain, or the
                # document ends without its closing TOTAL): never publish
                # levels from a partial draw.
                error = (
                    "partial_text_ocr_failed"
                    if result.ocr_available
                    else "partial_text_no_ocr"
                )
            elif not result.courses:
                error = "no_courses_parsed"
            else:
                error = None
            attempts.append(
                {
                    "source": label,
                    "url": url,
                    "error": error,
                    "pages": result.pages,
                    "zero_text_pages": result.zero_text_pages,
                    "ocr_pages": result.ocr_pages,
                    "blank_pages": result.blank_pages,
                    "courses_parsed": len(result.courses),
                }
            )
            if label == "cea":
                cea_error = error
                outcome["pages"] = result.pages
                outcome["zero_text_pages"] = result.zero_text_pages
                outcome["ocr_pages"] = result.ocr_pages
                outcome["blank_pages"] = result.blank_pages
                outcome["courses_parsed"] = len(result.courses)
            if error is None:
                parsed = result
                outcome["source"] = label
                outcome["source_url"] = url
                break

        if any(attempt["source"] != "cea" for attempt in attempts):
            diagnostics["alt_attempted_plans"] += 1

        if parsed is None:
            outcome["error"] = cea_error or (
                attempts[-1]["error"] if attempts else "download_failed"
            )
            if attempts:
                outcome["attempts"] = attempts
            if cea_error == "download_failed" or not candidates:
                outcome["error"] = cea_error or "download_failed"
                diagnostics["download_failed_plans"] += 1
            elif cea_error and cea_error.startswith("image_only"):
                diagnostics["image_only_plans"] += 1
            elif cea_error and cea_error.startswith("partial"):
                diagnostics["partial_plans"] += 1
            draw_outcomes.append(outcome)
            continue

        outcome["complete"] = True
        outcome["attempts"] = attempts
        if outcome["source"] == "cea":
            if parsed.ocr_pages:
                diagnostics["ocr_recovered_plans"] += 1
        else:
            diagnostics["alt_recovered_plans"] += 1

        levels: dict[int, dict[str, Any]] = {}
        for course in parsed.courses:
            code = ensure_course(
                course["code"],
                course.get("name"),
                course.get("credits") or 0,
                course.get("weekly_hours") or 0,
            )
            if code is None:
                continue
            number = int(course.get("level_number") or 0)
            label = str(course.get("level_label") or "SIN CICLO").strip() or "SIN CICLO"
            level = levels.setdefault(number, {"number": number, "label": label, "courses": []})
            level["courses"].append(
                {
                    "code": code,
                    "credits": int(course.get("credits") or 0),
                    "weeklyHours": int(course.get("weekly_hours") or 0),
                    "sortOrder": len(level["courses"]) * 10,
                }
            )
            if not course.get("layout_req") and not course.get("layout_corr"):
                diagnostics["courses_without_layout_relations"] += 1
            for required in extract_relation_codes(course.get("layout_req")):
                add_relation(plan, code, required, "PREREQUISITE")
            for corequired in extract_relation_codes(course.get("layout_corr")):
                add_relation(plan, code, corequired, "COREQUISITE")

        plan["levels"] = sorted(levels.values(), key=lambda item: item["number"])
        for level in plan["levels"]:
            level["courses"].sort(key=lambda item: (item["sortOrder"], item["code"]))
        if plan["levels"]:
            plan["firstLevel"] = int(plan["levels"][0]["number"])
        plan["relations"].sort(key=lambda item: (item["from"], item["type"], item["to"]))
        draw_outcomes.append(outcome)

    plans_list = [plans[key] for key in sorted(plans)]
    for plan in plans_list:
        plan["levels"].sort(key=lambda item: (item["number"], item["label"]))
        plan["relations"].sort(key=lambda item: (item["from"], item["type"], item["to"]))

    # Unit campuses: derive from plan campuses plus registry units seen at
    # campuses via CEA structure (unit -> campuses of its plans).
    unit_campuses_map: dict[tuple[str, str], str] = {}
    for plan in plans_list:
        for campus in plan["campuses"]:
            unit_campuses_map[(plan["unit"], campus)] = _unit_name_for(
                plan["unit"], registry, groups
            )
    unit_campuses = [
        {"unit": unit, "unitName": name, "campus": campus}
        for (unit, campus), name in sorted(unit_campuses_map.items())
    ]

    return (
        [courses[code] for code in sorted(courses)],
        plans_list,
        unit_campuses,
        draw_outcomes,
        diagnostics,
    )


def _unit_name_for(unit: str, registry: Registry, groups: dict[str, dict[str, Any]]) -> str:
    for candidate in registry.units:
        if candidate.code == unit:
            return candidate.name
    for group in groups.values():
        if group["unit"] == unit:
            return group["unit_name"]
    return unit


def process_academic_period(
    registry: Registry,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return modalities and the terms they produce for the requested year."""
    modalities = [
        {"code": m.code, "name": m.name, "periods": m.periods}
        for m in sorted(registry.modalities, key=lambda item: item.code)
    ]
    terms = [
        {
            "year": term.key.year,
            "modality": term.key.modality,
            "period": term.key.period,
            "events": list(term.events),
        }
        for term in sorted(
            registry.terms,
            key=lambda item: (item.key.year, item.key.modality, item.key.period),
        )
    ]
    return modalities, terms


def build_catalog_coverage(
    raw_dir: Path,
    registry: Registry,
    draw_outcomes: list[dict[str, Any]],
    unit_campuses: list[dict[str, Any]] | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the catalog coverage manifest.

    ``failed_plan_draws`` lists every plan whose draw was not fully read
    (download failure, image-only without OCR, partial text); the publisher
    publishes those plans as shells and never replaces their levels,
    courses or relations destructively.
    """
    cea_payload = _load_json(raw_dir / "cea" / "cea.json")
    cea_complete = bool(
        isinstance(cea_payload, dict) and cea_payload.get("complete", True)
        and isinstance(cea_payload.get("rows"), list)
    )
    failed_unit_listings: list[dict[str, Any]] = []
    if not cea_complete:
        failed_unit_listings.append(
            {"campus": "*", "error": "cea_listing_failed", "complete": False}
        )

    cortes_payload = _load_json(raw_dir / "cortes" / "cortes.json") or {}
    failed_study_listings: list[dict[str, Any]] = []
    units_by_campus: dict[str, set[str]] = {}
    for relation in unit_campuses or []:
        units_by_campus.setdefault(str(relation["campus"]), set()).add(
            str(relation["unit"])
        )
    for recinto, entry in (cortes_payload.get("per_recinto") or {}).items():
        if entry and entry.get("complete"):
            continue
        error = (entry or {}).get("error") or "cortes_listing_failed"
        for unit in sorted(units_by_campus.get(str(recinto), set())):
            failed_study_listings.append(
                {"campus": str(recinto), "unit": unit, "error": error, "complete": False}
            )

    failed_plan_draws: list[dict[str, Any]] = []
    for outcome in draw_outcomes:
        if outcome.get("complete"):
            continue
        campuses = outcome.get("campuses") or []
        failed_plan_draws.append(
            {
                "campus": campuses[0] if campuses else "",
                "unit": outcome.get("unit", ""),
                "externalPlanId": outcome.get("externalPlanId"),
                "error": outcome.get("error") or "plan_draw_not_fetched",
                "complete": False,
            }
        )

    incomplete_units = sorted({entry["unit"] for entry in failed_plan_draws if entry.get("unit")})
    complete = not (failed_unit_listings or failed_study_listings or failed_plan_draws)
    return {
        "complete": complete,
        "unit_campuses_complete": not failed_unit_listings,
        "study_plan_listings_complete": not failed_study_listings,
        "plan_draws_complete": not failed_plan_draws,
        "failed_unit_listings": failed_unit_listings,
        "failed_study_plan_listings": failed_study_listings,
        "failed_plan_draws": failed_plan_draws,
        "incomplete_units": incomplete_units,
        "incomplete_campuses": sorted(
            {entry["campus"] for entry in failed_unit_listings if entry.get("campus")}
        ),
        "diagnostics": diagnostics or {},
    }
