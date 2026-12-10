"""Stateless offering extraction from course offers and guide schedules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.domains.offering.models import OfferingDownloadReport
from src.domains.registry import Registry
from src.domains.registry import TermKey
from claustrum_publisher.text import group_code_as_int
from claustrum_publisher.text import integer_or_zero
from claustrum_publisher.text import is_placeholder_professor_name
from claustrum_publisher.text import normalize_classroom
from claustrum_publisher.text import normalize_group_type
from claustrum_publisher.text import normalize_text
from claustrum_publisher.text import weekday_from_name
from src.university import UNIVERSITY


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _weekly_hours_index(
    raw_dir: Path,
    year: int,
    registry: Registry,
) -> dict[tuple[str, str, TermKey], int]:
    """Index course-offer ``HORAS`` by (course, campus, term)."""
    campus_by_name = registry.campus_by_name()
    index: dict[tuple[str, str, TermKey], int] = {}
    offer_dir = raw_dir / "course_offer" / str(year)
    if not offer_dir.exists():
        return index

    for path in sorted(offer_dir.glob("*.json")):
        rows = _load_json(path)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            course = normalize_text(row.get("IDE_MATERIA"))
            campus = campus_by_name.get(normalize_text(row.get("DSC_SEDE")))
            modality = normalize_text(row.get("IDE_MODALIDAD"))
            period = str(row.get("IDE_PER_MOD", "")).strip()
            if not course or not campus or not modality or not period.isdigit():
                continue
            key = (
                course,
                campus,
                TermKey(year=year, modality=modality, period=int(period)),
            )
            index.setdefault(key, integer_or_zero(row.get("HORAS")))
    return index


def process_offerings(
    raw_dir: Path,
    registry: Registry,
    report: OfferingDownloadReport,
    catalog_courses: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    """Return ``(offerings, coverage, diagnostics)`` for the canonical snapshot."""
    year = report.year
    course_defaults = {
        str(course["code"]): course for course in catalog_courses if course.get("code")
    }
    weekly_hours = _weekly_hours_index(raw_dir, year, registry)

    offerings: dict[tuple[str, str, str, TermKey], dict[str, Any]] = {}
    diagnostics = {
        "schedule_files": 0,
        "rows": 0,
        "skipped_unknown_course": 0,
        "skipped_invalid_group": 0,
        "skipped_invalid_meeting": 0,
        "skipped_invalid_file": 0,
        "skipped_invalid_row": 0,
        "skipped_empty_course": 0,
        "skipped_invalid_filename": 0,
        "global_dirty": 0,
        "by_scope": {},
        "scopes": [],
    }
    by_scope: dict[tuple[str, str, TermKey], dict[str, int]] = {}

    def bump_scope_diag(
        campus_code: str, unit_code: str, term_key: TermKey, name: str
    ) -> None:
        entry = by_scope.setdefault(
            (campus_code, unit_code, term_key),
            {
                "skipped_unknown_course": 0,
                "skipped_invalid_group": 0,
                "skipped_invalid_meeting": 0,
                "skipped_invalid_file": 0,
                "skipped_invalid_row": 0,
                "skipped_empty_course": 0,
            },
        )
        entry[name] = entry.get(name, 0) + 1

    schedule_dir = raw_dir / "schedule_guia" / str(year)
    files = sorted(schedule_dir.glob("*.json")) if schedule_dir.exists() else []
    diagnostics["schedule_files"] = len(files)

    for path in files:
        parts = path.stem.split("_")
        if len(parts) != 5:
            diagnostics["skipped_invalid_filename"] += 1
            diagnostics["global_dirty"] = 1
            continue
        campus, unit, file_year, modality, period_text = parts
        if file_year != str(year) or not period_text.isdigit():
            diagnostics["skipped_invalid_filename"] += 1
            diagnostics["global_dirty"] = 1
            continue
        term = TermKey(
            year=year,
            modality=normalize_text(modality),
            period=int(period_text),
        )

        rows = _load_json(path)
        if not isinstance(rows, list):
            diagnostics["skipped_invalid_file"] += 1
            bump_scope_diag(campus, unit, term, "skipped_invalid_file")
            continue

        for row in rows:
            if not isinstance(row, dict):
                diagnostics["skipped_invalid_row"] += 1
                bump_scope_diag(campus, unit, term, "skipped_invalid_row")
                continue
            diagnostics["rows"] += 1

            course = normalize_text(row.get("IDE_MATERIA"))
            if not course:
                diagnostics["skipped_empty_course"] += 1
                bump_scope_diag(campus, unit, term, "skipped_empty_course")
                continue
            course_data = course_defaults.get(course)
            if course_data is None:
                diagnostics["skipped_unknown_course"] += 1
                bump_scope_diag(campus, unit, term, "skipped_unknown_course")
                continue

            try:
                group_code = group_code_as_int(row.get("IDE_GRUPO"))
            except ValueError:
                diagnostics["skipped_invalid_group"] += 1
                bump_scope_diag(campus, unit, term, "skipped_invalid_group")
                continue

            offering_key = (course, campus, unit, term)
            offering = offerings.get(offering_key)
            if offering is None:
                offering = {
                    "course": course,
                    "campus": campus,
                    "unit": unit,
                    "term": term.as_dict(),
                    "credits": integer_or_zero(
                        row.get("CAN_CREDITOS", course_data.get("defaultCredits", 0))
                    ),
                    "weeklyHours": weekly_hours.get(
                        (course, campus, term),
                        integer_or_zero(course_data.get("defaultWeeklyHours", 0)),
                    ),
                    "courseType": normalize_text(row.get("TIPO_MATERIA")),
                    "groups": [],
                }
                offerings[offering_key] = offering

            groups: dict[int, dict[str, Any]] = {
                int(group["code"]): group for group in offering["groups"]
            }
            group = groups.get(group_code)
            if group is None:
                group = {
                    "code": group_code,
                    "type": normalize_group_type(row.get("TIPO_GRUPO")),
                    "capacity": integer_or_zero(row.get("CAPACIDAD")),
                    "professors": [],
                    "meetings": [],
                }
                offering["groups"].append(group)
                groups[group_code] = group

            professor = normalize_text(row.get("NOM_PROFESOR"))
            if professor and not is_placeholder_professor_name(professor):
                if all(item["fullName"] != professor for item in group["professors"]):
                    group["professors"].append({"fullName": professor})

            weekday = weekday_from_name(row.get("NOM_DIA"))
            if weekday is None:
                diagnostics["skipped_invalid_meeting"] += 1
                bump_scope_diag(campus, unit, term, "skipped_invalid_meeting")
                continue
            starts_at = normalize_text(row.get("HINICIO"))
            ends_at = normalize_text(row.get("HFIN"))
            if not starts_at or not ends_at:
                diagnostics["skipped_invalid_meeting"] += 1
                bump_scope_diag(campus, unit, term, "skipped_invalid_meeting")
                continue
            meeting_key = (weekday, starts_at, ends_at)
            if any(
                (meeting["weekday"], meeting["startsAt"], meeting["endsAt"])
                == meeting_key
                for meeting in group["meetings"]
            ):
                continue
            group["meetings"].append(
                {
                    "weekday": weekday,
                    "startsAt": starts_at,
                    "endsAt": ends_at,
                    "classroom": normalize_classroom(row.get("AULA")),
                }
            )

    ordered_offerings = sorted(
        offerings.values(),
        key=lambda item: (
            item["term"]["year"],
            item["term"]["modality"],
            item["term"]["period"],
            item["campus"],
            item["unit"],
            item["course"],
        ),
    )
    for offering in ordered_offerings:
        offering["groups"].sort(key=lambda group: group["code"])
        for group in offering["groups"]:
            group["professors"].sort(key=lambda professor: professor["fullName"])
            group["meetings"].sort(
                key=lambda meeting: (
                    meeting["weekday"],
                    meeting["startsAt"],
                    meeting["endsAt"],
                )
            )

    coverage_by_key: dict[tuple[TermKey, str, str], bool] = {}
    for outcome in report.schedules:
        key = (outcome.term, outcome.campus, outcome.unit)
        coverage_by_key[key] = coverage_by_key.get(key, True) and outcome.complete
    coverage = [
        {
            "university": UNIVERSITY,
            "term": term.as_dict(),
            "campus": campus,
            "unit": unit,
            "complete": complete,
        }
        for (term, campus, unit), complete in sorted(
            coverage_by_key.items(),
            key=lambda item: (
                item[0][0].year,
                item[0][0].modality,
                item[0][0].period,
                item[0][1],
                item[0][2],
            ),
        )
    ]

    diagnostics["by_scope"] = {
        f"{UNIVERSITY}|{campus}|{unit}|{term.year}|{term.modality}|{term.period}": dict(counts)
        for (campus, unit, term), counts in sorted(
            by_scope.items(),
            key=lambda item: (item[0][0], item[0][1], item[0][2].year, item[0][2].modality, item[0][2].period),
        )
    }
    diagnostics["scopes"] = [
        {
            "university": UNIVERSITY,
            "campus": campus,
            "unit": unit,
            "term": term.as_dict(),
            **counts,
        }
        for (campus, unit, term), counts in sorted(
            by_scope.items(),
            key=lambda item: (item[0][0], item[0][1], item[0][2].year, item[0][2].modality, item[0][2].period),
        )
    ]

    return ordered_offerings, coverage, diagnostics
