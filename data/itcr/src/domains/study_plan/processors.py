"""Stateless study-plan extraction.

Turns the ``json_draw_angular`` source response into canonical plans, courses
and relations. The result carries business keys only: no database ids, no
``external_key`` and no merge with previous runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.domains.registry import Registry
from claustrum_publisher.text import normalize_academic_degree
from claustrum_publisher.text import normalize_text


def _load_complete_plans(raw_dir: Path) -> dict[str, dict[str, Any]]:
    path = raw_dir / "study_plan" / "json_draw_angular.json"
    if not path.exists():
        msg = f"Complete study plan data not found at {path}"
        raise FileNotFoundError(msg)
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def _optional_int(value: Any) -> int | None:
    text = str(value if value is not None else "").strip()
    if text.lstrip("-").isdigit():
        return int(text)
    return None


def _level_number(raw_label: Any, fallback: int) -> int:
    parsed = _optional_int(str(raw_label or "").split()[-1] if raw_label else "")
    return parsed if parsed is not None else fallback


def process_study_plan_complete(
    raw_dir: Path,
    registry: Registry,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(courses, plans)`` with plans nested by level and relation."""
    modality_by_code = {m.code: m.code for m in registry.modalities}
    modality_by_name = {normalize_text(m.name): m.code for m in registry.modalities}
    unit_codes = set(registry.unit_codes())

    courses: dict[str, dict[str, Any]] = {}
    plans: dict[tuple[str, str], dict[str, Any]] = {}
    extracted_plan_keys: set[tuple[str, str]] = set()

    def ensure_course(
        raw_code: Any,
        raw_name: Any = None,
        credits: int | None = None,
        weekly_hours: int | None = None,
    ) -> str | None:
        code = normalize_text(raw_code)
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
        plan: dict[str, Any],
        from_code: str,
        to_code: Any,
        relation_type: str,
    ) -> None:
        target = ensure_course(to_code)
        if not target or target == from_code:
            return
        relation = {"from": from_code, "to": target, "type": relation_type}
        known = {(r["from"], r["to"], r["type"]) for r in plan["relations"]}
        if (relation["from"], relation["to"], relation["type"]) not in known:
            plan["relations"].append(relation)

    for _key, combo in sorted(_load_complete_plans(raw_dir).items()):
        campus_code = normalize_text(combo.get("campus_code"))
        unit_code = normalize_text(combo.get("academic_unit_code"))
        if not campus_code or unit_code not in unit_codes:
            continue

        for raw_plan in combo.get("plans", []):
            if not isinstance(raw_plan, dict):
                continue
            external_plan_id_int = _optional_int(raw_plan.get("external_plan_id"))
            raw_external_id = raw_plan.get("external_plan_id")
            # externalPlanId is a string in the multi-university contract.
            external_plan_id = (
                str(raw_external_id).strip()
                if raw_external_id is not None and str(raw_external_id).strip()
                else None
            )
            complete_data = raw_plan.get("complete_data")
            if external_plan_id_int is None or external_plan_id is None or not complete_data:
                continue

            plan_key = (unit_code, external_plan_id)
            plan = plans.get(plan_key)
            if plan is None:
                modality_raw = normalize_text(raw_plan.get("modalidad"))
                plan = {
                    "unit": unit_code,
                    "externalPlanId": external_plan_id,
                    "name": normalize_text(raw_plan.get("name")) or external_plan_id,
                    "modality": modality_by_code.get(modality_raw)
                    or modality_by_name.get(modality_raw),
                    "academicDegree": normalize_academic_degree(
                        raw_plan.get("academic_degree")
                    ),
                    "firstLevel": _optional_int(raw_plan.get("first_level_number")) or 0,
                    "campuses": [],
                    "levels": [],
                    "relations": [],
                }
                plans[plan_key] = plan

            if campus_code and campus_code not in plan["campuses"]:
                plan["campuses"].append(campus_code)
            plan["campuses"].sort()

            if plan_key in extracted_plan_keys:
                continue
            extracted_plan_keys.add(plan_key)

            levels = complete_data.get("levels") or complete_data.get("niveles") or []
            for fallback_idx, level_info in enumerate(levels, start=1):
                if not isinstance(level_info, dict):
                    continue
                label = normalize_text(level_info.get("id") or f"NIVEL {fallback_idx}")
                number = _level_number(level_info.get("id"), fallback_idx)
                level = {"number": number, "label": label, "courses": []}
                sort_order = 0
                for course_info in level_info.get("courses", []):
                    if not isinstance(course_info, dict):
                        continue
                    credits = _optional_int(course_info.get("credits")) or 0
                    weekly_hours = _optional_int(course_info.get("hours")) or 0
                    course_code = ensure_course(
                        course_info.get("id_course"),
                        course_info.get("name"),
                        credits,
                        weekly_hours,
                    )
                    if course_code is None:
                        continue
                    level["courses"].append(
                        {
                            "code": course_code,
                            "credits": credits,
                            "weeklyHours": weekly_hours,
                            "sortOrder": sort_order,
                        }
                    )
                    sort_order += 10

                    for requirement in course_info.get("requirements", []):
                        add_relation(
                            plan,
                            course_code,
                            requirement.get("id"),
                            "PREREQUISITE",
                        )
                    for requirement in course_info.get("co_requirements", []):
                        add_relation(
                            plan,
                            course_code,
                            requirement.get("id"),
                            "COREQUISITE",
                        )
                    for equivalent in course_info.get("equivalent", []):
                        equivalent_code = equivalent.get("id")
                        if equivalent_code and not str(equivalent_code).lower().startswith(
                            "no hay"
                        ):
                            add_relation(
                                plan,
                                course_code,
                                equivalent_code,
                                "EQUIVALENT",
                            )
                level["courses"].sort(key=lambda item: (item["sortOrder"], item["code"]))
                plan["levels"].append(level)

    for plan in plans.values():
        plan["levels"].sort(key=lambda item: (item["number"], item["label"]))
        plan["relations"].sort(key=lambda item: (item["from"], item["type"], item["to"]))

    return (
        [courses[code] for code in sorted(courses)],
        [plans[key] for key in sorted(plans)],
    )
