"""Diff-and-apply publisher for the canonical ITCR snapshot."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.publisher.client import ApiClient
from src.publisher.client import ApiError
from src.publisher.diff import CollectionDiff
from src.publisher.diff import active_counts
from src.publisher.diff import campus_key
from src.publisher.diff import collection_diff
from src.publisher.diff import course_key
from src.publisher.diff import coverage_is_complete
from src.publisher.diff import coverage_key
from src.publisher.diff import group_key
from src.publisher.diff import is_active
from src.publisher.diff import meeting_payload
from src.publisher.diff import nested_diff
from src.publisher.diff import offering_key
from src.publisher.diff import offering_term_key
from src.publisher.diff import pick
from src.publisher.diff import professor_key
from src.publisher.diff import unit_key
from src.shared.text import normalize_text

MAX_DELETES_ABSOLUTE = 50
MAX_DELETE_RATIO = 0.05


@dataclass
class ResourceStats:
    inserted: int = 0
    updated: int = 0
    deleted: int = 0
    restored: int = 0
    unchanged: int = 0


@dataclass
class PublishReport:
    resources: dict[str, ResourceStats] = field(default_factory=dict)
    coverage_gaps: list[dict[str, Any]] = field(default_factory=list)
    blocked_scopes: list[dict[str, Any]] = field(default_factory=list)
    pending_course_removals: list[str] = field(default_factory=list)
    pending_professor_removals: list[str] = field(default_factory=list)
    registry_counts: dict[str, int] = field(default_factory=dict)
    snapshot_sha256: str = ""
    coverage_entries: int = 0
    dry_run: bool = False
    skipped: bool = False

    def stats(self, resource: str) -> ResourceStats:
        return self.resources.setdefault(resource, ResourceStats())


class PublisherAbort(RuntimeError):
    """Abort publishing when coverage or delete guardrails are violated."""

    def __init__(self, message: str, report: PublishReport) -> None:
        self.report = report
        super().__init__(message)


class CoverageGapError(PublisherAbort):
    """Raised when any coverage entry is incomplete."""


class DeleteGuardrailError(PublisherAbort):
    """Raised when the computed delete diff exceeds the safe threshold."""


class Publisher:
    def __init__(self, client: ApiClient, *, dry_run: bool = False) -> None:
        self.client = client
        self.dry_run = dry_run
        self.report = PublishReport(dry_run=dry_run)
        self._unit_campuses: dict[str, list[dict[str, Any]]] = {}

    # ------------------------------------------------------------------
    # Catalog
    # ------------------------------------------------------------------
    def publish(self, snapshot: dict[str, Any]) -> PublishReport:
        self.publish_catalog(snapshot)
        self.publish_offering(snapshot)
        return self.report

    def publish_catalog(self, snapshot: dict[str, Any]) -> PublishReport:
        relations = snapshot["catalog"]["unitCampuses"]
        self._publish_campuses(snapshot["registry"]["campuses"])
        self._publish_academic_units(relations)
        self._publish_courses(snapshot["catalog"]["courses"])
        self._publish_unit_campuses(relations)
        self._publish_study_plans(snapshot["catalog"]["plans"])
        self._publish_terms(snapshot["terms"])
        return self.report

    def publish_offering(self, snapshot: dict[str, Any]) -> PublishReport:
        coverage = snapshot.get("coverage", [])
        gaps = [entry for entry in coverage if not coverage_is_complete(entry)]
        self.report.coverage_gaps = gaps
        if gaps:
            raise CoverageGapError(
                f"{len(gaps)} coverage entries are incomplete; no offering "
                "writes were performed",
                self.report,
            )

        years = sorted(
            {int(term["year"]) for term in snapshot["terms"]}
            | {
                int(offering["term"]["year"])
                for offering in snapshot["offerings"]
            }
        )
        self._publish_offerings(snapshot["offerings"], coverage, years)
        return self.report

    def _get_inactive(
        self,
        path: str,
        extra: dict[str, Any] | None = None,
        *,
        allow_missing: bool = False,
    ) -> list[dict[str, Any]]:
        params = {"includeInactive": "true"}
        if extra:
            params.update(extra)
        try:
            return self.client.get_list(path, params)
        except ApiError as exc:
            if allow_missing and exc.status == 404:
                return []
            raise

    def _publish_flat(
        self,
        resource: str,
        path: str,
        desired: list[dict[str, Any]],
        *,
        key_fn,
        fields: dict[str, tuple[str, ...]],
        update_path,
        update_payload,
    ) -> CollectionDiff:
        existing = self._get_inactive(
            path,
            {"all": "true"} if path == "/campuses" else None,
        )
        diff = collection_diff(
            desired,
            existing,
            key_fn=key_fn,
            fields=fields,
            allow_delete=False,
        )
        stats = self.report.stats(resource)
        stats.inserted += len(diff.inserted)
        stats.restored += len(diff.restored)
        stats.updated += len(diff.updated)
        stats.unchanged += diff.unchanged

        if not self.dry_run:
            if diff.inserted or diff.restored:
                self.client.post_batches(path, diff.inserted + diff.restored)
            for item in diff.updated:
                row = item["payload"]
                self.client.patch(update_path(row), update_payload(row))
        return diff

    def _publish_campuses(self, campuses: list[dict[str, Any]]) -> None:
        self._publish_flat(
            "campuses",
            "/campuses",
            campuses,
            key_fn=campus_key,
            fields={"code": ("code",), "name": ("name",)},
            update_path=lambda row: f"/campuses/{row['code']}",
            update_payload=lambda row: {"name": row["name"]},
        )

    def _publish_academic_units(self, relations: list[dict[str, Any]]) -> None:
        units: dict[str, str] = {}
        for relation in relations:
            code = normalize_text(relation["unit"])
            units[code] = normalize_text(
                relation.get("unitName") or relation.get("unit_name")
            ) or code
        desired = [
            {"code": code, "name": name} for code, name in sorted(units.items())
        ]
        existing = self._get_inactive("/academicunits", {"include": "campuses"})
        self._unit_campuses = {
            unit_key(row): row.get("campuses") or [] for row in existing
        }
        diff = collection_diff(
            desired,
            existing,
            key_fn=unit_key,
            fields={"code": ("code",), "name": ("name",)},
            allow_delete=False,
        )
        stats = self.report.stats("academicUnits")
        stats.inserted += len(diff.inserted)
        stats.restored += len(diff.restored)
        stats.updated += len(diff.updated)
        stats.unchanged += diff.unchanged
        if not self.dry_run:
            if diff.inserted or diff.restored:
                self.client.post_batches(
                    "/academicunits", diff.inserted + diff.restored
                )
            for item in diff.updated:
                row = item["payload"]
                self.client.patch(
                    f"/academicunits/{row['code']}", {"name": row["name"]}
                )

    def _publish_courses(self, courses: list[dict[str, Any]]) -> None:
        existing = self._get_inactive("/courses")
        diff = collection_diff(
            courses,
            existing,
            key_fn=course_key,
            fields={"code": ("code",), "name": ("name",)},
            allow_delete=False,
        )
        stats = self.report.stats("courses")
        stats.inserted += len(diff.inserted)
        stats.restored += len(diff.restored)
        stats.updated += len(diff.updated)
        stats.unchanged += diff.unchanged
        if not self.dry_run:
            if diff.inserted or diff.restored:
                self.client.post_batches("/courses", diff.inserted + diff.restored)
            if diff.updated:
                self.client.patch_batches(
                    "/courses",
                    [
                        {
                            "code": item["payload"]["code"],
                            "name": item["payload"]["name"],
                            "defaultCredits": item["payload"]["defaultCredits"],
                            "defaultWeeklyHours": item["payload"]["defaultWeeklyHours"],
                        }
                        for item in diff.updated
                    ],
                )
        self.report.pending_course_removals = sorted(
            course_key(row) for row in diff.not_seen
        )

    def _publish_unit_campuses(self, relations: list[dict[str, Any]]) -> None:
        by_unit: dict[str, set[str]] = {}
        for relation in relations:
            by_unit.setdefault(normalize_text(relation["unit"]), set()).add(
                normalize_text(relation["campus"])
            )
        stats = self.report.stats("unitCampuses")
        for unit, desired in sorted(by_unit.items()):
            path = f"/academicunits/{unit}/campuses"
            if unit in self._unit_campuses:
                existing = self._unit_campuses[unit]
            else:
                existing = self._get_inactive(path, allow_missing=True)
            current = {campus_key(row) for row in existing if is_active(row)}
            self._replace_codes(stats, path, desired, current)

    def _replace_codes(
        self,
        stats: ResourceStats,
        path: str,
        desired: set[str],
        current: set[str],
    ) -> None:
        if len(desired) > 2000:
            msg = (
                f"{path} has {len(desired)} codes; the API replaces nested "
                "codes in a single request with a maximum of 2000"
            )
            raise ValueError(msg)
        added = desired - current
        removed = current - desired
        stats.inserted += len(added)
        stats.deleted += len(removed)
        stats.unchanged += len(desired & current)
        if (added or removed) and not self.dry_run:
            self.client.put(path, sorted(desired))

    def _publish_study_plans(self, plans: list[dict[str, Any]]) -> None:
        by_unit: dict[str, list[dict[str, Any]]] = {}
        for plan in plans:
            by_unit.setdefault(normalize_text(plan["unit"]), []).append(plan)

        for unit, unit_plans in sorted(by_unit.items()):
            plans_path = f"/academicunits/{unit}/studyplans"
            existing_plans = self._get_inactive(
                plans_path,
                {"include": "children"},
                allow_missing=True,
            )
            existing_by_id = {
                int(pick(row, "externalPlanId", "external_plan_id", "externalPlanID")): row
                for row in existing_plans
            }
            plan_diff = collection_diff(
                unit_plans,
                existing_plans,
                key_fn=lambda row: int(
                    pick(
                        row,
                        "externalPlanId",
                        "external_plan_id",
                        "externalPlanID",
                    )
                ),
                fields={
                    "name": ("name",),
                    "modality": ("modality", "modalityCode", "modality_code"),
                    "academicDegree": ("academicDegree", "academic_degree"),
                },
                allow_delete=False,
            )
            stats = self.report.stats("studyPlans")
            stats.inserted += len(plan_diff.inserted)
            stats.restored += len(plan_diff.restored)
            stats.updated += len(plan_diff.updated)
            stats.unchanged += plan_diff.unchanged
            if not self.dry_run:
                if plan_diff.inserted or plan_diff.restored:
                    self.client.post_batches(
                        plans_path,
                        [
                            self._plan_payload(row)
                            for row in plan_diff.inserted + plan_diff.restored
                        ],
                    )
                for item in plan_diff.updated:
                    row = item["payload"]
                    self.client.patch(
                        f"{plans_path}/{row['externalPlanId']}",
                        self._plan_patch(row),
                    )

            for plan in unit_plans:
                external_id = int(plan["externalPlanId"])
                self._publish_plan_children(
                    plan,
                    plans_path,
                    external_id,
                    existing_by_id.get(external_id),
                )

    def _publish_plan_children(
        self,
        plan: dict[str, Any],
        plans_path: str,
        external_id: int,
        existing_plan: dict[str, Any] | None = None,
    ) -> None:
        plan_path = f"{plans_path}/{external_id}"
        nested = existing_plan or {}

        campus_path = f"{plan_path}/campuses"
        if existing_plan is None:
            existing_campuses = []
        elif "campuses" in nested:
            existing_campuses = nested["campuses"]
        else:
            existing_campuses = self._get_inactive(campus_path, allow_missing=True)
        current_campuses = {
            campus_key(row) for row in existing_campuses if is_active(row)
        }
        self._replace_codes(
            self.report.stats("studyPlanCampuses"),
            campus_path,
            set(plan["campuses"]),
            current_campuses,
        )

        levels_path = f"{plan_path}/levels"
        if existing_plan is None:
            existing_levels = []
        elif "levels" in nested:
            existing_levels = nested["levels"]
        else:
            existing_levels = self._get_inactive(levels_path, allow_missing=True)
        existing_levels_by_number = {
            int(pick(row, "levelNumber", "level_number", "number")): row
            for row in existing_levels
        }
        level_diff = collection_diff(
            plan["levels"],
            existing_levels,
            key_fn=lambda row: int(
                pick(row, "levelNumber", "level_number", "number")
            ),
            fields={"label": ("levelLabel", "level_label", "label")},
            allow_delete=False,
        )
        level_stats = self.report.stats("studyPlanLevels")
        level_stats.inserted += len(level_diff.inserted)
        level_stats.restored += len(level_diff.restored)
        level_stats.updated += len(level_diff.updated)
        level_stats.unchanged += level_diff.unchanged
        if not self.dry_run:
            if level_diff.inserted or level_diff.restored:
                self.client.post_batches(
                    levels_path,
                    [
                        {
                            "levelNumber": row["number"],
                            "levelLabel": row["label"],
                        }
                        for row in level_diff.inserted + level_diff.restored
                    ],
                )
            for item in level_diff.updated:
                row = item["payload"]
                self.client.patch(
                    f"{levels_path}/{row['number']}",
                    {"levelLabel": row["label"]},
                )

        for level in plan["levels"]:
            number = int(level["number"])
            courses_path = f"{levels_path}/{number}/courses"
            nested_level = existing_levels_by_number.get(number)
            if existing_plan is None:
                existing_courses = []
            elif nested_level is not None and "courses" in nested_level:
                existing_courses = nested_level["courses"]
            else:
                existing_courses = self._get_inactive(courses_path, allow_missing=True)
            self._replace_collection(
                self.report.stats("studyPlanLevelCourses"),
                courses_path,
                [
                    {
                        "courseCode": course["code"],
                        "credits": course["credits"],
                        "weeklyHours": course["weeklyHours"],
                        "sortOrder": course["sortOrder"],
                    }
                    for course in level["courses"]
                ],
                existing_courses,
                key_fn=lambda row: normalize_text(
                    pick(row, "courseCode", "course_code", "course", "code")
                ),
                value_fn=lambda row: (
                    int(pick(row, "credits", default=0)),
                    int(pick(row, "weeklyHours", "weekly_hours", default=0)),
                    int(pick(row, "sortOrder", "sort_order", default=0)),
                ),
            )

        relations_path = f"{plan_path}/relations"
        if existing_plan is None:
            existing_relations = []
        elif "relations" in nested:
            existing_relations = nested["relations"]
        else:
            existing_relations = self._get_inactive(relations_path, allow_missing=True)
        self._replace_collection(
            self.report.stats("courseRelations"),
            relations_path,
            [
                {
                    "fromCourseCode": relation["from"],
                    "toCourseCode": relation["to"],
                    "relationType": relation["type"],
                }
                for relation in plan["relations"]
            ],
            existing_relations,
            key_fn=lambda row: (
                normalize_text(
                    pick(row, "fromCourseCode", "from_course_code", "from")
                ),
                normalize_text(pick(row, "toCourseCode", "to_course_code", "to")),
                normalize_text(
                    pick(row, "relationType", "relation_type", "type")
                ),
            ),
            value_fn=lambda _row: (),
        )

    def _replace_collection(
        self,
        stats: ResourceStats,
        path: str,
        desired: list[dict[str, Any]],
        existing: list[dict[str, Any]],
        *,
        key_fn,
        value_fn,
    ) -> None:
        if len(desired) > 2000:
            msg = (
                f"{path} has {len(desired)} items; the API replaces nested "
                "collections in a single request with a maximum of 2000"
            )
            raise ValueError(msg)
        desired_by_key = {key_fn(row): row for row in desired}
        existing_by_key = {
            key_fn(row): row for row in existing if is_active(row)
        }
        added = set(desired_by_key) - set(existing_by_key)
        removed = set(existing_by_key) - set(desired_by_key)
        changed = {
            key
            for key in set(desired_by_key) & set(existing_by_key)
            if value_fn(desired_by_key[key]) != value_fn(existing_by_key[key])
        }
        stats.inserted += len(added)
        stats.deleted += len(removed)
        stats.updated += len(changed)
        stats.unchanged += len(
            set(desired_by_key) & set(existing_by_key) - changed
        )
        if (added or removed or changed) and not self.dry_run:
            self.client.put(path, desired)

    @staticmethod
    def _plan_payload(plan: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "externalPlanId": plan["externalPlanId"],
            "name": plan["name"],
            "academicDegree": plan["academicDegree"],
            "firstLevelNumber": plan["firstLevel"],
        }
        if plan.get("modality"):
            payload["modality"] = plan["modality"]
        return payload

    @staticmethod
    def _plan_patch(plan: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "name": plan["name"],
            "academicDegree": plan["academicDegree"],
            "firstLevelNumber": plan["firstLevel"],
        }
        if plan.get("modality"):
            payload["modality"] = plan["modality"]
        return payload

    def _publish_terms(self, terms: list[dict[str, Any]]) -> None:
        existing = self._get_inactive("/terms")
        existing_by_key: dict[tuple[int, str, int], bool] = {}
        for row in existing:
            key = (
                int(pick(row, "year")),
                normalize_text(pick(row, "modality", "modalityCode")),
                int(pick(row, "period", "periodNumber")),
            )
            existing_by_key[key] = is_active(row)

        stats = self.report.stats("terms")
        to_create: list[dict[str, Any]] = []
        for term in terms:
            key = (
                int(term["year"]),
                normalize_text(term["modality"]),
                int(term["period"]),
            )
            if key not in existing_by_key:
                stats.inserted += 1
                to_create.append(self._term_payload(term))
            elif not existing_by_key[key]:
                stats.restored += 1
                to_create.append(self._term_payload(term))
            else:
                stats.unchanged += 1
        if to_create and not self.dry_run:
            self.client.post_batches("/terms", to_create)

    @staticmethod
    def _term_payload(term: dict[str, Any]) -> dict[str, Any]:
        return {
            "year": term["year"],
            "modality": term["modality"],
            "period": term["period"],
        }

    def _publish_professors(
        self,
        offerings: list[dict[str, Any]],
        existing_offerings: list[dict[str, Any]],
    ) -> None:
        desired_names = sorted(
            {
                normalize_text(professor["fullName"])
                for offering in offerings
                for group in offering["groups"]
                for professor in group["professors"]
                if professor.get("fullName")
            }
        )
        known_names = {
            professor_key(professor)
            for offering in existing_offerings
            for group in offering.get("groups") or []
            for professor in group.get("professors") or []
            if professor_key(professor)
        }
        active_names = {
            professor_key(professor)
            for offering in existing_offerings
            if is_active(offering)
            for group in offering.get("groups") or []
            if is_active(group)
            for professor in group.get("professors") or []
            if professor_key(professor) and is_active(professor)
        }
        missing = [name for name in desired_names if name not in known_names]
        restored = [
            name
            for name in desired_names
            if name in known_names and name not in active_names
        ]

        stats = self.report.stats("professors")
        stats.inserted += len(missing)
        stats.restored += len(restored)
        stats.unchanged += len(set(desired_names) & active_names)
        self.report.pending_professor_removals = sorted(
            active_names - set(desired_names)
        )
        to_create = missing + restored
        if not to_create or self.dry_run:
            return

        payload = [{"fullName": name} for name in to_create]
        try:
            self.client.post_batches("/professors", payload)
        except ApiError as exc:
            if exc.status not in {400, 409}:
                raise
            for item in payload:
                try:
                    self.client.post("/professors", item)
                except ApiError as inner:
                    if inner.status in {400, 409} and "ya existe" in inner.body.lower():
                        continue
                    raise

    # ------------------------------------------------------------------
    # Offering
    # ------------------------------------------------------------------
    def _fetch_offerings(self, years: list[int]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        limit = 500
        for year in years:
            for page in range(100):
                batch = self.client.get_list(
                    "/offerings",
                    {
                        "includeInactive": "true",
                        "include": "groups",
                        "year": year,
                        "limit": limit,
                        "offset": page * limit,
                    },
                )
                rows.extend(batch)
                if len(batch) < limit:
                    break
        return rows

    def _publish_offerings(
        self,
        offerings: list[dict[str, Any]],
        coverage: list[dict[str, Any]],
        years: list[int],
    ) -> None:
        coverage_by_scope = {
            coverage_key(entry): coverage_is_complete(entry) for entry in coverage
        }
        gaps = [entry for entry in coverage if not coverage_is_complete(entry)]
        self.report.coverage_gaps = gaps
        if gaps:
            raise CoverageGapError(
                f"{len(gaps)} coverage entries are incomplete; no offering "
                "writes were performed",
                self.report,
            )

        existing = self._fetch_offerings(years)
        offering_diff = collection_diff(
            offerings,
            existing,
            key_fn=offering_key,
            fields={
                "credits": ("credits", "creditsSnapshot", "credits_snapshot"),
                "weeklyHours": (
                    "weeklyHours",
                    "weeklyHoursSnapshot",
                    "weekly_hours_snapshot",
                    "weekly_hours",
                ),
                "courseType": ("courseType", "course_type"),
            },
            allow_delete=True,
        )

        deletable: list[dict[str, Any]] = []
        for row in offering_diff.deleted:
            scope = offering_term_key(row)
            if coverage_by_scope.get(scope, False):
                deletable.append(row)
            else:
                self.report.blocked_scopes.append(self._scope_payload(row))

        desired_by_key = {offering_key(row): row for row in offerings}
        existing_by_key = {offering_key(row): row for row in existing}
        nested_deletes = 0
        for key, desired in desired_by_key.items():
            current = existing_by_key.get(key)
            if current is None or not is_active(current):
                continue
            nested_deletes += nested_diff(desired, current).delete_count

        delete_count = len(deletable) + nested_deletes
        active_total = active_counts(existing)
        ratio = (delete_count / active_total) if active_total else 0.0
        if (
            delete_count > MAX_DELETES_ABSOLUTE
            or (active_total > 0 and ratio > MAX_DELETE_RATIO)
            or (active_total == 0 and delete_count > 0)
        ):
            raise DeleteGuardrailError(
                "offering delete diff exceeds the safe threshold: "
                f"{delete_count} deletes over {active_total} active rows "
                f"({ratio:.2%}); limit is {MAX_DELETES_ABSOLUTE} absolute or "
                f"{MAX_DELETE_RATIO:.0%}",
                self.report,
            )

        stats = self.report.stats("offerings")
        stats.inserted += len(offering_diff.inserted)
        stats.restored += len(offering_diff.restored)
        stats.updated += len(offering_diff.updated)
        stats.deleted += len(deletable)
        stats.unchanged += offering_diff.unchanged

        self._publish_professors(offerings, existing)

        if self.dry_run:
            self._record_nested_stats(desired_by_key, existing_by_key)
            return

        current_by_key = dict(existing_by_key)
        if offering_diff.inserted or offering_diff.restored:
            responses = self.client.post_batches(
                "/offerings",
                [
                    self._offering_payload(row)
                    for row in offering_diff.inserted + offering_diff.restored
                ],
            )
            for batch_response in responses:
                rows = (
                    [batch_response]
                    if isinstance(batch_response, dict)
                    else batch_response
                    if isinstance(batch_response, list)
                    else []
                )
                for row in rows:
                    if isinstance(row, dict):
                        current_by_key[offering_key(row)] = row
        for item in offering_diff.updated:
            self.client.patch(
                f"/offerings/{item['id']}",
                self._offering_update_payload(item["payload"]),
            )
        for row in deletable:
            self.client.delete(f"/offerings/{row['id']}")

        self._apply_offering_children(desired_by_key, current_by_key)

    @staticmethod
    def _scope_payload(row: dict[str, Any]) -> dict[str, Any]:
        scope = offering_term_key(row)
        return {
            "campus": scope[0],
            "unit": scope[1],
            "term": {"year": scope[2], "modality": scope[3], "period": scope[4]},
        }

    def _record_nested_stats(
        self,
        desired_by_key: dict[tuple[str, str, str, int, str, int], dict[str, Any]],
        existing_by_key: dict[tuple[str, str, str, int, str, int], dict[str, Any]],
    ) -> None:
        for key, desired in desired_by_key.items():
            current = existing_by_key.get(key)
            if current is None or not is_active(current):
                groups = self.report.stats("offeringGroups")
                professors = self.report.stats("offeringGroupProfessors")
                meetings = self.report.stats("offeringMeetings")
                groups.inserted += len(desired["groups"])
                professors.inserted += sum(
                    len(group["professors"]) for group in desired["groups"]
                )
                meetings.inserted += sum(
                    len(group["meetings"]) for group in desired["groups"]
                )
                continue
            self._record_nested_plan(nested_diff(desired, current))

    def _record_nested_plan(self, plan) -> None:
        groups = self.report.stats("offeringGroups")
        groups.inserted += len(plan.group_inserts)
        groups.restored += len(plan.group_restores)
        groups.updated += len(plan.group_updates)
        groups.deleted += len(plan.group_deletes)
        professors = self.report.stats("offeringGroupProfessors")
        professors.inserted += sum(len(items) for items in plan.professor_adds.values())
        professors.deleted += sum(
            len(items) for items in plan.professor_removes.values()
        )
        meetings = self.report.stats("offeringMeetings")
        meetings.inserted += sum(len(items) for items in plan.meeting_adds.values())
        meetings.updated += sum(
            len(items) for items in plan.meeting_updates.values()
        )
        meetings.deleted += sum(
            len(items) for items in plan.meeting_removes.values()
        )

    def _apply_offering_children(
        self,
        desired_by_key: dict[tuple[str, str, str, int, str, int], dict[str, Any]],
        current_by_key: dict[tuple[str, str, str, int, str, int], dict[str, Any]],
    ) -> None:
        for key, desired in desired_by_key.items():
            current = current_by_key.get(key)
            if current is None or not is_active(current):
                continue
            offering_id = current.get("id")
            if offering_id is None:
                continue
            plan = nested_diff(desired, current)
            self._record_nested_plan(plan)
            groups_path = f"/offerings/{offering_id}/groups"
            desired_groups = {
                group_key(group): group for group in desired["groups"]
            }

            created_codes = set()
            creates: list[dict[str, Any]] = []
            for group_payload in plan.group_inserts + plan.group_restores:
                code = group_payload["code"]
                group = desired_groups.get(code, {})
                creates.append(
                    {
                        "groupCode": str(code),
                        "groupType": group_payload["type"],
                        "capacity": group_payload["capacity"],
                        "professors": [
                            {"fullName": professor["fullName"]}
                            for professor in group.get("professors", [])
                        ],
                        "meetings": [
                            meeting_payload(meeting)
                            for meeting in group.get("meetings", [])
                        ],
                    }
                )
                created_codes.add(code)
            if creates:
                self.client.post_batches(groups_path, creates)

            for update in plan.group_updates:
                self.client.patch(
                    f"{groups_path}/{update['code']}",
                    {
                        "groupType": update["payload"]["type"],
                        "capacity": update["payload"]["capacity"],
                    },
                )
            for delete in plan.group_deletes:
                self.client.delete(f"{groups_path}/{delete['code']}")

            for code, items in plan.professor_adds.items():
                if items and code not in created_codes:
                    self.client.post_batches(
                        f"{groups_path}/{code}/professors", items
                    )
            for code, items in plan.professor_removes.items():
                if items and code not in created_codes:
                    self.client.delete_batches(
                        f"{groups_path}/{code}/professors", items
                    )

            for code in sorted(
                set(plan.meeting_adds)
                | set(plan.meeting_updates)
                | set(plan.meeting_removes)
            ):
                if code in created_codes:
                    continue
                group = desired_groups.get(code, {})
                self.client.put(
                    f"{groups_path}/{code}/meetings",
                    [
                        meeting_payload(meeting)
                        for meeting in group.get("meetings", [])
                    ],
                )

    @staticmethod
    def _offering_payload(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "course": row["course"],
            "campus": row["campus"],
            "unit": row["unit"],
            "year": row["term"]["year"],
            "modality": row["term"]["modality"],
            "period": row["term"]["period"],
            "credits": row["credits"],
            "weeklyHours": row["weeklyHours"],
            "courseType": row["courseType"],
            "groups": [
                {
                    "groupCode": str(group["code"]),
                    "groupType": group["type"],
                    "capacity": group.get("capacity", 0),
                    "professors": [
                        {"fullName": professor["fullName"]}
                        for professor in group.get("professors", [])
                    ],
                    "meetings": [
                        meeting_payload(meeting)
                        for meeting in group.get("meetings", [])
                    ],
                }
                for group in row.get("groups", [])
            ],
        }

    @staticmethod
    def _offering_update_payload(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "credits": row["credits"],
            "weeklyHours": row["weeklyHours"],
            "courseType": row["courseType"],
        }
