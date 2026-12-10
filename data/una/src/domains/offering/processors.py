"""Stateless offering extraction from Banner 9 section enumeration.

Sections come from the per-(term, subject) searchResults files of this run.
Professors are read from the section-level ``faculty[]`` (``"APELLIDOS,
NOMBRES"`` reordered to ``"NOMBRES APELLIDOS"``); meetings come from
``meetingsFaculty[].meetingTime``. Capacity is left at the shared publisher
default (0) unless the optional Banner 8 CRN detail pass supplied the real
capacity; ``seatsAvailable`` is never used as capacity.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from claustrum_publisher.text import group_code_as_int
from claustrum_publisher.text import is_placeholder_professor_name
from claustrum_publisher.text import normalize_classroom
from claustrum_publisher.text import normalize_text

from src.domains.offering.models import OfferingDownloadReport
from src.domains.registry import KNOWN_CAMPUS_CODES
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.registry import fold_text
from src.domains.registry import resolve_campus_code
from src.university import UNIVERSITY

_WEEKDAY_FLAGS: tuple[tuple[str, int], ...] = (
    ("monday", 1),
    ("tuesday", 2),
    ("wednesday", 3),
    ("thursday", 4),
    ("friday", 5),
    ("saturday", 6),
    ("sunday", 7),
)
_HHMM_RE = re.compile(r"^(\d{1,2})(\d{2})$")
_LEADING_CODE_RE = re.compile(r"^(.*?)\s*-\s*[A-Z]{2,4}$")


def hhmm_to_hh_mm(value: Any) -> str | None:
    """Convert a Banner ``HHMM`` time to ``HH:MM`` (``1300`` -> ``13:00``)."""
    text = str(value or "").strip()
    match = _HHMM_RE.match(text)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def reorder_professor_name(display_name: Any) -> str:
    """Reorder ``"APELLIDOS, NOMBRES"`` to ``"NOMBRES APELLIDOS"`` (upper)."""
    text = normalize_text(html.unescape(str(display_name or "")))
    if "," not in text:
        return text
    apellidos, _, nombres = text.partition(",")
    reordered = f"{nombres.strip()} {apellidos.strip()}".strip()
    return re.sub(r"\s+", " ", reordered)


def classroom_from_meeting(meeting_time: dict[str, Any]) -> str | None:
    """``BUILDING-ROOM`` when a room exists, else building, else ``None``."""
    building = re.sub(r"\s+", "", str(meeting_time.get("building") or "").strip())
    room = str(meeting_time.get("room") or "").strip()
    if building and room:
        return normalize_classroom(f"{building}-{room}")
    if building:
        return normalize_classroom(building)
    return None


def parse_meeting_time(
    meeting_time: dict[str, Any],
) -> tuple[list[dict[str, Any]], int]:
    """Expand one Banner meetingTime into weekday meetings.

    Returns ``(meetings, invalid_count)``; an entry with no weekday flag or
    with unparsable begin/end times counts as one invalid meeting.
    """
    starts_at = hhmm_to_hh_mm(meeting_time.get("beginTime"))
    ends_at = hhmm_to_hh_mm(meeting_time.get("endTime"))
    active = [weekday for flag, weekday in _WEEKDAY_FLAGS if meeting_time.get(flag)]
    if not active or starts_at is None or ends_at is None:
        return [], 1
    classroom = classroom_from_meeting(meeting_time)
    return (
        [
            {
                "weekday": weekday,
                "startsAt": starts_at,
                "endsAt": ends_at,
                "classroom": classroom,
            }
            for weekday in active
        ],
        0,
    )


def section_professors(section: dict[str, Any]) -> list[dict[str, Any]]:
    """Professors from the section-level ``faculty[]`` (never meeting level)."""
    names: list[str] = []
    for entry in section.get("faculty") or []:
        if not isinstance(entry, dict):
            continue
        display = entry.get("displayName")
        if display is None and entry.get("fullName"):
            display = entry["fullName"]
        name = reorder_professor_name(display)
        if not name or is_placeholder_professor_name(name):
            continue
        if name not in names:
            names.append(name)
    return [{"fullName": name} for name in sorted(names)]


def resolve_section_campus(section: dict[str, Any]) -> str | None:
    """Campus by meeting campus code, falling back to campusDescription."""
    for meeting_faculty in section.get("meetingsFaculty") or []:
        if not isinstance(meeting_faculty, dict):
            continue
        meeting_time = meeting_faculty.get("meetingTime") or {}
        code = str(meeting_time.get("campus") or "").strip().upper()
        if code in KNOWN_CAMPUS_CODES:
            return code
    return resolve_campus_code(section.get("campusDescription") or section.get("campus"))


def _clean_description(value: Any) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _subject_description_base(description: str) -> str:
    """``"Informática -EIF"`` -> folded ``"INFORMATICA"``."""
    base = _clean_description(description)
    match = _LEADING_CODE_RE.match(base)
    if match:
        base = match.group(1)
    return fold_text(base)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def process_offerings(
    raw_dir: Path,
    registry: Registry,
    report: OfferingDownloadReport,
    catalog_courses: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    crn_capacities: dict[tuple[str, str], int | None] | None = None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Return ``(offerings, coverage, diagnostics, extra_courses, unit_campuses)``.

    ``extra_courses`` are offering-only courses (not in any DSpace plan)
    discovered in Banner 9; the pipeline merges them into the snapshot
    catalog. ``unit_campuses`` carries relations for fallback-derived
    units (subject-code units), which do not exist in the WP taxonomy.
    """
    crn_capacities = crn_capacities or report.crn_capacities
    course_defaults = {
        str(course["code"]): course
        for course in catalog_courses
        if course.get("code")
    }

    course_units: dict[str, set[str]] = {}
    for plan in plans:
        unit = str(plan.get("unit") or "")
        if not unit:
            continue
        for level in plan.get("levels", []) or []:
            for level_course in level.get("courses", []) or []:
                code = str(level_course.get("code") or "")
                if code:
                    course_units.setdefault(code, set()).add(unit)

    unit_by_folded_name: dict[str, str] = {}
    for unit in registry.units:
        folded_name = fold_text(unit.name)
        for prefix in ("ESCUELA DE ", "FACULTAD DE ", "CENTRO DE ", "INSTITUTO DE "):
            if folded_name.startswith(prefix):
                folded_name = folded_name[len(prefix) :]
                break
        unit_by_folded_name.setdefault(folded_name, unit.code)
        unit_by_folded_name.setdefault(fold_text(unit.name), unit.code)
    known_unit_codes = {unit.code for unit in registry.units}

    subject_descriptions: dict[tuple[str, str], str] = {}
    subjects_dir = raw_dir / "banner9"
    if subjects_dir.exists():
        for path in sorted(subjects_dir.glob("subjects_*.json")):
            term_code = path.stem.removeprefix("subjects_")
            payload = _load_json(path)
            if isinstance(payload, list):
                for item in payload:
                    if isinstance(item, dict) and item.get("code"):
                        subject_descriptions[(term_code, str(item["code"]))] = str(
                            item.get("description") or ""
                        )

    derived_units: dict[str, str] = {}
    derived_relations: list[dict[str, Any]] = []
    derived_relation_keys: set[tuple[str, str]] = set()

    def derive_unit(subject: str, description: str, campus: str) -> str:
        code = normalize_text(subject) or subject
        if code not in derived_units:
            name = normalize_text(_subject_description_base(description)) or code
            derived_units[code] = name
        key = (code, campus)
        if campus and key not in derived_relation_keys:
            derived_relation_keys.add(key)
            derived_relations.append(
                {"unit": code, "unitName": derived_units[code], "campus": campus}
            )
        return code

    def resolve_unit(
        course: str, subject: str, description: str, campus: str
    ) -> str:
        base = _subject_description_base(description)
        candidates: set[str] = set()
        for candidate_code in (course, re.sub(r"[A-Z]$", "", course)):
            candidates.update(course_units.get(candidate_code, set()))
        candidates = {code for code in candidates if code in known_unit_codes}
        if len(candidates) == 1:
            return next(iter(candidates))
        if candidates:
            by_name = unit_by_folded_name.get(base)
            if by_name in candidates:
                return by_name
            counts: dict[str, int] = {}
            for plan in plans:
                if str(plan.get("unit") or "") in candidates:
                    counts[str(plan["unit"])] = counts.get(str(plan["unit"]), 0) + 1
            return sorted(candidates, key=lambda c: (-counts.get(c, 0), c))[0]
        by_name = unit_by_folded_name.get(base)
        if by_name:
            return by_name
        return derive_unit(subject, description, campus)

    failed_outcomes = report.failed_subjects()
    poisoned_terms = {outcome.term for outcome in failed_outcomes}

    offerings: dict[tuple[str, str, str, TermKey], dict[str, Any]] = {}
    diagnostics: dict[str, Any] = {
        "section_files": 0,
        "sections": 0,
        "skipped_invalid_group": 0,
        "skipped_invalid_meeting": 0,
        "skipped_unmapped_campus": 0,
        "skipped_empty_course": 0,
        "offering_only_courses": 0,
        "global_dirty": 0,
        "failed_subjects": [
            {
                "term": outcome.term_code,
                "subject": outcome.subject,
                "error": outcome.error,
            }
            for outcome in failed_outcomes
        ],
        "by_scope": {},
        "scopes": [],
    }
    by_scope: dict[tuple[str, str, TermKey], dict[str, int]] = {}

    def bump_scope(campus: str, unit: str, term: TermKey, name: str) -> None:
        entry = by_scope.setdefault(
            (campus, unit, term),
            {"skipped_invalid_group": 0, "skipped_invalid_meeting": 0},
        )
        entry[name] = entry.get(name, 0) + 1

    extra_courses: dict[str, dict[str, Any]] = {}
    code_to_term = {code: key for key, code in registry.banner_terms.items()}
    sections_dir = raw_dir / "banner9" / "sections"
    files = sorted(sections_dir.glob("*.json")) if sections_dir.exists() else []
    diagnostics["section_files"] = len(files)

    for path in files:
        payload = _load_json(path)
        if not isinstance(payload, dict):
            continue
        term_code = str(payload.get("term") or path.stem.split("_", 1)[0])
        term = code_to_term.get(term_code)
        if term is None:
            continue
        for section in payload.get("sections", []) or []:
            if not isinstance(section, dict):
                continue
            diagnostics["sections"] += 1
            subject = str(section.get("subject") or payload.get("subject") or "")
            course_number = str(section.get("courseNumber") or "").strip()
            course = f"{subject}{course_number}" if subject and course_number else ""
            if not course:
                diagnostics["skipped_empty_course"] += 1
                continue
            campus = resolve_section_campus(section)
            if campus is None:
                diagnostics["skipped_unmapped_campus"] += 1
                continue
            description = str(
                section.get("subjectDescription")
                or subject_descriptions.get((term_code, subject))
                or ""
            )
            unit = resolve_unit(course, subject, description, campus)
            try:
                group_code = group_code_as_int(section.get("sequenceNumber"))
            except (ValueError, TypeError):
                diagnostics["skipped_invalid_group"] += 1
                bump_scope(campus, unit, term, "skipped_invalid_group")
                continue

            course_data = course_defaults.get(course)
            if course_data is None:
                credit_low = section.get("creditHourLow")
                extra_courses.setdefault(
                    course,
                    {
                        "code": course,
                        "name": normalize_text(
                            _clean_description(section.get("courseTitle"))
                        )
                        or course,
                        "defaultCredits": int(credit_low)
                        if isinstance(credit_low, (int, float))
                        else 0,
                        "defaultWeeklyHours": 0,
                    },
                )
                course_data = extra_courses[course]
            credit_low = section.get("creditHourLow")
            credits_value = course_data.get("defaultCredits", 0)
            if not credits_value and isinstance(credit_low, (int, float)):
                credits_value = int(credit_low)

            offering_key = (course, campus, unit, term)
            offering = offerings.get(offering_key)
            if offering is None:
                offering = {
                    "course": course,
                    "campus": campus,
                    "unit": unit,
                    "term": term.as_dict(),
                    "credits": int(credits_value or 0),
                    "weeklyHours": int(course_data.get("defaultWeeklyHours", 0) or 0),
                    "courseType": normalize_text(
                        _clean_description(section.get("scheduleTypeDescription"))
                    )
                    or "REGULAR",
                    "groups": [],
                }
                offerings[offering_key] = offering

            crn = str(section.get("courseReferenceNumber") or "")
            capacity = crn_capacities.get((term_code, crn)) if crn else None
            group = {
                "code": group_code,
                "type": normalize_text(
                    _clean_description(section.get("scheduleTypeDescription"))
                )
                or "REGULAR",
                "capacity": int(capacity) if capacity is not None else 0,
                "professors": section_professors(section),
                "meetings": [],
            }
            seen_meetings: set[tuple[int, str, str, Any]] = set()
            for meeting_faculty in section.get("meetingsFaculty") or []:
                if not isinstance(meeting_faculty, dict):
                    continue
                meeting_time = meeting_faculty.get("meetingTime") or {}
                if not isinstance(meeting_time, dict) or not meeting_time:
                    continue
                meetings, invalid = parse_meeting_time(meeting_time)
                if invalid:
                    diagnostics["skipped_invalid_meeting"] += 1
                    bump_scope(campus, unit, term, "skipped_invalid_meeting")
                for meeting in meetings:
                    key = (
                        meeting["weekday"],
                        meeting["startsAt"],
                        meeting["endsAt"],
                        meeting["classroom"],
                    )
                    if key in seen_meetings:
                        continue
                    seen_meetings.add(key)
                    group["meetings"].append(meeting)
            if any(existing["code"] == group_code for existing in offering["groups"]):
                diagnostics["skipped_invalid_group"] += 1
                bump_scope(campus, unit, term, "skipped_invalid_group")
                continue
            offering["groups"].append(group)

    diagnostics["offering_only_courses"] = len(extra_courses)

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

    observed_scopes: set[tuple[str, str, TermKey]] = {
        (offering["campus"], offering["unit"], _term_from_dict(offering["term"]))
        for offering in ordered_offerings
    }
    for campus, unit, term in observed_scopes:
        by_scope.setdefault(
            (campus, unit, term),
            {"skipped_invalid_group": 0, "skipped_invalid_meeting": 0},
        )
    coverage = [
        {
            "university": UNIVERSITY,
            "term": term.as_dict(),
            "campus": campus,
            "unit": unit,
            "complete": term not in poisoned_terms,
        }
        for campus, unit, term in sorted(
            observed_scopes,
            key=lambda s: (s[2].year, s[2].modality, s[2].period, s[0], s[1]),
        )
    ]

    diagnostics["by_scope"] = {
        f"{UNIVERSITY}|{campus}|{unit}|{term.year}|{term.modality}|{term.period}": dict(
            sorted(counts.items())
        )
        for (campus, unit, term), counts in sorted(
            by_scope.items(),
            key=lambda item: (
                item[0][0],
                item[0][1],
                item[0][2].year,
                item[0][2].modality,
                item[0][2].period,
            ),
        )
        if counts.get("skipped_invalid_group") or counts.get("skipped_invalid_meeting")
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
            key=lambda item: (
                item[0][0],
                item[0][1],
                item[0][2].year,
                item[0][2].modality,
                item[0][2].period,
            ),
        )
        if counts.get("skipped_invalid_group") or counts.get("skipped_invalid_meeting")
    ]

    return (
        ordered_offerings,
        coverage,
        diagnostics,
        [extra_courses[code] for code in sorted(extra_courses)],
        sorted(
            derived_relations,
            key=lambda rel: (rel["unit"], rel["campus"]),
        ),
    )


def _term_from_dict(term: dict[str, Any]) -> TermKey:
    return TermKey(
        year=int(term["year"]),
        modality=str(term["modality"]),
        period=int(term["period"]),
    )
