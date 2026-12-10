"""Stateless offering extraction from GGH guide PDFs.

Adapted from the measured spike parser (07_parse_guias): fichas start at
``Sigla:`` headers, groups at ``Grupo: N. Modalidad: ... Profesor: ...``,
schedules are ``L,J 07:00 a 10:50 aula`` lines and the professor may be
inline or on a ``PROF. ...`` block line. The recinto header preceding each
ficha carries the Escuela (possibly wrapped over two lines), which becomes
the offering academic unit through the same slug as the catalog.

UCR deviation from ITCR (documented): courses that appear only in the
guides (Estudios Generales, repertorios, posgrado, ...) are real offered
courses, so they enter the catalog from their ficha instead of being
dropped as unknown. Cupo does not exist in the source (measured: zero
mentions), so groups carry no ``capacity`` key; the shared publisher
defaults an omitted capacity to 0.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from claustrum_publisher.text import group_code_as_int
from claustrum_publisher.text import is_placeholder_professor_name
from claustrum_publisher.text import normalize_classroom
from claustrum_publisher.text import normalize_group_type
from claustrum_publisher.text import normalize_text

from src.domains.offering.models import OfferingDownloadReport
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.registry import unit_slug
from src.domains.study_plan.processors import normalize_course_code
from src.infra.pdf import extract_page_texts
from src.university import UNIVERSITY

SIGLA_HEADER_RE = re.compile(
    r"^Sigla:\s*([A-Z]{1,5}(?:\s\d{3,4}|\d{3,4}|-[A-Z0-9]+))\s*-\s*(.+)$", re.M
)
GRUPO_RE = re.compile(
    r"Grupo:[ \t]*(\d{1,3})\.?[ \t]*Modalidad:([^\n]*?)[ \t]*Profesor:[ \t]*([^\n]*)$",
    re.M,
)
SCHED_RE = re.compile(
    r"^[ \t]*([LKMJVS](?:[,][ \t]*[LKMJVS])*)[ \t]+(\d{1,2}:\d{2})[ \t]+a[ \t]+(\d{1,2}:\d{2})(?:[ \t]+(.+?))?[ \t]*$",
    re.M,
)
RECINTO_HDR_RE = re.compile(
    r"^Recinto:\s*(.+?)\.\s*Área:(.*?)\.\s*Facultad:(.*?)\.\s*Escuela:(.+?)\s*(?=\nSigla:)",
    re.M | re.S,
)
PAGINA_RE = re.compile(r"(?m)^Página \d+\s*$")
PROF_LINE_RE = re.compile(r"^\s*PROF\.\s+(\S.*)$", re.M)

WEEKDAY_BY_CODE = {"L": 1, "M": 2, "K": 3, "J": 4, "V": 5, "S": 6, "D": 7}


def _clean_text(text: str) -> str:
    return PAGINA_RE.sub("", text)


def parse_guide_text(text: str) -> list[dict[str, Any]]:
    """Parse one guide PDF's full text into ficha dicts (spike 07 logic)."""
    cleaned = _clean_text(text)
    headers = list(RECINTO_HDR_RE.finditer(cleaned))
    ficha_matches = list(SIGLA_HEADER_RE.finditer(cleaned))
    fichas: list[dict[str, Any]] = []

    def field(block: str, name: str) -> str | None:
        match = re.search(rf"^{re.escape(name)}:\s*(.+)$", block, re.M)
        return match.group(1).strip() if match else None

    for index, match in enumerate(ficha_matches):
        start = match.start()
        end = ficha_matches[index + 1].start() if index + 1 < len(ficha_matches) else len(cleaned)
        block = cleaned[start:end]

        escuela = None
        header = None
        for candidate in headers:
            if candidate.end() <= start + 5:
                header = candidate
        if header is not None:
            escuela = re.sub(r"\s+", " ", header.group(4)).strip()

        groups: list[dict[str, Any]] = []
        group_matches = list(GRUPO_RE.finditer(block))
        for group_index, group_match in enumerate(group_matches):
            group_end = (
                group_matches[group_index + 1].start()
                if group_index + 1 < len(group_matches)
                else len(block)
            )
            group_block = re.split(r"\nRecinto:", block[group_match.start() : group_end])[0]
            meetings = [
                {
                    "days": sched.group(1).strip(),
                    "startsAt": sched.group(2),
                    "endsAt": sched.group(3),
                    "classroom_raw": (sched.group(4) or "").strip(),
                }
                for sched in SCHED_RE.finditer(group_block)
            ]
            profesor_bloque = [
                line.strip()
                for line in PROF_LINE_RE.findall(group_block)
                if "DEBE" not in line.upper()
            ]
            groups.append(
                {
                    "grupo_raw": group_match.group(1),
                    "modalidad": group_match.group(2).strip(),
                    "profesor_inline": (group_match.group(3) or "").strip(),
                    "profesor_bloque": profesor_bloque,
                    "meetings_raw": meetings,
                }
            )

        fichas.append(
            {
                "sigla_raw": match.group(1),
                "code": normalize_course_code(match.group(1)),
                "name": match.group(2).strip(),
                "escuela": escuela,
                "tipo_curso": field(block, "Tipo curso"),
                "creditos_raw": field(block, "Créditos"),
                "groups": groups,
            }
        )
    return fichas


