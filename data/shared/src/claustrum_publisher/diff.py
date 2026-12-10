"""Pure diff helpers for the shared multi-university publisher.

Keeping the comparison logic free of HTTP makes the publishing rules testable
with small fixtures: natural keys are normalised here, never in the transport
layer. Every natural key can be scoped by university slug so the same code
in two universities never collides; the publisher always passes its slug.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from claustrum_publisher.text import canonical_group_code
from claustrum_publisher.text import normalize_text

MISSING = object()


def pick(row: dict[str, Any], *names: str, default: Any = None) -> Any:
    for name in names:
        if name in row and row[name] is not None:
            return row[name]
    return default


def as_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def is_active(row: dict[str, Any]) -> bool:
    if "isActive" in row:
        return bool(row["isActive"])
    if "is_active" in row:
        return bool(row["is_active"])
    if "active" in row:
        return bool(row["active"])
    return True


def row_id(row: dict[str, Any]) -> Any:
    return pick(row, "id", "uuid")


def normalized_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return int(value)
    return as_text(value)


def university_slug(row: Any, university: str | None = None) -> str:
    """Resolve the university slug for a row: explicit argument wins."""
    if university:
        return str(university).strip().lower()
    if isinstance(row, dict):
        raw = pick(row, "university", "universitySlug", "university_slug")
        if raw:
            return str(raw).strip().lower()
    return ""


def _scoped(slug: str, base: Any) -> Any:
    return (slug, base) if slug else base


def _term_base(row: dict[str, Any]) -> tuple[int, str, int]:
    term = row.get("term")
    if isinstance(term, dict):
        year = pick(term, "year")
        modality = pick(term, "modality", "modalityCode", "code")
        period = pick(term, "period", "periodNumber", "number")
    else:
        year = pick(row, "year", "termYear")
        modality = pick(row, "modality", "termModality", "modalityCode")
        period = pick(row, "period", "periodNumber", "termPeriod")
    return int(year), normalize_text(modality), int(period)


def term_key(row: dict[str, Any], university: str | None = None) -> tuple[Any, ...]:
    base = _term_base(row)
    slug = university_slug(row, university)
    return (slug, *base) if slug else base


def term_dict(key: tuple[Any, ...]) -> dict[str, Any]:
    if len(key) == 4:
        return {"year": key[1], "modality": key[2], "period": key[3]}
    return {"year": key[0], "modality": key[1], "period": key[2]}


def campus_key(row: dict[str, Any], university: str | None = None) -> Any:
    base = normalize_text(pick(row, "code", "campus", "campusCode", "campus_code"))
    return _scoped(university_slug(row, university), base)


def unit_key(row: dict[str, Any], university: str | None = None) -> Any:
    base = normalize_text(
        pick(row, "code", "unit", "unitCode", "unit_code", "academicUnitCode")
    )
    return _scoped(university_slug(row, university), base)


def course_key(row: dict[str, Any], university: str | None = None) -> Any:
    base = normalize_text(pick(row, "code", "course", "courseCode", "course_code"))
    return _scoped(university_slug(row, university), base)


def modality_key(row: dict[str, Any], university: str | None = None) -> Any:
    base = normalize_text(pick(row, "code", "modality", "modalityCode", "modality_code"))
    return _scoped(university_slug(row, university), base)


def professor_key(row: dict[str, Any], university: str | None = None) -> Any:
    base = normalize_text(
        pick(
            row,
            "fullName",
            "full_name",
            "professorName",
            "professor_name",
            "name",
        )
    )
    return _scoped(university_slug(row, university), base)


def external_plan_id(row: dict[str, Any]) -> str:
    """Return ``externalPlanId`` as a string (never numerically cast)."""
    raw = pick(
        row,
        "externalPlanId",
        "external_plan_id",
        "externalPlanID",
        "external_plan_Id",
    )
    if raw is None or str(raw).strip() == "":
        msg = f"Missing externalPlanId in row: {row!r}"
        raise ValueError(msg)
    return str(raw).strip()


def offering_key(
    row: dict[str, Any], university: str | None = None
) -> tuple[Any, ...]:
    course = normalize_text(pick(row, "course", "courseCode", "course_code"))
    campus = normalize_text(pick(row, "campus", "campusCode", "campus_code"))
    unit = normalize_text(
        pick(row, "unit", "unitCode", "unit_code", "academicUnitCode")
    )
    slug = university_slug(row, university)
    base = (course, campus, unit, *_term_base(row))
    return (slug, *base) if slug else base


def offering_term_key(
    row: dict[str, Any], university: str | None = None
) -> tuple[Any, ...]:
    slug = university_slug(row, university)
    base = (
        normalize_text(pick(row, "campus", "campusCode", "campus_code")),
        normalize_text(pick(row, "unit", "unitCode", "unit_code", "academicUnitCode")),
        *_term_base(row),
    )
    return (slug, *base) if slug else base


def coverage_key(
    entry: dict[str, Any], university: str | None = None
) -> tuple[Any, ...]:
    term = entry.get("term")
    if isinstance(term, dict):
        year = int(pick(term, "year"))
        modality = normalize_text(pick(term, "modality", "modalityCode"))
        period = int(pick(term, "period", "periodNumber"))
    else:
        year = int(pick(entry, "year"))
        modality = normalize_text(pick(entry, "modality", "modalityCode"))
        period = int(pick(entry, "period", "periodNumber"))
    campus = normalize_text(pick(entry, "campus", "campusCode", "campus_code"))
    unit = normalize_text(
        pick(entry, "unit", "unitCode", "unit_code", "academicUnitCode")
    )
    slug = university_slug(entry, university)
    base = (campus, unit, year, modality, period)
    return (slug, *base) if slug else base


def coverage_is_complete(entry: dict[str, Any]) -> bool:
    return bool(pick(entry, "complete", "isComplete", default=False))


def group_code(value: Any) -> int | str:
    """Canonical group number: ``int`` when numeric, else the raw string."""
    return canonical_group_code(value)


def group_key(row: dict[str, Any]) -> int | str:
    """Group natural key inside an offering (the integer group number)."""
    return group_code(
        pick(
            row,
            "groupNumber",
            "group_number",
            "code",
            "groupCode",
            "group_code",
        )
    )


def professor_name(value: Any) -> str:
    if isinstance(value, dict):
        return normalize_text(
            pick(
                value,
                "fullName",
                "full_name",
                "professorName",
                "professor_name",
                "name",
                "professor",
            )
        )
    return normalize_text(value)


def normalize_time(value: Any) -> str:
    text = as_text(value)
    if len(text) == 8 and text.count(":") == 2 and text.endswith(":00"):
        return text[:5]
    return text


def meeting_key(row: dict[str, Any]) -> tuple[int, str, str]:
    return (
        int(pick(row, "weekday", "day", default=0)),
        normalize_time(pick(row, "startsAt", "starts_at", "start")),
        normalize_time(pick(row, "endsAt", "ends_at", "end")),
    )


def meeting_payload(row: dict[str, Any]) -> dict[str, Any]:
    weekday, starts_at, ends_at = meeting_key(row)
    return {
        "weekday": weekday,
        "startsAt": starts_at,
        "endsAt": ends_at,
        "classroom": pick(row, "classroom", "room"),
    }


def fields_differ(
    desired: dict[str, Any],
    existing: dict[str, Any],
    fields: dict[str, tuple[str, ...]],
) -> bool:
    for aliases in fields.values():
        desired_value = normalized_value(pick(desired, *aliases))
        if desired_value is None:
            # ``None`` means "the source did not provide this field". It is not
            # a request to clear the stored value, so it never forces an update.
            continue
        existing_value = normalized_value(pick(existing, *aliases))
        if desired_value != existing_value:
            return True
    return False


@dataclass
class CollectionDiff:
    inserted: list[dict[str, Any]]
    updated: list[dict[str, Any]]
    restored: list[dict[str, Any]]
    deleted: list[dict[str, Any]]
    not_seen: list[dict[str, Any]]
    unchanged: int = 0

    @property
    def delete_count(self) -> int:
        return len(self.deleted)


def collection_diff(
    desired: list[dict[str, Any]],
    existing: list[dict[str, Any]],
    *,
    key_fn,
    fields: dict[str, tuple[str, ...]],
    allow_delete: bool,
) -> CollectionDiff:
    desired_by_key = {key_fn(row): row for row in desired}
    existing_by_key: dict[Any, dict[str, Any]] = {}
    for row in existing:
        key = key_fn(row)
        current = existing_by_key.get(key)
        if current is None or (not is_active(current) and is_active(row)):
            existing_by_key[key] = row

    inserted: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    restored: list[dict[str, Any]] = []
    unchanged = 0

    for key, row in desired_by_key.items():
        current = existing_by_key.get(key)
        if current is None:
            inserted.append(row)
        elif not is_active(current):
            restored.append(row)
        elif fields_differ(row, current, fields):
            updated.append({"id": row_id(current), "payload": row})
        else:
            unchanged += 1

    deleted: list[dict[str, Any]] = []
    not_seen: list[dict[str, Any]] = []
    for key, row in existing_by_key.items():
        if key in desired_by_key or not is_active(row):
            continue
        if allow_delete:
            deleted.append(row)
        else:
            not_seen.append(row)

    return CollectionDiff(
        inserted=inserted,
        updated=updated,
        restored=restored,
        deleted=deleted,
        not_seen=not_seen,
        unchanged=unchanged,
    )


@dataclass
class NestedDiff:
    group_inserts: list[dict[str, Any]]
    group_updates: list[dict[str, Any]]
    group_restores: list[dict[str, Any]]
    group_deletes: list[dict[str, Any]]
    professor_adds: dict[int | str, list[dict[str, Any]]]
    professor_removes: dict[int | str, list[dict[str, Any]]]
    meeting_adds: dict[int | str, list[dict[str, Any]]]
    meeting_updates: dict[int | str, list[dict[str, Any]]]
    meeting_removes: dict[int | str, list[dict[str, Any]]]

    @property
    def delete_count(self) -> int:
        removed_children = sum(
            len(items) for items in self.professor_removes.values()
        ) + sum(len(items) for items in self.meeting_removes.values())
        return len(self.group_deletes) + removed_children


def nested_diff(
    desired: dict[str, Any],
    existing: dict[str, Any],
) -> NestedDiff:
    """Diff groups, professors and meetings of one offering by natural key."""
    desired_groups = {group_key(group): group for group in desired.get("groups", [])}
    existing_by_key: dict[int | str, dict[str, Any]] = {}
    for group in existing.get("groups", []):
        key = group_key(group)
        current = existing_by_key.get(key)
        if current is None or (not is_active(current) and is_active(group)):
            existing_by_key[key] = group

    group_inserts: list[dict[str, Any]] = []
    group_updates: list[dict[str, Any]] = []
    group_restores: list[dict[str, Any]] = []
    group_deletes: list[dict[str, Any]] = []
    professor_adds: dict[int | str, list[dict[str, Any]]] = {}
    professor_removes: dict[int | str, list[dict[str, Any]]] = {}
    meeting_adds: dict[int | str, list[dict[str, Any]]] = {}
    meeting_updates: dict[int | str, list[dict[str, Any]]] = {}
    meeting_removes: dict[int | str, list[dict[str, Any]]] = {}

    for key, group in desired_groups.items():
        payload = {
            "groupNumber": key,
            "type": pick(group, "type", "groupType", "group_type"),
            "capacity": int(pick(group, "capacity", default=0)),
        }
        current = existing_by_key.get(key)
        if current is None:
            group_inserts.append(payload)
            professor_adds[key] = [
                {"fullName": professor_name(item)}
                for item in group.get("professors", [])
                if professor_name(item)
            ]
            meeting_adds[key] = [
                meeting_payload(item) for item in group.get("meetings", [])
            ]
            continue

        if not is_active(current):
            group_restores.append(payload)
        elif (
            normalize_text(pick(current, "type", "groupType", "group_type"))
            != normalize_text(payload["type"])
            or int(pick(current, "capacity", default=0)) != payload["capacity"]
        ):
            group_updates.append(
                {
                    "groupNumber": key,
                    "payload": {"type": payload["type"], "capacity": payload["capacity"]},
                }
            )

        desired_professors = {
            professor_name(item): item
            for item in group.get("professors", [])
            if professor_name(item)
        }
        existing_professors = {
            professor_name(item)
            for item in current.get("professors", [])
            if item.get("linkActive") is not False
        }
        added_professors = sorted(set(desired_professors) - existing_professors)
        removed_professors = sorted(existing_professors - set(desired_professors))
        if added_professors:
            professor_adds[key] = [
                {"fullName": name} for name in added_professors
            ]
        if removed_professors:
            professor_removes[key] = [
                {"fullName": name} for name in removed_professors
            ]

        desired_meetings = {
            meeting_key(item): item for item in group.get("meetings", [])
        }
        existing_meetings = {
            meeting_key(item): item
            for item in current.get("meetings", [])
            if is_active(item)
        }
        added_meetings = sorted(set(desired_meetings) - set(existing_meetings))
        removed_meetings = sorted(set(existing_meetings) - set(desired_meetings))
        if added_meetings:
            meeting_adds[key] = [
                meeting_payload(desired_meetings[key_value])
                for key_value in added_meetings
            ]
        if removed_meetings:
            meeting_removes[key] = [
                {
                    "weekday": key_value[0],
                    "startsAt": key_value[1],
                    "endsAt": key_value[2],
                }
                for key_value in removed_meetings
            ]
        changed_meetings = []
        for key_value in sorted(set(desired_meetings) & set(existing_meetings)):
            desired_meeting = desired_meetings[key_value]
            existing_meeting = existing_meetings[key_value]
            if normalized_value(pick(desired_meeting, "classroom", "room")) != (
                normalized_value(pick(existing_meeting, "classroom", "room"))
            ):
                changed_meetings.append(meeting_payload(desired_meeting))
        if changed_meetings:
            meeting_updates[key] = changed_meetings

    for key, group in existing_by_key.items():
        if key not in desired_groups and is_active(group):
            group_deletes.append({"groupNumber": key})

    return NestedDiff(
        group_inserts=group_inserts,
        group_updates=group_updates,
        group_restores=group_restores,
        group_deletes=group_deletes,
        professor_adds=professor_adds,
        professor_removes=professor_removes,
        meeting_adds=meeting_adds,
        meeting_updates=meeting_updates,
        meeting_removes=meeting_removes,
    )


def active_counts(offerings: list[dict[str, Any]]) -> int:
    """Approximate the active offering set used by the delete guardrail."""
    total = 0
    for offering in offerings:
        if not is_active(offering):
            continue
        total += 1
        for group in offering.get("groups", []):
            if not is_active(group):
                continue
            total += 1
            total += sum(
                1
                for professor in group.get("professors", [])
                if is_active(professor) and professor.get("linkActive") is not False
            )
            total += sum(
                1 for meeting in group.get("meetings", []) if is_active(meeting)
            )
    return total
