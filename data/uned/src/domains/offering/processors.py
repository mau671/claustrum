"""UNED offering extraction: SIGOA (no groups) + Horarios events (groups).

SIGOA offerings carry no campus/unit in the source. They are published
once per (course, unit, term) under campus ``01`` (San José, used as the
national/virtual campus) because the shared publisher fetches at most
50 000 existing offerings per year (100 pages x 500): expanding the
~2 500 course-periods of a year over the 41 campuses (~105 000 rows)
would silently exceed that fetch cap and break the diff. The unit is
every school whose plan contains the course; courses in no plan get no
SIGOA offering (``skipped_unknown_unit`` diagnostic) but stay in the
catalog. Offerings without groups are contract-supported (``groups=[]``;
publisher creates the offering and sends no group children) — covered by
``tests/test_publisher_uned.py``.

Horarios events are published as synthetic groups: one group per
(tipo, grupo original) with ``type`` = ``TUTORIA``/``LABORATORIO``
(both exist in the shared group-type contract). When a tutoría and a
laboratorio share the original group number (measured: 03064 G01 emits
both cards), the later type is reassigned the smallest free number so no
meeting is lost. Events map to the consulted sede campus; an impartición
venue outside the instructivo registry is kept as a diagnostic only.
The Horarios week calendar has no field in the publisher meeting
contract (weekday + HH:MM only) and is preserved in the raw download.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from claustrum_publisher.text import (
    group_code_as_int,
    integer_or_zero,
    is_placeholder_professor_name,
    normalize_group_type,
    normalize_text,
    weekday_from_name,
)

from src.domains.offering.models import OfferingDownloadReport
from src.domains.registry import Registry, TermKey
from src.infra.uned_api.endpoints.horarios import parse_horario_section
from src.infra.uned_api.endpoints.sigoa import load_sigoa_rows
from src.university import UNIVERSITY

# National/virtual campus for SIGOA offerings (see module docstring).
SIGOA_CAMPUS_CODE = "01"

_HORARIO_RE = re.compile(r"(\d{1,2}:\d{2})\s*A\s*(\d{1,2}:\d{2})")
_SEDE_CODE_RE = re.compile(r"^(\d+)\s*-")


def _scope_diagnostics(
    diagnostics: dict[str, int],
    by_scope: dict[tuple[str, str, TermKey], dict[str, int]],
    campus: str,
    unit: str,
    term: TermKey,
    name: str,
) -> None:
    # Global counter is bumped by the caller; this only records the scope.
    _ = diagnostics
    entry = by_scope.setdefault(
        (campus, unit, term),
        {
            "skipped_unknown_course": 0,
            "skipped_invalid_group": 0,
            "skipped_invalid_meeting": 0,
        },
    )
    entry[name] = entry.get(name, 0) + 1


def process_offerings(
    raw_dir: Path,
    registry: Registry,
    report: OfferingDownloadReport,
    catalog_courses: list[dict[str, Any]],
    plans: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    """Return ``(offerings, coverage, diagnostics)`` for the canonical snapshot."""
    year = report.year
    course_defaults = {
        str(course["code"]): course for course in catalog_courses if course.get("code")
    }
    course_units: dict[str, list[str]] = {}
    for plan in plans or []:
        unit = str(plan.get("unit") or "")
        if not unit:
            continue
        for level in plan.get("levels", []):
            for course in level.get("courses", []):
                units = course_units.setdefault(str(course["code"]), [])
                if unit not in units:
                    units.append(unit)
    for units in course_units.values():
        units.sort()

    campus_codes = set(registry.campus_codes())
    diagnostics: dict[str, Any] = {
        "sigoa_rows": 0,
        "sigoa_offerings": 0,
        "skipped_unknown_unit": 0,
        "skipped_unknown_course": 0,
        "skipped_invalid_group": 0,
        "skipped_invalid_meeting": 0,
        "skipped_unknown_campus_event": 0,
        "impartida_not_in_registry": 0,
        "horarios_events": 0,
        "horarios_groups": 0,
        "synthetic_group_reassigned": 0,
        "global_dirty": 0,
        "by_scope": {},
        "scopes": [],
    }
    by_scope: dict[tuple[str, str, TermKey], dict[str, int]] = {}

    def bump(name: str, campus: str = "", unit: str = "", term: TermKey | None = None) -> None:
        diagnostics[name] = int(diagnostics.get(name, 0) or 0) + 1
        if campus and unit and term is not None and name in (
            "skipped_unknown_course",
            "skipped_invalid_group",
            "skipped_invalid_meeting",
        ):
            _scope_diagnostics(diagnostics, by_scope, campus, unit, term, name)

    offerings: dict[tuple[str, str, str, TermKey], dict[str, Any]] = {}

    def ensure_offering(
        course: str, campus: str, unit: str, term: TermKey
    ) -> dict[str, Any]:
        key = (course, campus, unit, term)
        offering = offerings.get(key)
        if offering is None:
            course_data = course_defaults.get(course, {})
            offering = {
                "course": course,
                "campus": campus,
                "unit": unit,
                "term": term.as_dict(),
                "credits": integer_or_zero(course_data.get("defaultCredits", 0)),
                "weeklyHours": 0,
                "courseType": "",
                "groups": [],
            }
            offerings[key] = offering
        return offering

    # --- SIGOA offerings (sin grupos) -------------------------------------
    rows_by_term = load_sigoa_rows(raw_dir)
    for (modality, period), rows in sorted(rows_by_term.items()):
        term = TermKey(year=year, modality=modality, period=period)
        for row in rows:
            diagnostics["sigoa_rows"] += 1
            course = (row.get("codigo") or "").strip()
            if not course:
                continue
            units = course_units.get(course) or []
            if not units:
                bump("skipped_unknown_unit")
                continue
            for unit in units:
                ensure_offering(course, SIGOA_CAMPUS_CODE, unit, term)
                diagnostics["sigoa_offerings"] += 1

    # --- Horarios events (grupos sintéticos) ------------------------------
    horarios_manifest = raw_dir / "horarios" / "horarios_manifest.json"
    events_by_offering: dict[tuple[str, str, str, TermKey], list[dict[str, Any]]] = {}
    if horarios_manifest.exists():
        payload = json.loads(horarios_manifest.read_text(encoding="utf-8"))
        mode = payload.get("mode", "")
        for outcome in payload.get("outcomes", []):
            if outcome.get("status") != "events" or not outcome.get("file"):
                continue
            section_html = (raw_dir / "horarios" / outcome["file"]).read_text(
                encoding="utf-8", errors="ignore"
            )
            parsed = parse_horario_section(
                f'<div class="horarios-resultados">{section_html}</div>'
            )
            term = TermKey(
                year=int(outcome["year"]),
                modality=outcome["modality"],
                period=int(outcome["period"]),
            )
            consulted = str(outcome.get("sede_consultada", ""))
            for event in parsed["events"]:
                diagnostics["horarios_events"] += 1
                course = (event.get("codigo") or "").strip()
                known_units = course_units.get(course) or []
                if not course or course not in course_defaults:
                    bump(
                        "skipped_unknown_course",
                        consulted,
                        known_units[0] if known_units else "",
                        term,
                    )
                    continue
                impartida_match = _SEDE_CODE_RE.match(
                    event.get("sede_impartida", "") or ""
                )
                impartida_code = impartida_match.group(1) if impartida_match else ""
                if impartida_code and impartida_code not in campus_codes:
                    bump("impartida_not_in_registry")
                if consulted not in campus_codes:
                    bump("skipped_unknown_campus_event")
                    continue
                units = course_units.get(course) or []
                if not units:
                    bump("skipped_unknown_unit")
                    continue
                try:
                    group_number = group_code_as_int(event.get("grupo_raw", ""))
                except ValueError:
                    bump("skipped_invalid_group", consulted, units[0], term)
                    continue
                weekday = weekday_from_name(event.get("dia", ""))
                horario_match = _HORARIO_RE.search(event.get("horario", "") or "")
                if weekday is None or horario_match is None:
                    bump("skipped_invalid_meeting", consulted, units[0], term)
                    continue
                enriched = dict(event)
                enriched.update(
                    {
                        "group_number": group_number,
                        "weekday": weekday,
                        "startsAt": horario_match.group(1),
                        "endsAt": horario_match.group(2),
                        "impartida_code": impartida_code,
                    }
                )
                for unit in units:
                    events_by_offering.setdefault(
                        (course, consulted, unit, term), []
                    ).append(enriched)
        horarios_mode = mode
    else:
        horarios_mode = ""

    for key, events in sorted(events_by_offering.items()):
        course, campus, unit, term = key
        offering = ensure_offering(course, campus, unit, term)
        # Group by (tipo, grupo original); preserve original numbering
        # unless a different tipo already took it (synthetic reassignment).
        grouped: dict[tuple[str, int], dict[str, Any]] = {}
        for event in events:
            group_type = normalize_group_type(event.get("tipo", ""))
            gkey = (group_type, int(event["group_number"]))
            group = grouped.get(gkey)
            if group is None:
                group = {
                    "type": group_type,
                    "orig_number": int(event["group_number"]),
                    "professors": [],
                    "meetings": [],
                }
                grouped[gkey] = group
            professor = normalize_text(event.get("responsable", ""))
            if (
                professor
                and not is_placeholder_professor_name(professor)
                and all(p["fullName"] != professor for p in group["professors"])
            ):
                group["professors"].append({"fullName": professor})
            meeting = {
                "weekday": int(event["weekday"]),
                "startsAt": event["startsAt"],
                "endsAt": event["endsAt"],
                "classroom": None,
            }
            if meeting not in group["meetings"]:
                group["meetings"].append(meeting)
        used_numbers: set[int] = set()
        ordered_groups = sorted(
            grouped.values(),
            key=lambda g: (
                g["orig_number"],
                0 if g["type"] == "TUTORIA" else 1,
                g["type"],
            ),
        )
        for group in ordered_groups:
            number = int(group["orig_number"])
            if number in used_numbers:
                candidate = 1
                while candidate in used_numbers:
                    candidate += 1
                number = candidate
                diagnostics["synthetic_group_reassigned"] += 1
            used_numbers.add(number)
            group["professors"].sort(key=lambda p: p["fullName"])
            group["meetings"].sort(
                key=lambda m: (m["weekday"], m["startsAt"], m["endsAt"])
            )
            offering["groups"].append(
                {
                    "code": number,
                    "type": group["type"],
                    "capacity": 0,
                    "professors": group["professors"],
                    "meetings": group["meetings"],
                }
            )
            diagnostics["horarios_groups"] += 1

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

    # --- Coverage ----------------------------------------------------------
    coverage: list[dict[str, Any]] = []
    unit_codes = registry.unit_codes()
    for modality in ("C", "S"):
        for period in (1, 2, 3) if modality == "C" else (1, 2):
            term = TermKey(year=year, modality=modality, period=period)
            complete = report.sigoa_status.get((modality, period)) == "ok"
            for unit in unit_codes:
                coverage.append(
                    {
                        "university": UNIVERSITY,
                        "term": term.as_dict(),
                        "campus": SIGOA_CAMPUS_CODE,
                        "unit": unit,
                        "complete": complete,
                    }
                )
    if horarios_mode == "sede":
        # Sede-only enumeration (if UNED ever enables it) is exhaustive per
        # (sede, term): coverage is complete exactly where every query ran.
        queried: dict[tuple[str, TermKey], bool] = {}
        for outcome in report.horarios:
            key = (outcome.sede_consultada, outcome.term)
            queried[key] = queried.get(key, True) and outcome.complete
        for (campus, term), complete in sorted(
            queried.items(),
            key=lambda item: (item[0][0], item[0][1].modality, item[0][1].period),
        ):
            for unit in unit_codes:
                coverage.append(
                    {
                        "university": UNIVERSITY,
                        "term": term.as_dict(),
                        "campus": campus,
                        "unit": unit,
                        "complete": complete,
                    }
                )
    # Targeted mode: no extra coverage entries. Non-SJ scopes stay
    # "unknown" to the publisher (non-delete writes only); SJ scopes are
    # covered by the complete SIGOA enumeration above.

    diagnostics["by_scope"] = {
        f"{UNIVERSITY}|{campus}|{unit}|{term.year}|{term.modality}|{term.period}": dict(counts)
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
    ]
    return ordered_offerings, coverage, diagnostics
