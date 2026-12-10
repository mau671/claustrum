"""Per-scope independence tests for the ITCR publisher."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from src.app.cli import app
from src.domains.catalog.processors import build_catalog_coverage
from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.models import ScheduleOutcome
from src.domains.offering.processors import process_offerings
from src.domains.registry import CampusRecord
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.registry import UnitRecord
from claustrum_publisher.client import ApiError
from claustrum_publisher.publisher import PublishReport
from claustrum_publisher.publisher import Publisher
from src.workflows import pipeline
from typer.testing import CliRunner

PREFIX = "/universities/itcr"


class ScopeFakeClient:
    def __init__(self, collections: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.collections = collections or {}
        self.writes: list[tuple[str, str, Any]] = []
        self._next_id = 1000
        self.batch_fail_paths: set[str] = set()
        self.post_fail_courses: set[str] = set()
        self.post_fail_group_codes: set[str] = set()
        self.post_fail_plan_ids: set[str] = set()
        self.post_fail_level_numbers: set[int] = set()
        self.offering_batch_hook: Any = None
        self.offering_post_hook: Any = None

    def _next(self) -> int:
        self._next_id += 1
        return self._next_id

    def get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return copy.deepcopy(self.collections.get(path, []))

    def post_batches(
        self, path: str, items: list[dict[str, Any]], batch_size: int = 200
    ) -> list[Any]:
        self.writes.append(("POST_BATCH", path, copy.deepcopy(items)))
        if path in self.batch_fail_paths:
            raise ApiError("POST", path, 400, "poison batch")
        if path == f"{PREFIX}/offerings" and self.offering_batch_hook is not None:
            return self.offering_batch_hook(items)
        if path == f"{PREFIX}/offerings":
            rows = [
                {**item, "id": self._next(), "active": True, "groups": item.get("groups", [])}
                for item in items
            ]
            return [rows]
        return [items]

    def post(self, path: str, payload: Any) -> Any:
        self.writes.append(("POST", path, copy.deepcopy(payload)))
        if isinstance(payload, dict):
            if payload.get("course") in self.post_fail_courses:
                raise ApiError("POST", path, 400, "poison offering")
            if path.endswith("/groups") and str(payload.get("groupNumber")) in self.post_fail_group_codes:
                raise ApiError("POST", path, 400, "poison group")
            if path.endswith("/studyplans") and payload.get("externalPlanId") in self.post_fail_plan_ids:
                raise ApiError("POST", path, 400, "poison plan")
            if path.endswith("/levels") and payload.get("levelNumber") in self.post_fail_level_numbers:
                raise ApiError("POST", path, 400, "poison level")
        if path == f"{PREFIX}/offerings" and self.offering_post_hook is not None:
            return self.offering_post_hook(payload)
        if path == f"{PREFIX}/offerings" and isinstance(payload, dict):
            return {
                **payload,
                "id": self._next(),
                "active": True,
                "groups": payload.get("groups", []),
            }
        return payload

    def patch(self, path: str, payload: Any) -> Any:
        self.writes.append(("PATCH", path, copy.deepcopy(payload)))
        return payload

    def patch_batches(self, path: str, items: list[dict[str, Any]]) -> list[Any]:
        self.writes.append(("PATCH_BATCH", path, copy.deepcopy(items)))
        return [items]

    def put(self, path: str, payload: Any) -> Any:
        self.writes.append(("PUT", path, copy.deepcopy(payload)))
        return payload

    def delete(self, path: str, payload: Any = None) -> Any:
        self.writes.append(("DELETE", path, copy.deepcopy(payload)))
        return payload

    def delete_batches(self, path: str, items: list[dict[str, Any]]) -> None:
        self.writes.append(("DELETE_BATCH", path, copy.deepcopy(items)))

    def close(self) -> None:
        return None

    def writes_for(self, kind: str, path: str) -> list[Any]:
        return [payload for k, p, payload in self.writes if k == kind and p == path]


def offering(
    course: str,
    campus: str = "CA",
    unit: str = "AE",
    *,
    period: int = 2,
    groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "course": course,
        "campus": campus,
        "unit": unit,
        "term": {"year": 2026, "modality": "S", "period": period},
        "credits": 4,
        "weeklyHours": 11,
        "courseType": "CURSO UNICO",
        "groups": groups if groups is not None else [],
    }


def group(code: int, *, capacity: int = 35, professors=None, meetings=None) -> dict[str, Any]:
    return {
        "code": code,
        "type": "REGULAR",
        "capacity": capacity,
        "professors": professors or [],
        "meetings": meetings or [],
    }


def snapshot(
    *,
    offerings: list[dict[str, Any]] | None = None,
    coverage: list[dict[str, Any]] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    snap: dict[str, Any] = {
        "generatedAt": "2026-01-01T00:00:00Z",
        "snapshotSha256": "",
        "university": "itcr",
        "registry": {
            "campuses": [{"code": "CA", "name": "CENTRAL", "units": ["AE"]}],
            "modalities": [{"code": "S", "periods": 2}],
        },
        "terms": [{"year": 2026, "modality": "S", "period": 2, "events": []}],
        "catalog": {"courses": [], "plans": [], "unitCampuses": []},
        "offerings": offerings or [],
        "coverage": coverage or [],
    }
    if extra:
        snap.update(extra)
    return snap


def coverage_entry(campus: str, unit: str, *, complete: bool = True) -> dict[str, Any]:
    return {
        "term": {"year": 2026, "modality": "S", "period": 2},
        "campus": campus,
        "unit": unit,
        "complete": complete,
    }


class CompleteVsIncompleteScopeTests(unittest.TestCase):
    def test_complete_scope_applied_incomplete_scope_skipped(self) -> None:
        existing_incomplete = {
            **offering("XX9999", unit="MA"),
            "id": 56,
            "active": True,
            "groups": [],
        }
        client = ScopeFakeClient({f"{PREFIX}/offerings": [existing_incomplete]})
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[
                    offering("AE1219", groups=[group(1)]),
                    offering("MA1001", unit="MA", groups=[group(1)]),
                ],
                coverage=[
                    coverage_entry("CA", "AE", complete=True),
                    coverage_entry("CA", "MA", complete=False),
                ],
            )
        )
        posted = client.writes_for("POST_BATCH", f"{PREFIX}/offerings")
        self.assertEqual(len(posted), 1)
        self.assertEqual([row["course"] for row in posted[0]], ["AE1219"])
        self.assertEqual([w for w in client.writes if w[0].startswith("DELETE")], [])
        self.assertTrue(
            any(
                e.get("reason") == "incomplete_coverage" and e.get("unit") == "MA"
                for e in report.blocked_scopes
            )
        )
        self.assertTrue(report.skipped_scopes)
        self.assertFalse(report.is_fully_complete())

    def test_delete_guardrail_blocks_only_its_scope(self) -> None:
        existing_a = {
            **offering("AE1219", groups=[group(c, capacity=1) for c in range(1, 61)]),
            "id": 10,
            "active": True,
        }
        client = ScopeFakeClient({f"{PREFIX}/offerings": [existing_a]})
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[
                    offering("AE1219", groups=[group(1, capacity=35)]),
                    offering("OT1001", campus="CB", unit="OT", groups=[group(1)]),
                ],
                coverage=[
                    coverage_entry("CA", "AE"),
                    coverage_entry("CB", "OT"),
                ],
            )
        )
        # Other scope inserted.
        posted = client.writes_for("POST_BATCH", f"{PREFIX}/offerings")
        self.assertTrue(any(row["course"] == "OT1001" for batch in posted for row in batch))
        # Guardrail scope: non-delete patch applied, no deletes.
        self.assertEqual(client.writes_for("PATCH", f"{PREFIX}/offerings/10/groups/1"), [{"groupType": "REGULAR", "capacity": 35}])
        self.assertEqual([w for w in client.writes if w[0].startswith("DELETE")], [])
        self.assertTrue(
            any(e.get("reason") == "delete_guardrail" and e.get("unit") == "AE" for e in report.blocked_scopes)
        )

    def test_unknown_scope_applies_non_deletes_without_deleting(self) -> None:
        existing = {
            **offering("AE1219", groups=[group(1, capacity=30), group(2, capacity=10)]),
            "id": 10,
            "active": True,
        }
        client = ScopeFakeClient({f"{PREFIX}/offerings": [existing]})
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[offering("AE1219", groups=[group(1, capacity=35)])],
                coverage=[],  # unknown scope
            )
        )
        self.assertEqual(
            client.writes_for("PATCH", f"{PREFIX}/offerings/10/groups/1"),
            [{"groupType": "REGULAR", "capacity": 35}],
        )
        self.assertEqual([w for w in client.writes if w[0].startswith("DELETE")], [])
        self.assertTrue(
            any(e.get("reason") == "unknown_coverage" for e in report.blocked_scopes)
        )

    def test_force_deletes_bypasses_guardrail(self) -> None:
        existing_a = {
            **offering("AE1219", groups=[group(c, capacity=1) for c in range(1, 61)]),
            "id": 10,
            "active": True,
        }
        client = ScopeFakeClient({f"{PREFIX}/offerings": [existing_a]})
        publisher = Publisher(client, university="itcr", force_deletes=True)
        publisher.publish_offering(
            snapshot(
                offerings=[offering("AE1219", groups=[group(1, capacity=35)])],
                coverage=[coverage_entry("CA", "AE")],
            )
        )
        deletes = [w for w in client.writes if w[0] == "DELETE"]
        self.assertEqual(len(deletes), 59)

    def test_row_diagnostics_suppress_deletes_and_use_addonly_meetings(self) -> None:
        existing = {
            **offering(
                "AE1219",
                groups=[
                    {
                        **group(
                            1,
                            capacity=30,
                            professors=[{"fullName": "ANA"}, {"fullName": "LUIS"}],
                            meetings=[{"weekday": 1, "startsAt": "08:00", "endsAt": "10:00", "classroom": "A-001"}],
                        ),
                        "active": True,
                    }
                ],
            ),
            "id": 10,
            "active": True,
        }
        desired = offering(
            "AE1219",
            groups=[
                group(
                    1,
                    capacity=35,
                    professors=[{"fullName": "ANA"}],
                    meetings=[{"weekday": 3, "startsAt": "13:00", "endsAt": "15:50", "classroom": "A4-05"}],
                )
            ],
        )
        client = ScopeFakeClient({f"{PREFIX}/offerings": [existing]})
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[desired],
                coverage=[coverage_entry("CA", "AE")],
                extra={
                    "offeringDiagnostics": {
                        "by_scope": {
                            "itcr|CA|AE|2026|S|2": {"skipped_invalid_meeting": 1}
                        }
                    }
                },
            )
        )
        self.assertEqual(client.writes_for("PATCH", f"{PREFIX}/offerings/10/groups/1"), [{"groupType": "REGULAR", "capacity": 35}])
        self.assertEqual([w for w in client.writes if w[0].startswith("DELETE")], [])
        self.assertEqual(client.writes_for("PUT", f"{PREFIX}/offerings/10/groups/1/meetings"), [])
        posted_meetings = client.writes_for("POST_BATCH", f"{PREFIX}/offerings/10/groups/1/meetings")
        self.assertTrue(posted_meetings)
        self.assertEqual(posted_meetings[0][0]["weekday"], 3)
        self.assertTrue(
            any(e.get("reason") == "row_diagnostics" for e in report.blocked_scopes)
        )


class BatchIsolationTests(unittest.TestCase):
    def test_poison_offering_batch_retries_individually_and_skips_failed_children(self) -> None:
        client = ScopeFakeClient()
        client.batch_fail_paths = {f"{PREFIX}/offerings"}
        client.post_fail_courses = {"BAD1"}

        def good_post(payload: dict[str, Any]) -> dict[str, Any]:
            return {**payload, "id": 777, "active": True, "groups": []}

        client.offering_post_hook = good_post
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[
                    offering("BAD1", groups=[group(1)]),
                    offering("GOOD1", groups=[group(1)]),
                ],
                coverage=[coverage_entry("CA", "AE")],
            )
        )
        self.assertTrue(any("BAD1" in str(w.get("item")) for w in report.failed_writes))
        # Good offering created individually and its groups were created.
        self.assertTrue(client.writes_for("POST", f"{PREFIX}/offerings"))
        self.assertTrue(client.writes_for("POST_BATCH", f"{PREFIX}/offerings/777/groups"))
        self.assertFalse(report.is_fully_complete())

    def test_poison_group_batch_isolated(self) -> None:
        existing = {
            **offering("AE1219", groups=[group(1, capacity=30)]),
            "id": 10,
            "active": True,
        }
        client = ScopeFakeClient({f"{PREFIX}/offerings": [existing]})
        client.batch_fail_paths = {f"{PREFIX}/offerings/10/groups"}
        client.post_fail_group_codes = {"3"}
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[
                    offering(
                        "AE1219",
                        groups=[group(1, capacity=35), group(2), group(3)],
                    )
                ],
                coverage=[coverage_entry("CA", "AE")],
            )
        )
        individual = client.writes_for("POST", f"{PREFIX}/offerings/10/groups")
        self.assertEqual([row["groupNumber"] for row in individual], [2, 3])
        self.assertTrue(any(w.get("resource") == "offeringGroups" for w in report.failed_writes))
        self.assertEqual(client.writes_for("PATCH", f"{PREFIX}/offerings/10/groups/1"), [{"groupType": "REGULAR", "capacity": 35}])

    def test_response_validation_missing_id_skips_only_that_offering(self) -> None:
        client = ScopeFakeClient()

        def batch_hook(items: list[dict[str, Any]]) -> list[Any]:
            rows = []
            for item in items:
                if item["course"] == "BAD2":
                    rows.append({**item, "groups": []})  # no id
                else:
                    rows.append({**item, "id": 888, "active": True, "groups": []})
            return [rows]

        client.offering_batch_hook = batch_hook
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_offering(
            snapshot(
                offerings=[
                    offering("BAD2", groups=[group(1)]),
                    offering("GOOD2", groups=[group(1)]),
                ],
                coverage=[coverage_entry("CA", "AE")],
            )
        )
        self.assertTrue(
            any("invalid_response" in str(w.get("reason", "")) for w in report.failed_writes)
        )
        self.assertTrue(client.writes_for("POST_BATCH", f"{PREFIX}/offerings/888/groups"))


def catalog_base() -> dict[str, Any]:
    return {
        "generatedAt": "",
        "snapshotSha256": "",
        "university": "itcr",
        "registry": {
            "campuses": [
                {"code": "CA", "name": "CENTRAL", "units": ["AE", "OT"]},
                {"code": "CB", "name": "CARTAGO", "units": ["AE"]},
            ],
            "modalities": [{"code": "S", "periods": 2}],
        },
        "terms": [{"year": 2026, "modality": "S", "period": 1, "events": []}],
        "catalog": {
            "courses": [
                {"code": "AE1219", "name": "ADMIN", "defaultCredits": 4, "defaultWeeklyHours": 11}
            ],
            "plans": [],
            "unitCampuses": [
                {"unit": "AE", "unitName": "ESCUELA", "campus": "CA"},
                {"unit": "AE", "unitName": "ESCUELA", "campus": "CB"},
                {"unit": "OT", "unitName": "OTRA", "campus": "CA"},
            ],
        },
        "offerings": [],
        "coverage": [],
    }


def plan(unit: str, plan_id: str, *, campuses: list[str]) -> dict[str, Any]:
    return {
        "unit": unit,
        "externalPlanId": plan_id,
        "name": "INGENIERIA",
        "modality": "S",
        "academicDegree": "BACHILLERATO UNIVERSITARIO",
        "firstLevel": 1,
        "campuses": campuses,
        "levels": [
            {
                "number": 1,
                "label": "NIVEL 1",
                "courses": [
                    {"code": "AE1219", "credits": 4, "weeklyHours": 11, "sortOrder": 0}
                ],
            }
        ],
        "relations": [{"from": "AE1219", "to": "MA1001", "type": "PREREQUISITE"}],
    }


class CatalogCoverageTests(unittest.TestCase):
    def test_incomplete_unit_listing_uses_union_put(self) -> None:
        snap = catalog_base()
        snap["catalogCoverage"] = {
            "complete": False,
            "unit_campuses_complete": False,
            "failed_unit_listings": [{"campus": "CB", "complete": False}],
        }
        client = ScopeFakeClient(
            {
                f"{PREFIX}/academicunits": [
                    {
                        "code": "AE",
                        "name": "ESCUELA",
                        "campuses": [{"code": "CA"}, {"code": "ZZ"}],
                    },
                    {"code": "OT", "name": "OTRA", "campuses": [{"code": "CA"}]},
                ],
                f"{PREFIX}/campuses": [
                    {"code": "CA", "name": "CENTRAL"},
                    {"code": "CB", "name": "CARTAGO"},
                ],
            }
        )
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_catalog(snap)
        self.assertEqual(client.writes_for("PUT", f"{PREFIX}/academicunits/AE/campuses"), [["CA", "CB", "ZZ"]])
        self.assertEqual(report.stats("unitCampuses").deleted, 0)
        self.assertFalse(report.catalog_complete)

    def test_plan_campuses_union_and_draw_gate(self) -> None:
        existing_plan = {
            "externalPlanId": "412",
            "name": "INGENIERIA",
            "modality": "S",
            "academicDegree": "BACHILLERATO UNIVERSITARIO",
            "campuses": [{"code": "CA"}, {"code": "ZZ"}],
            "levels": [],
            "relations": [],
        }
        # Listing failed for (CB, AE): plan campuses union, content replaced.
        snap = catalog_base()
        snap["catalog"]["plans"] = [plan("AE", "412", campuses=["CA", "CB"])]
        snap["catalogCoverage"] = {
            "complete": False,
            "failed_study_plan_listings": [{"campus": "CB", "unit": "AE", "complete": False}],
        }
        client = ScopeFakeClient({f"{PREFIX}/academicunits/AE/studyplans": [existing_plan]})
        Publisher(client, university="itcr").publish_catalog(snap)
        self.assertEqual(
            client.writes_for("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/campuses"),
            [["CA", "CB", "ZZ"]],
        )
        self.assertTrue(
            client.writes_for("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/levels/1/courses")
        )

        # Draw failed: campuses union only, no level/course/relation replaces.
        snap2 = catalog_base()
        snap2["catalog"]["plans"] = [plan("AE", "412", campuses=["CA", "CB"])]
        snap2["catalogCoverage"] = {
            "complete": False,
            "failed_plan_draws": [{"unit": "AE", "externalPlanId": "412", "complete": False}],
        }
        client2 = ScopeFakeClient({f"{PREFIX}/academicunits/AE/studyplans": [copy.deepcopy(existing_plan)]})
        report2 = Publisher(client2, university="itcr").publish_catalog(snap2)
        self.assertEqual(
            client2.writes_for("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/campuses"),
            [["CA", "CB", "ZZ"]],
        )
        self.assertEqual(
            client2.writes_for("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/levels/1/courses"), []
        )
        self.assertEqual(
            client2.writes_for("POST_BATCH", f"{PREFIX}/academicunits/AE/studyplans/412/levels"), []
        )
        self.assertTrue(
            any(e.get("reason") == "plan_draw_not_fetched" for e in report2.blocked_scopes)
        )

    def test_plan_parent_failure_skips_children_other_unit_continues(self) -> None:
        snap = catalog_base()
        snap["catalog"]["plans"] = [
            plan("AE", "412", campuses=["CA"]),
            plan("OT", "413", campuses=["CA"]),
        ]
        client = ScopeFakeClient()
        client.batch_fail_paths = {f"{PREFIX}/academicunits/AE/studyplans"}
        client.post_fail_plan_ids = {"412"}
        report = Publisher(client, university="itcr").publish_catalog(snap)
        ae_children = [
            w for w in client.writes if w[1].startswith(f"{PREFIX}/academicunits/AE/studyplans/")
        ]
        self.assertEqual(ae_children, [])
        self.assertTrue(
            client.writes_for("PUT", f"{PREFIX}/academicunits/OT/studyplans/413/campuses")
        )
        self.assertTrue(
            client.writes_for("PUT", f"{PREFIX}/academicunits/OT/studyplans/413/levels/1/courses")
        )
        self.assertTrue(report.failed_writes)


    def test_level_failure_skips_its_courses_other_level_continues(self) -> None:
        snap = catalog_base()
        plan_row = plan("AE", "412", campuses=["CA"])
        plan_row["levels"] = [
            {
                "number": 1,
                "label": "NIVEL 1",
                "courses": [{"code": "AE1219", "credits": 4, "weeklyHours": 11, "sortOrder": 0}],
            },
            {
                "number": 2,
                "label": "NIVEL 2",
                "courses": [{"code": "AE1219", "credits": 4, "weeklyHours": 11, "sortOrder": 0}],
            },
        ]
        snap["catalog"]["plans"] = [plan_row]
        client = ScopeFakeClient()
        client.batch_fail_paths = {f"{PREFIX}/academicunits/AE/studyplans/412/levels"}
        client.post_fail_level_numbers = {1}
        report = Publisher(client, university="itcr").publish_catalog(snap)
        self.assertEqual(
            client.writes_for("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/levels/1/courses"), []
        )
        self.assertTrue(
            client.writes_for("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/levels/2/courses")
        )
        self.assertTrue(
            any(w.get("resource") == "studyPlanLevelCourses" for w in report.failed_writes)
        )


class ManifestAndProcessorTests(unittest.TestCase):
    def test_build_catalog_coverage_manifest(self) -> None:
        registry = Registry(
            year=2026,
            campuses=[
                CampusRecord(code="CA", name="CENTRAL", units=["AE"]),
                CampusRecord(code="CB", name="CARTAGO", units=["OT"]),
            ],
            units=[
                UnitRecord(code="AE", name="ESCUELA", campuses=["CA"]),
                UnitRecord(code="OT", name="OTRA", campuses=["CB"]),
            ],
            modalities=[],
            terms=[],
        )
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "academic_unit").mkdir(parents=True)
            (raw / "study_plan").mkdir(parents=True)
            (raw / "academic_unit" / "carga_carreras_json.json").write_text(
                json.dumps({"CA": {"carreras": [{"key": "AE", "data": "ESCUELA"}]}})
            )
            (raw / "study_plan" / "carga_planes_json.json").write_text(
                json.dumps(
                    {
                        "CA_AE": {"campus_code": "CA", "academic_unit_code": "AE", "data": {"planes": []}},
                        "CB_OT": {"campus_code": "CB", "academic_unit_code": "OT", "data": None, "error": "boom"},
                    }
                )
            )
            (raw / "study_plan" / "json_draw_angular.json").write_text(
                json.dumps(
                    {
                        "CA_AE": {
                            "campus_code": "CA",
                            "academic_unit_code": "AE",
                            "plans": [
                                {"external_plan_id": 412, "complete_data": None, "error": "x"},
                                {"external_plan_id": 413, "complete_data": {"niveles": []}},
                            ],
                        }
                    }
                )
            )
            manifest = build_catalog_coverage(raw, registry)
        self.assertFalse(manifest["complete"])
        self.assertEqual([e["campus"] for e in manifest["failed_unit_listings"]], ["CB"])
        self.assertEqual(
            [(e["campus"], e["unit"]) for e in manifest["failed_study_plan_listings"]],
            [("CB", "OT")],
        )
        self.assertEqual([e["externalPlanId"] for e in manifest["failed_plan_draws"]], ["412"])
        self.assertEqual(manifest["incomplete_units"], ["AE", "OT"])

    def test_offering_processor_diagnostics_by_scope(self) -> None:
        registry = Registry(
            year=2026,
            campuses=[CampusRecord(code="CA", name="CENTRAL", units=["AE"])],
            units=[UnitRecord(code="AE", name="ESCUELA", campuses=["CA"])],
            modalities=[],
            terms=[],
        )
        report = OfferingDownloadReport(
            year=2026,
            schedules=[
                ScheduleOutcome(
                    term=TermKey(year=2026, modality="S", period=2),
                    campus="CA",
                    unit="AE",
                    status="saved",
                )
            ],
        )
        rows = [
            {"IDE_MATERIA": "XX9999", "IDE_GRUPO": "01", "NOM_DIA": "LUNES", "HINICIO": "08:00", "HFIN": "10:00"},
            {"IDE_MATERIA": "AE1219", "IDE_GRUPO": "ABC", "NOM_DIA": "LUNES", "HINICIO": "08:00", "HFIN": "10:00"},
            {"IDE_MATERIA": "AE1219", "IDE_GRUPO": "01", "NOM_DIA": "FERIADO", "HINICIO": "08:00", "HFIN": "10:00", "CAPACIDAD": "30"},
            {
                "IDE_MATERIA": "AE1219",
                "IDE_GRUPO": "01",
                "NOM_DIA": "LUNES",
                "HINICIO": "08:00",
                "HFIN": "10:00",
                "AULA": "A-4",
                "NOM_PROFESOR": "ANA",
                "CAPACIDAD": "30",
                "CAN_CREDITOS": "4",
                "TIPO_MATERIA": "CURSO",
                "TIPO_GRUPO": "REGULAR",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            sched = raw / "schedule_guia" / "2026"
            sched.mkdir(parents=True)
            (sched / "CA_AE_2026_S_2.json").write_text(json.dumps(rows))
            _, coverage, diagnostics = process_offerings(
                raw,
                registry,
                report,
                [{"code": "AE1219", "name": "ADMIN", "defaultCredits": 4, "defaultWeeklyHours": 11}],
            )
        self.assertTrue(coverage[0]["complete"])
        self.assertEqual(diagnostics["skipped_unknown_course"], 1)
        self.assertEqual(diagnostics["skipped_invalid_group"], 1)
        self.assertEqual(diagnostics["skipped_invalid_meeting"], 1)
        scoped = diagnostics["by_scope"]["itcr|CA|AE|2026|S|2"]
        self.assertEqual(scoped["skipped_unknown_course"], 1)
        self.assertEqual(scoped["skipped_invalid_group"], 1)
        self.assertEqual(scoped["skipped_invalid_meeting"], 1)
        self.assertEqual(diagnostics["scopes"][0]["campus"], "CA")

    def test_merge_existing_courses_catalog_precedence(self) -> None:
        merged = pipeline._merge_existing_courses(
            [{"code": "AE1219", "name": "CATALOG", "defaultCredits": 4, "defaultWeeklyHours": 11}],
            [
                {"code": "AE1219", "name": "OLD", "defaultCredits": 1},
                {"code": "MA1001", "name": "CALCULO", "default_credits": 4, "weeklyHours": 8},
            ],
        )
        by_code = {row["code"]: row for row in merged}
        self.assertEqual(by_code["AE1219"]["name"], "CATALOG")
        self.assertEqual(by_code["MA1001"]["defaultCredits"], 4)
        self.assertEqual(by_code["MA1001"]["defaultWeeklyHours"], 8)


class StateAndCliTests(unittest.TestCase):
    def test_state_complete_partial_and_skip(self) -> None:
        partial = PublishReport()
        partial.blocked_scopes.append({"campus": "CA", "reason": "delete_guardrail"})
        self.assertFalse(pipeline._report_is_complete(partial))
        self.assertTrue(pipeline._report_is_complete(PublishReport()))
        payload = pipeline.state_payload("abc", complete=True, report=partial)
        self.assertFalse(payload["complete"])
        self.assertEqual(payload["snapshotSha256"], "abc")

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "last-published.json"
            with mock.patch.object(pipeline, "STATE_PATH", state_path):
                pipeline._write_state("abc", complete=False, report=partial)
                stored = json.loads(state_path.read_text())
            self.assertFalse(stored["complete"])
            self.assertFalse(pipeline._should_skip(stored, "abc"))
        self.assertTrue(pipeline._should_skip({"snapshotSha256": "abc"}, "abc"))
        self.assertTrue(
            pipeline._should_skip({"snapshotSha256": "abc", "complete": True}, "abc")
        )
        self.assertFalse(
            pipeline._should_skip(
                {"snapshotSha256": "abc", "complete": True}, "abc", force=True
            )
        )

    def test_cli_partial_success_exits_1_and_force_deletes_option_exists(self) -> None:
        runner = CliRunner()
        help_result = runner.invoke(app, ["--help"])
        self.assertEqual(help_result.exit_code, 0)
        self.assertIn("--force-deletes", help_result.output)

        report = PublishReport()
        report.snapshot_sha256 = "deadbeef"
        report.blocked_scopes.append(
            {"campus": "CA", "unit": "AE", "term": {"year": 2026, "modality": "S", "period": 2}, "reason": "delete_guardrail"}
        )
        with mock.patch("src.app.cli.run", return_value=report) as run_mock:
            result = runner.invoke(app, ["--year", "2026", "--force-deletes"])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("partial", result.output.lower())
        _, kwargs = run_mock.call_args
        self.assertTrue(kwargs.get("force_deletes"))


if __name__ == "__main__":
    unittest.main()
