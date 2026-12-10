"""UNED catalog extraction: courses (SIGOA + plans), plans, coverage.

Course universe = union of SIGOA asignaturas (every period of the year)
and plan courses. The canonical name comes from a plan when the plan
carries a real name (task rule); SIGOA names fill plan stubs. Credits
come from plans (SIGOA publishes none).

Plan modality (required by the publisher to create a plan) is inferred
from SIGOA evidence: majority of the plan's courses offered in
cuatrimestral vs semestral terms of the requested year; ties and missing
evidence default to ``C`` (cuatrimestre) and are counted in diagnostics.

Every plan is associated to all registry campuses: UNED careers are
national (distance education matrícula is not restricted to the sede
where a career page is published), and no source restricts plans by sede.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_text

from src.domains.registry import Registry
from src.domains.study_plan.flexible_sources import FLEXIBLE_PLAN_CODES, OFFICIAL_URL
from src.domains.study_plan.processors import process_study_plans
from src.infra.uned_api.endpoints.sigoa import load_sigoa_rows


def process_academic_period(
    registry: Registry,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return modalities and the terms they produce for the requested year."""
    modalities = [
        {
            "code": modality.code,
            "name": modality.name,
            "periods": modality.periods,
        }
        for modality in sorted(registry.modalities, key=lambda item: item.code)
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


def _sigoa_course_names(
    rows_by_term: dict[tuple[str, int], list[dict[str, str]]],
) -> dict[str, str]:
    names: dict[str, str] = {}
    for rows in rows_by_term.values():
        for row in rows:
            code = (row.get("codigo") or "").strip()
            if code and code not in names:
                names[code] = row.get("nombre") or ""
    return names


def _infer_plan_modality(
    plan: dict[str, Any],
    course_modalities: dict[str, set[str]],
    diagnostics: dict[str, Any],
) -> str:
    cuat = 0
    sem = 0
    codes = {course["code"] for level in plan["levels"] for course in level["courses"]}
    for code in codes:
        modalities = course_modalities.get(code) or set()
        if "C" in modalities:
            cuat += 1
        if "S" in modalities:
            sem += 1
    if cuat == 0 and sem == 0:
        diagnostics["modality_defaulted_no_evidence"] += 1
        return "C"
    if cuat == sem:
        diagnostics["modality_defaulted_tie"] += 1
        return "C"
    return "C" if cuat > sem else "S"


def process_catalog(
    registry: Registry,
    raw_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Return ``(courses, plans, unit_campuses, diagnostics)``."""
    rows_by_term = load_sigoa_rows(raw_dir)
    sigoa_names = _sigoa_course_names(rows_by_term)
    course_modalities: dict[str, set[str]] = {}
    for (modality, _period), rows in rows_by_term.items():
        for row in rows:
            code = (row.get("codigo") or "").strip()
            if code:
                course_modalities.setdefault(code, set()).add(modality)

    plan_courses, plans, plan_diagnostics = process_study_plans(raw_dir, registry)

    diagnostics: dict[str, Any] = {
        "sigoa_courses": len(sigoa_names),
        "plan_courses": len(plan_courses),
        "modality_defaulted_no_evidence": 0,
        "modality_defaulted_tie": 0,
        "plan_diagnostics": plan_diagnostics,
        "names_from_sigoa_stub_fill": 0,
    }
    merged: dict[str, dict[str, Any]] = {}
    for course in plan_courses:
        merged[course["code"]] = dict(course)
    for code, name in sigoa_names.items():
        existing = merged.get(code)
        if existing is None:
            merged[code] = {
                "code": code,
                "name": normalize_text(name) or code,
                "defaultCredits": 0,
                "defaultWeeklyHours": 0,
            }
        elif existing.get("name") in (None, "", code):
            merged[code] = {
                **existing,
                "name": normalize_text(name) or code,
            }
            diagnostics["names_from_sigoa_stub_fill"] += 1
    courses = [merged[code] for code in sorted(merged)]

    for plan in plans:
        # Preset modalities (flexible-plan source) are authoritative.
        if not plan.get("modality"):
            plan["modality"] = _infer_plan_modality(
                plan, course_modalities, diagnostics
            )
        plan["campuses"] = sorted(registry.campus_codes())

    unit_campuses = [
        {"unit": unit.code, "unitName": unit.name, "campus": campus}
        for unit in sorted(registry.units, key=lambda item: item.code)
        for campus in sorted(unit.campuses)
    ]
    return courses, plans, unit_campuses, diagnostics


def build_catalog_coverage(
    raw_dir: Path,
    registry: Registry,
    plan_diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the catalog coverage manifest for the publisher guardrails.

    A plan whose HTML/PDF draw produced no plan is recorded as a failed
    draw; duplicate plan keys and school seed failures are gaps. When the
    manifest is incomplete the publisher falls back to additive-union
    campus PUTs and never replaces plan children blindly.
    """
    manifest_path = raw_dir / "planes" / "planes_manifest.json"
    failed_draws: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    flexible_plans: list[dict[str, Any]] = []
    if plan_diagnostics:
        for entry in plan_diagnostics.get("failed_plan_draws", []) or []:
            if str(entry.get("career_code", "")) in FLEXIBLE_PLAN_CODES:
                continue
            failed_draws.append(
                {
                    "unit": entry.get("unit", ""),
                    "externalPlanId": entry.get("externalPlanId"),
                    "error": entry.get("error", "plan_draw_not_fetched"),
                    "complete": False,
                }
            )
        for entry in plan_diagnostics.get("duplicate_plan_keys", []) or []:
            gaps.append({"kind": "duplicate_plan_key", **entry})
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for entry in manifest:
            status = str(entry.get("status", ""))
            if status.startswith("seed_"):
                gaps.append(
                    {
                        "kind": "study_plan_listing",
                        "unit": entry.get("school", ""),
                        "url": entry.get("url", ""),
                        "error": status,
                    }
                )
            elif (
                status in ("captcha", "error")
                and entry.get("url")
                and str(entry.get("career_code", "")) not in FLEXIBLE_PLAN_CODES
            ):
                failed_draws.append(
                    {
                        "unit": entry.get("school", ""),
                        "externalPlanId": None,
                        "career_code": entry.get("career_code", ""),
                        "error": f"{status}:{entry.get('url', '')}",
                        "complete": False,
                    }
                )
            if str(entry.get("career_code", "")) in FLEXIBLE_PLAN_CODES:
                flexible_plans.append(
                    {
                        "career_code": entry.get("career_code", ""),
                        "externalPlanId": entry.get("career_code", ""),
                        "sourceRoute": "flexible-plan",
                        "sourceUrl": OFFICIAL_URL,
                        "attempt_status": status,
                    }
                )
                warnings.append(
                    {
                        "kind": "flexible_elective_block",
                        "unit": entry.get("school", ""),
                        "career_code": entry.get("career_code", ""),
                        "detail": (
                            "Official plan is free-choice: Humanidades "
                            "levels carry the concrete module courses; the "
                            "elective remainder is intentionally empty."
                        ),
                    }
                )
            edition_year = entry.get("edition_year")
            if (
                status == "ok"
                and entry.get("kind") == "pdf"
                and isinstance(edition_year, int)
                and edition_year <= 2022
            ):
                warnings.append(
                    {
                        "kind": "stale_ficha_edition",
                        "unit": entry.get("school", ""),
                        "career_code": entry.get("career_code", ""),
                        "url": entry.get("url", ""),
                        "edition_year": edition_year,
                    }
                )
    complete = not failed_draws and not gaps
    return {
        "complete": complete,
        "unit_campuses_complete": True,
        "study_plan_listings_complete": not gaps,
        "plan_draws_complete": not failed_draws,
        "failed_plan_draws": failed_draws,
        "gaps": gaps,
        "warnings": warnings,
        "flexible_plans": flexible_plans,
    }
