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
from src.domains.registry import UnitRecord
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
_SUBJECT_PREFIX_RE = re.compile(r"^([A-Z]+)\d")
_TOKEN_RE = re.compile(r"[A-Z]{2,}")
_STOPWORDS = {"DE", "Y", "E", "EN", "LA", "EL"}
# Banner 8 abbreviates some organization names ("Facult.", "Inv. Doc.
# Ex. Art. CIDEA"); expand the observed tokens before matching.
_TOKEN_EXPANSIONS = {
    "FACULT": "FACULTAD",
    "INV": "INVESTIGACION",
    "DOC": "DOCENCIA",
    "EX": "EXTENSION",
    "ART": "ARTISTICA",
    "REGION": "REGIONAL",
    "REG": "REGIONAL",
}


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


def _org_display_name(description: str) -> str:
    """``"Promoción Estudiantil -PROM"`` -> ``"Promoción Estudiantil"``."""
    base = _clean_description(description)
    match = _LEADING_CODE_RE.match(base)
    if match:
        base = match.group(1).strip()
    return base.title() if base else ""


def _content_tokens(text: Any) -> set[str]:
    """Folded alpha tokens minus stopwords, with B8 abbreviations expanded."""
    tokens: set[str] = set()
    for token in _TOKEN_RE.findall(fold_text(text)):
        expanded = _TOKEN_EXPANSIONS.get(token, token)
        if expanded not in _STOPWORDS:
            tokens.add(expanded)
    return tokens