def _credits_int(raw: Any) -> int:
    match = re.search(r"\d{1,2}", str(raw or ""))
    return int(match.group(0)) if match else 0


def _time_hhmm(raw: str) -> str | None:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", raw.strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def _professors(group: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for source in [group.get("profesor_inline") or "", *(group.get("profesor_bloque") or [])]:
        for part in str(source).split("/"):
            name = normalize_text(part)
            if not name or is_placeholder_professor_name(name):
                continue
            if name not in names:
                names.append(name)
    return names


def _classroom(raw: str) -> str | None:
    collapsed = re.sub(r"\s+", " ", raw or "").strip()
    if collapsed in ("", "-"):
        return None
    return normalize_classroom(collapsed)


def process_offerings(
    raw_dir: Path,
    registry: Registry,
    report: OfferingDownloadReport,
    catalog_courses: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Return ``(offerings, coverage, diagnostics, guide_courses)``."""
    year = report.year
    course_defaults: dict[str, dict[str, Any]] = {
        str(course["code"]): course for course in catalog_courses if course.get("code")
    }
    guide_courses: dict[str, dict[str, Any]] = {}

    offerings: dict[tuple[str, str, str, TermKey], dict[str, Any]] = {}
    diagnostics: dict[str, Any] = {
        "guide_files": 0,
        "fichas": 0,
        "grupos": 0,
        "skipped_unknown_course": 0,
        "skipped_invalid_group": 0,
        "skipped_invalid_meeting": 0,
        "skipped_invalid_file": 0,
        "skipped_invalid_row": 0,
        "skipped_empty_course": 0,
        "skipped_invalid_filename": 0,
        "skipped_ficha_sin_grupos": 0,
        "grupos_cerrados": 0,
        "grupos_sin_profesor": 0,
        "grupos_sin_horario": 0,
        "guide_only_courses": 0,
        "global_dirty": 0,
        "by_scope": {},
        "scopes": [],
    }
    by_scope: dict[tuple[str, str, TermKey], dict[str, int]] = {}
    units_by_campus: dict[str, set[str]] = {}
    guide_units: dict[str, str] = {}  # slug -> display name

    def bump_scope_diag(campus_code: str, unit_code: str, term_key: TermKey, name: str) -> None:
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

    guide_dir = raw_dir / "guia" / str(year)
    files = sorted(guide_dir.glob("*.pdf")) if guide_dir.exists() else []
    diagnostics["guide_files"] = len(files)

    # Map each downloaded guide file to its (campus, term) outcome.
    outcome_by_file: dict[Path, Any] = {}
    for outcome in report.guides:
        expected = guide_dir / (
            f"{outcome.campus}_{outcome.term.modality}_{outcome.term.period}.pdf"
        )
        if expected.exists():
            outcome_by_file[expected] = outcome

    complete_by_key: dict[tuple[TermKey, str, str], bool] = {}
    parsed_files = 0
    units_per_file: dict[tuple[TermKey, str], set[str]] = {}
    unparsed_keys: set[tuple[TermKey, str]] = set()

    for path in files:
        outcome = outcome_by_file.get(path)
        if outcome is None:
            diagnostics["skipped_invalid_filename"] += 1
            diagnostics["global_dirty"] = 1
            continue
        campus = outcome.campus
        term = outcome.term
        try:
            text = "\n".join(extract_page_texts(path))
        except Exception:  # noqa: BLE001 - unreadable PDF is a coverage gap
            diagnostics["skipped_invalid_file"] += 1
            unparsed_keys.add((term, campus))
            continue
        fichas = parse_guide_text(text)
        if not fichas:
            diagnostics["skipped_invalid_file"] += 1
            unparsed_keys.add((term, campus))
            continue
        parsed_files += 1

        last_unit_name: str | None = None
        for ficha in fichas:
            diagnostics["fichas"] += 1
            escuela_name = ficha.get("escuela") or last_unit_name or "SIN ESCUELA"
            unit = unit_slug(escuela_name)
            last_unit_name = escuela_name
            guide_units.setdefault(unit, escuela_name)
            units_by_campus.setdefault(campus, set()).add(unit)
            units_per_file.setdefault((term, campus), set()).add(unit)

            code = ficha.get("code") or ""
            if not code or code.isdigit():
                diagnostics["skipped_empty_course"] += 1
                bump_scope_diag(campus, unit, term, "skipped_empty_course")
                continue
            if not ficha.get("groups"):
                diagnostics["skipped_ficha_sin_grupos"] += 1
                continue

            course_data = course_defaults.get(code)
            if course_data is None and code not in guide_courses:
                guide_courses[code] = {
                    "code": code,
                    "name": normalize_text(ficha.get("name")) or code,
                    "defaultCredits": _credits_int(ficha.get("creditos_raw")),
                    "defaultWeeklyHours": 0,
                }
                diagnostics["guide_only_courses"] += 1
            if course_data is None:
                course_data = guide_courses[code]

            offering_key = (code, campus, unit, term)
            offering = offerings.get(offering_key)
            if offering is None:
                offering = {
                    "course": code,
                    "campus": campus,
                    "unit": unit,
                    "term": term.as_dict(),
                    "credits": _credits_int(ficha.get("creditos_raw"))
                    or int(course_data.get("defaultCredits", 0) or 0),
                    "weeklyHours": int(course_data.get("defaultWeeklyHours", 0) or 0),
                    "courseType": normalize_text(ficha.get("tipo_curso")),
                    "groups": [],
                }
                offerings[offering_key] = offering

            groups_by_code: dict[int, dict[str, Any]] = {
                int(group["code"]): group for group in offering["groups"]
            }
            for raw_group in ficha["groups"]:
                diagnostics["grupos"] += 1
                try:
                    group_code = group_code_as_int(raw_group.get("grupo_raw"))
                except ValueError:
                    diagnostics["skipped_invalid_group"] += 1
                    bump_scope_diag(campus, unit, term, "skipped_invalid_group")
                    continue
                group = groups_by_code.get(group_code)
                if group is None:
                    modalidad = normalize_text(raw_group.get("modalidad"))
                    # Real guides suffix closed groups as "*** CERRADO ***".
                    modalidad = re.sub(r"\s*\*\*\*.*$", "", modalidad).strip()
                    if modalidad.endswith(" CERRADO"):
                        modalidad = modalidad[: -len(" CERRADO")].strip()
                    if "CERRADO" in normalize_text(raw_group.get("modalidad")):
                        diagnostics["grupos_cerrados"] += 1
                    group = {
                        "code": group_code,
                        "type": normalize_group_type(modalidad),
                        # No capacity key: the source has no cupo field.
                        "professors": [],
                        "meetings": [],
                    }
                    offering["groups"].append(group)
                    groups_by_code[group_code] = group

                for name in _professors(raw_group):
                    if all(item["fullName"] != name for item in group["professors"]):
                        group["professors"].append({"fullName": name})
                if not group["professors"]:
                    diagnostics["grupos_sin_profesor"] += 1

                seen_meetings = {
                    (m["weekday"], m["startsAt"], m["endsAt"]) for m in group["meetings"]
                }
                added_meeting = False
                for raw_meeting in raw_group.get("meetings_raw") or []:
                    starts_at = _time_hhmm(str(raw_meeting.get("startsAt", "")))
                    ends_at = _time_hhmm(str(raw_meeting.get("endsAt", "")))
                    days = [
                        WEEKDAY_BY_CODE[code]
                        for code in re.split(r"\s*,\s*", str(raw_meeting.get("days", "")))
                        if code in WEEKDAY_BY_CODE
                    ]
                    if starts_at is None or ends_at is None or not days:
                        diagnostics["skipped_invalid_meeting"] += 1
                        bump_scope_diag(campus, unit, term, "skipped_invalid_meeting")
                        continue
                    for weekday in days:
                        meeting_key = (weekday, starts_at, ends_at)
                        if meeting_key in seen_meetings:
                            continue
                        seen_meetings.add(meeting_key)
                        group["meetings"].append(
                            {
                                "weekday": weekday,
                                "startsAt": starts_at,
                                "endsAt": ends_at,
                                "classroom": _classroom(
                                    str(raw_meeting.get("classroom_raw", ""))
                                ),
                            }
                        )
                        added_meeting = True
                if not added_meeting and not group["meetings"]:
                    diagnostics["grupos_sin_horario"] += 1

        for unit in units_per_file.get((term, campus), set()):
            complete_by_key[(term, campus, unit)] = True

    # Coverage for failed/unparseable guides: incomplete for every unit
    # known at that campus (from successfully parsed guides this year).
    for outcome in report.guides:
        key = (outcome.term, outcome.campus)
        if outcome.complete and key not in unparsed_keys:
            continue
        for unit in sorted(units_by_campus.get(outcome.campus, set())):
            complete_by_key[(outcome.term, outcome.campus, unit)] = False
    diagnostics["parsed_guide_files"] = parsed_files

    coverage = [
        {
            "university": UNIVERSITY,
            "term": term.as_dict(),
            "campus": campus,
            "unit": unit,
            "complete": complete,
        }
        for (term, campus, unit), complete in sorted(
            complete_by_key.items(),
            key=lambda item: (
                item[0][0].year,
                item[0][0].modality,
                item[0][0].period,
                item[0][1],
                item[0][2],
            ),
        )
    ]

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
                key=lambda meeting: (meeting["weekday"], meeting["startsAt"], meeting["endsAt"])
            )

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
    diagnostics["guide_units"] = guide_units

    return ordered_offerings, coverage, diagnostics, [guide_courses[code] for code in sorted(guide_courses)]
