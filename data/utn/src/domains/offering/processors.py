"""Stateless offering extraction from the parsed UTN schedule guide.

Rows come from the guide PDFs parsed during download
(``raw/guia_rows/<CAMPUS>.json``). The guide carries no career per row: the
academic unit is resolved from the study plans (exact course code first,
then its prefix), restricted to units taught at the row's campus, with a
deterministic tie-break for transversal courses. Courses present in the
guide but absent from every plan are kept as guide-only courses (credits 0)
so no published group is lost; they are reported in the diagnostics.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from claustrum_publisher.text import group_code_as_int
from claustrum_publisher.text import integer_or_zero
from claustrum_publisher.text import is_placeholder_professor_name
from claustrum_publisher.text import normalize_classroom
from claustrum_publisher.text import normalize_group_type
from claustrum_publisher.text import normalize_text

from src.domains.offering.guia_parser import parse_schedule
from src.domains.offering.models import GuiaDownloadReport
from src.domains.registry import MODALITY_CODE
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.university import UNIVERSITY


def course_prefix(code: str) -> str:
    """``ISW-1022`` -> ``ISW``; ``IDCAD01`` -> ``IDCAD``; ``ISWEL-I`` -> ``ISWEL``."""
    text = normalize_text(code)
    head = text.split("-", 1)[0]
    return re.sub(r"\d+$", "", head) or head


def build_unit_indexes(
    plans: list[dict[str, Any]],
) -> tuple[dict[str, list[tuple[str, frozenset[str]]]], dict[str, dict[str, set[str]]]]:
    """Exact-code and prefix indexes: code -> [(unit, campuses)], prefix -> unit -> campuses."""
    exact: dict[str, list[tuple[str, frozenset[str]]]] = {}
    prefix: dict[str, dict[str, set[str]]] = {}
    for plan in plans:
        unit = normalize_text(plan.get("unit", ""))
        if not unit:
            continue
        campuses = frozenset(
            normalize_text(campus) for campus in (plan.get("campuses") or [])
        )
        codes: set[str] = set()
        for level in plan.get("levels", []) or []:
            for level_course in level.get("courses", []) or []:
                code = normalize_text(level_course.get("code", ""))
                if code:
                    codes.add(code)
        for code in codes:
            exact.setdefault(code, []).append((unit, campuses))
            prefix.setdefault(course_prefix(code), {}).setdefault(unit, set()).update(
                campuses
            )
    return exact, prefix


def _resolve_from_candidates(
    candidates: set[str], prefix: str
) -> tuple[str | None, bool]:
    """Deterministic pick; returns (unit, ambiguous)."""
    if not candidates:
        return None, False
    if len(candidates) == 1:
        return next(iter(candidates)), False
    if prefix in candidates:
        return prefix, True
    return sorted(candidates)[0], True


def resolve_unit(
    code: str,
    campus: str,
    exact: dict[str, list[tuple[str, frozenset[str]]]],
    prefix_index: dict[str, dict[str, set[str]]],
) -> tuple[str | None, str]:
    """Resolve ``(unit, how)`` for a guide course at a campus.

    ``how`` is ``exact``, ``exact_ambiguous``, ``prefix``,
    ``prefix_ambiguous``, the ``*_campus_mismatch`` variants when the code
    only exists in plans of other campuses (e.g. DG rows at CENTRAL), or
    ``unknown`` when no plan contains the code or its prefix.
    """
    prefix = course_prefix(code)
    exact_all = {unit for unit, _campuses in exact.get(code, [])}
    exact_units = {
        unit for unit, campuses in exact.get(code, []) if not campuses or campus in campuses
    }
    if exact_units:
        unit, ambiguous = _resolve_from_candidates(exact_units, prefix)
        return unit, "exact_ambiguous" if ambiguous else "exact"
    if exact_all:
        unit, ambiguous = _resolve_from_candidates(exact_all, prefix)
        suffix = "_ambiguous" if ambiguous else ""
        return unit, f"exact_campus_mismatch{suffix}"
    by_unit = prefix_index.get(prefix, {})
    prefix_units = {
        unit for unit, campuses in by_unit.items() if not campuses or campus in campuses
    }
    if prefix_units:
        unit, ambiguous = _resolve_from_candidates(prefix_units, prefix)
        return unit, "prefix_ambiguous" if ambiguous else "prefix"
    if by_unit:
        unit, ambiguous = _resolve_from_candidates(set(by_unit), prefix)
        suffix = "_ambiguous" if ambiguous else ""
        return unit, f"prefix_campus_mismatch{suffix}"
    return None, "unknown"


def _load_rows(raw_dir: Path, campus: str) -> list[dict[str, Any]]:
    path = raw_dir / "guia_rows" / f"{campus}.json"
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("rows") if isinstance(payload, dict) else payload
    return rows if isinstance(rows, list) else []


def process_offerings(
    raw_dir: Path,
    registry: Registry,
    report: GuiaDownloadReport,
    catalog_courses: list[dict[str, Any]],
    plans: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Return ``(offerings, coverage, diagnostics)`` for the snapshot."""
    diagnostics: dict[str, Any] = {
        "rows": 0,
        "guia_files": 0,
        "skipped_unknown_course": 0,
        "skipped_invalid_group": 0,
        "skipped_invalid_meeting": 0,
        "skipped_invalid_row": 0,
        "skipped_empty_course": 0,
        "ambiguous_unit": 0,
        "prefix_unit_fallback": 0,
        "campus_mismatch_unit": 0,
        "guia_only_courses": [],
        "wrong_period": None,
        "global_dirty": 0,
        "by_scope": {},
        "scopes": [],
    }
    by_scope: dict[tuple[str, str, TermKey], dict[str, int]] = {}

    def bump(campus: str, unit: str, term: TermKey, name: str) -> None:
        entry = by_scope.setdefault(
            (campus, unit, term),
            {
                "skipped_unknown_course": 0,
                "skipped_invalid_group": 0,
                "skipped_invalid_meeting": 0,
                "skipped_invalid_row": 0,
                "skipped_empty_course": 0,
                "ambiguous_unit": 0,
                "campus_mismatch_unit": 0,
            },
        )
        entry[name] = entry.get(name, 0) + 1

    def coverage_entries(
        term: TermKey, complete_by_campus: dict[str, bool], reason: str | None = None
    ) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for campus in registry.campuses:
            complete = complete_by_campus.get(campus.code, False)
            for unit in campus.units:
                entry: dict[str, Any] = {
                    "university": UNIVERSITY,
                    "term": term.as_dict(),
                    "campus": campus.code,
                    "unit": unit,
                    "complete": complete,
                }
                if reason:
                    entry["reason"] = reason
                entries.append(entry)
        entries.sort(
            key=lambda item: (
                item["term"]["year"],
                item["term"]["modality"],
                item["term"]["period"],
                item["campus"],
                item["unit"],
            )
        )
        return entries

    # Wrong period: never publish groups from another year than requested.
    if not report.matches_requested or report.guia_period is None:
        diagnostics["wrong_period"] = {
            "requestedYear": registry.year,
            "guiaYear": report.guia_year,
            "guiaPeriod": report.guia_period,
        }
        diagnostics["global_dirty"] = 1
        coverage: list[dict[str, Any]] = []
        for period in sorted({term.key.period for term in registry.terms}):
            coverage.extend(
                coverage_entries(
                    TermKey(year=registry.year, modality=MODALITY_CODE, period=period),
                    {},
                    reason="wrong_period",
                )
            )
        if report.guia_year is not None and report.guia_period is not None:
            coverage.extend(
                coverage_entries(
                    TermKey(
                        year=report.guia_year,
                        modality=MODALITY_CODE,
                        period=report.guia_period,
                    ),
                    {},
                    reason="wrong_period",
                )
            )
        coverage.sort(
            key=lambda item: (
                item["term"]["year"],
                item["term"]["period"],
                item["campus"],
                item["unit"],
            )
        )
        diagnostics["guia_files"] = sum(
            1 for outcome in report.outcomes if outcome.complete
        )
        return [], coverage, diagnostics

    term = TermKey(
        year=report.guia_year if report.guia_year is not None else registry.year,
        modality=MODALITY_CODE,
        period=report.guia_period,
    )
    course_defaults: dict[str, dict[str, Any]] = {
        str(course["code"]): course
        for course in catalog_courses
        if isinstance(course, dict) and course.get("code")
    }
    exact_index, prefix_index = build_unit_indexes(plans)
    guia_only: dict[str, dict[str, Any]] = {}
    offerings: dict[tuple[str, str, str, TermKey], dict[str, Any]] = {}

    for campus in registry.campuses:
        outcome = report.outcome_for(campus.code)
        if outcome is None or not outcome.complete:
            continue
        diagnostics["guia_files"] += 1
        rows = _load_rows(raw_dir, campus.code)
        for row in rows:
            if not isinstance(row, dict):
                diagnostics["skipped_invalid_row"] += 1
                continue
            diagnostics["rows"] += 1
            code = normalize_text(row.get("codigo", ""))
            if row.get("parse_error") or not code:
                diagnostics["skipped_empty_course"] += 1
                bump(campus.code, "", term, "skipped_empty_course")
                continue
            unit, how = resolve_unit(code, campus.code, exact_index, prefix_index)
            if unit is None:
                diagnostics["skipped_unknown_course"] += 1
                bump(campus.code, "", term, "skipped_unknown_course")
                continue
            if "ambiguous" in how:
                diagnostics["ambiguous_unit"] += 1
                bump(campus.code, unit, term, "ambiguous_unit")
            if how.startswith("prefix"):
                diagnostics["prefix_unit_fallback"] += 1
            if "campus_mismatch" in how:
                diagnostics["campus_mismatch_unit"] += 1
            course_data = course_defaults.get(code)
            if course_data is None:
                course_data = {
                    "code": code,
                    "name": normalize_text(row.get("materia", "")) or code,
                    "defaultCredits": 0,
                    "defaultWeeklyHours": 0,
                }
                course_defaults[code] = course_data
                guia_only[code] = course_data
            try:
                group_code = group_code_as_int(row.get("grupo", ""))
            except ValueError:
                diagnostics["skipped_invalid_group"] += 1
                bump(campus.code, unit, term, "skipped_invalid_group")
                continue
            offering_key = (code, campus.code, unit, term)
            offering = offerings.get(offering_key)
            if offering is None:
                offering: dict[str, Any] = {
                    "course": code,
                    "campus": campus.code,
                    "unit": unit,
                    "term": term.as_dict(),
                    "credits": integer_or_zero(course_data.get("defaultCredits", 0)),
                    "weeklyHours": integer_or_zero(
                        course_data.get("defaultWeeklyHours", 0)
                    ),
                    "courseType": "",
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
                    "type": normalize_group_type(row.get("tipo", "")),
                    "capacity": integer_or_zero(row.get("cupo", 0)),
                    "professors": [],
                    "meetings": [],
                }
                offering["groups"].append(group)
                groups[group_code] = group
            professor = normalize_text(row.get("profesor", ""))
            if professor and not is_placeholder_professor_name(professor):
                if all(item["fullName"] != professor for item in group["professors"]):
                    group["professors"].append({"fullName": professor})
            sessions, invalid = parse_schedule(str(row.get("horario_raw", "") or ""))
            if not str(row.get("horario_raw", "") or "").strip():
                invalid += 1
            for _ in range(invalid):
                diagnostics["skipped_invalid_meeting"] += 1
                bump(campus.code, unit, term, "skipped_invalid_meeting")
            classroom = normalize_classroom(row.get("aula", ""))
            for session in sessions:
                meeting = {
                    "weekday": session["weekday"],
                    "startsAt": session["startsAt"],
                    "endsAt": session["endsAt"],
                    "classroom": classroom,
                }
                if meeting not in group["meetings"]:
                    group["meetings"].append(meeting)

    ordered = sorted(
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
    for offering in ordered:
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

    complete_by_campus: dict[str, bool] = {}
    for campus in registry.campuses:
        outcome = report.outcome_for(campus.code)
        complete_by_campus[campus.code] = outcome is not None and outcome.complete
    if (
        diagnostics["skipped_unknown_course"]
        or diagnostics["skipped_empty_course"]
        or diagnostics["skipped_invalid_row"]
    ):
        # Rows without a resolvable unit cannot be pinned to one scope.
        diagnostics["global_dirty"] = 1
    coverage = coverage_entries(term, complete_by_campus)
    diagnostics["guia_only_courses"] = [
        guia_only[code] for code in sorted(guia_only)
    ]
    diagnostics["by_scope"] = {
        f"{UNIVERSITY}|{campus}|{unit}|{scope_term.year}|{scope_term.modality}|{scope_term.period}": dict(counts)
        for (campus, unit, scope_term), counts in sorted(
            by_scope.items(),
            key=lambda item: (
                item[0][0],
                item[0][1],
                item[0][2].year,
                item[0][2].modality,
                item[0][2].period,
            ),
        )
    }
    diagnostics["scopes"] = [
        {
            "university": UNIVERSITY,
            "campus": campus,
            "unit": unit,
            "term": scope_term.as_dict(),
            **counts,
        }
        for (campus, unit, scope_term), counts in sorted(
            by_scope.items(),
            key=lambda item: (
                item[0][0],
                item[0][1],
                item[0][2].year,
                item[0][2].modality,
                item[0][2].period,
            ),
        )
    ]
    return ordered, coverage, diagnostics