def resolve_banner_faculty(
    raw_faculty: Any, faculties: list[UnitRecord]
) -> str | None:
    """Resolve a Banner 8 faculty/division string to a WP faculty unit.

    Matches by containment of the Banner 8 content tokens in the WP
    faculty name/slug tokens; requires a unique best score >= 0.6.
    """
    banner_tokens = _content_tokens(raw_faculty)
    if not banner_tokens:
        return None
    scored: list[tuple[float, str]] = []
    for faculty in faculties:
        code = str(getattr(faculty, "code", "") or "")
        name = str(getattr(faculty, "name", "") or "")
        candidate_tokens = _content_tokens(name) | _content_tokens(
            code.replace("-", " ")
        )
        overlap = len(banner_tokens & candidate_tokens)
        scored.append((overlap / len(banner_tokens), code))
    if not scored:
        return None
    scored.sort(reverse=True)
    best_score, best_code = scored[0]
    if best_score < 0.6 or not best_code:
        return None
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return best_code


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def process_offerings(
    raw_dir: Path,
    registry: Registry,
    report: OfferingDownloadReport,
    catalog_courses: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    crn_capacities: dict[tuple[str, str], int | None] | None = None,
    course_faculties: dict[str, str] | None = None,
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

    Unit resolution precedence (Banner 9 carries no school): (1) plan
    membership — a single owning unit, else mother-subject affinity among
    candidates, else Banner 8 faculty tiebreak; (2) Banner 8 faculty
    resolved to the WP faculty unit; (3) subject-description token match
    against WP unit names; (4) consistent Banner 8 organization
    (``banner_org``: one faculty_raw value across >= 2 courses of the
    subject) as a pipeline-owned unit named after the subject
    description; (5) subject-derived fallback, always counted in
    ``diagnostics["unit_resolution"]`` with its reason.
    """
    crn_capacities = crn_capacities or report.crn_capacities
    course_defaults = {
        str(course["code"]): course
        for course in catalog_courses
        if course.get("code")
    }

    course_units: dict[str, set[str]] = {}
    unit_subject_counts: dict[str, dict[str, int]] = {}
    for plan in plans:
        unit = str(plan.get("unit") or "")
        if not unit:
            continue
        for level in plan.get("levels", []) or []:
            for level_course in level.get("courses", []) or []:
                code = str(level_course.get("code") or "")
                if code:
                    course_units.setdefault(code, set()).add(unit)
                    prefix_match = _SUBJECT_PREFIX_RE.match(code)
                    if prefix_match:
                        per_subject = unit_subject_counts.setdefault(unit, {})
                        subject_key = prefix_match.group(1)
                        per_subject[subject_key] = per_subject.get(subject_key, 0) + 1

    unit_token_map: dict[frozenset[str], set[str]] = {}
    for unit in registry.units:
        folded_name = fold_text(unit.name)
        stripped_name = folded_name
        for prefix in ("ESCUELA DE ", "FACULTAD DE ", "CENTRO DE ", "INSTITUTO DE "):
            if folded_name.startswith(prefix):
                stripped_name = folded_name[len(prefix) :]
                break
        for variant in (_content_tokens(stripped_name), _content_tokens(unit.name)):
            if variant:
                unit_token_map.setdefault(frozenset(variant), set()).add(unit.code)
    known_unit_codes = {unit.code for unit in registry.units}
    faculty_records: list[UnitRecord] = list(getattr(registry, "faculties", []) or [])
    faculty_name_by_code = {
        str(faculty.code): str(faculty.name) for faculty in faculty_records
    }
    unit_faculty: dict[str, str] = dict(getattr(registry, "unit_faculty", {}) or {})
    course_faculties = course_faculties or {}
    _faculty_resolution_cache: dict[str, str | None] = {}

    def faculty_code_for(course_code: str, stripped_code: str) -> tuple[str | None, str]:
        raw = str(
            course_faculties.get(course_code)
            or course_faculties.get(stripped_code)
            or ""
        )
        if raw not in _faculty_resolution_cache:
            _faculty_resolution_cache[raw] = resolve_banner_faculty(
                raw, faculty_records
            )
        return _faculty_resolution_cache[raw], raw

    # banner_org consistency: a subject whose Banner 8 faculty_raw is the
    # same single value for at least two distinct courses with a faculty
    # detail (e.g. PROM -> "Órganos superiores") gets its own pipeline
    # unit named after the Banner 9 subject description, instead of the
    # blind subject-code fallback.
    _org_values: dict[str, dict[str, int]] = {}
    for org_course_code, org_raw in course_faculties.items():
        if not org_raw:
            continue
        org_prefix = _SUBJECT_PREFIX_RE.match(str(org_course_code))
        if not org_prefix:
            continue
        per_raw = _org_values.setdefault(org_prefix.group(1), {})
        per_raw[org_raw] = per_raw.get(org_raw, 0) + 1
    consistent_org_by_subject: dict[str, str] = {
        subject: next(iter(raws))
        for subject, raws in _org_values.items()
        if len(raws) == 1 and next(iter(raws.values())) >= 2
    }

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

    def ensure_org_unit(subject: str, description: str, campus: str) -> str:
        """Pipeline-owned unit for a consistent Banner 8 organization."""
        code = normalize_text(subject) or subject
        if code not in derived_units:
            derived_units[code] = _org_display_name(description) or code
        ensure_unit_relation(code, derived_units[code], campus)
        return code

    def affinity_winner(candidate_units: set[str], subject: str) -> str | None:
        scores = {
            unit: unit_subject_counts.get(unit, {}).get(subject, 0)
            for unit in candidate_units
        }
        if not scores:
            return None
        best = max(scores.values())
        if best <= 0:
            return None
        winners = [unit for unit, score in scores.items() if score == best]
        return winners[0] if len(winners) == 1 else None

    def ensure_unit_relation(unit_code: str, unit_name: str, campus: str) -> None:
        key = (unit_code, campus)
        if campus and key not in derived_relation_keys:
            derived_relation_keys.add(key)
            derived_relations.append(
                {"unit": unit_code, "unitName": unit_name, "campus": campus}
            )

    def resolve_unit(
        course: str, subject: str, description: str, campus: str
    ) -> tuple[str, str, str, str, frozenset[str]]:
        """Resolve the offering unit; returns (unit, source, reason, faculty_raw, candidates)."""
        stripped = re.sub(r"[A-Z]$", "", course)
        candidates: set[str] = set()
        for candidate_code in (course, stripped):
            candidates.update(course_units.get(candidate_code, set()))
        candidates = {code for code in candidates if code in known_unit_codes}
        faculty_code, faculty_raw = faculty_code_for(course, stripped)
        if len(candidates) == 1:
            return next(iter(candidates)), "plan", "single_plan_unit", faculty_raw, frozenset(candidates)
        if candidates:
            winner = affinity_winner(candidates, subject)
            if winner:
                return winner, "plan", "plan_affinity", faculty_raw, frozenset(candidates)
            if faculty_code:
                narrowed = {
                    unit
                    for unit in candidates
                    if unit_faculty.get(unit) == faculty_code
                }
                if len(narrowed) == 1:
                    return (
                        next(iter(narrowed)),
                        "plan",
                        "plan_faculty_tiebreak",
                        faculty_raw,
                        frozenset(candidates),
                    )
                if narrowed:
                    winner = affinity_winner(narrowed, subject)
                    if winner:
                        return (
                            winner,
                            "plan",
                            "plan_affinity_faculty",
                            faculty_raw,
                            frozenset(candidates),
                        )
        if faculty_code:
            ensure_unit_relation(
                faculty_code,
                faculty_name_by_code.get(faculty_code, faculty_code),
                campus,
            )
            return faculty_code, "facultad", "banner8_faculty", faculty_raw, frozenset(candidates)
        base_tokens = _content_tokens(_subject_description_base(description))
        if base_tokens:
            hits = {
                code
                for code in unit_token_map.get(frozenset(base_tokens), set())
                if code in known_unit_codes
            }
            if len(hits) == 1:
                return (
                    next(iter(hits)),
                    "descripcion",
                    "subject_description_match",
                    faculty_raw,
                    frozenset(candidates),
                )
        if subject in consistent_org_by_subject:
            org_unit = ensure_org_unit(subject, description, campus)
            return (
                org_unit,
                "banner_org",
                "banner8_org_consistent",
                faculty_raw or consistent_org_by_subject[subject],
                frozenset(candidates),
            )
        derived = derive_unit(subject, description, campus)
        if candidates:
            reason = "multi_plan_tie"
        elif faculty_raw:
            reason = "faculty_unmapped"
        else:
            reason = "no_sources"
        return derived, "materia", reason, faculty_raw, frozenset(candidates)

    resolution_counts: dict[str, int] = {
        "plan": 0,
        "facultad": 0,
        "descripcion": 0,
        "banner_org": 0,
        "materia": 0,
    }
    resolution_by_term: dict[str, dict[str, int]] = {}
    ambiguous_subjects: dict[str, dict[str, Any]] = {}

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
            unit, resolution_source, resolution_reason, faculty_raw, candidates = (
                resolve_unit(course, subject, description, campus)
            )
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
            resolution_counts[resolution_source] = (
                resolution_counts.get(resolution_source, 0) + 1
            )
            term_key_label = f"{term_code}|{term.modality}|{term.period}"
            per_term = resolution_by_term.setdefault(
                term_key_label,
                {
                    "plan": 0,
                    "facultad": 0,
                    "descripcion": 0,
                    "banner_org": 0,
                    "materia": 0,
                },
            )
            per_term[resolution_source] = per_term.get(resolution_source, 0) + 1
            if resolution_source == "materia":
                entry = ambiguous_subjects.setdefault(
                    subject,
                    {
                        "subject": subject,
                        "groups": 0,
                        "courses": set(),
                        "reason": resolution_reason,
                        "candidate_units": set(),
                        "faculty_raws": set(),
                        "description": _subject_description_base(description),
                    },
                )
                entry["groups"] += 1
                entry["courses"].add(course)
                entry["candidate_units"].update(candidates)
                if faculty_raw:
                    entry["faculty_raws"].add(faculty_raw)

    diagnostics["offering_only_courses"] = len(extra_courses)
    diagnostics["unit_resolution"] = {
        "by_source": dict(resolution_counts),
        "by_term": {
            label: dict(counts) for label, counts in sorted(resolution_by_term.items())
        },
        "ambiguous": [
            {
                "subject": entry["subject"],
                "groups": entry["groups"],
                "courses": sorted(entry["courses"])[:10],
                "reason": entry["reason"],
                "candidate_units": sorted(entry["candidate_units"]),
                "faculty_raws": sorted(entry["faculty_raws"]),
                "description": entry["description"],
            }
            for entry in sorted(
                ambiguous_subjects.values(), key=lambda e: (-e["groups"], e["subject"])
            )
        ],
    }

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
