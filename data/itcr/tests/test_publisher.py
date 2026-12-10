"""Publisher orchestration tests using an in-memory API client."""

from __future__ import annotations

import unittest
from typing import Any

from claustrum_publisher.publisher import Publisher

PREFIX = "/universities/itcr"


class FakeClient:
    def __init__(self, collections: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.collections = collections or {}
        self.writes: list[tuple[str, str, Any]] = []

    def get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return [dict(row) for row in self.collections.get(path, [])]

    def post_batches(
        self, path: str, items: list[dict[str, Any]], batch_size: int = 200
    ) -> list[Any]:
        self.writes.append(("POST_BATCH", path, items))
        return [items]

    def post(self, path: str, payload: Any) -> Any:
        self.writes.append(("POST", path, payload))
        return payload

    def patch(self, path: str, payload: Any) -> Any:
        self.writes.append(("PATCH", path, payload))
        return payload

    def patch_batches(self, path: str, items: list[dict[str, Any]]) -> list[Any]:
        self.writes.append(("PATCH_BATCH", path, items))
        return [items]

    def put(self, path: str, payload: Any) -> Any:
        self.writes.append(("PUT", path, payload))
        return payload

    def delete(self, path: str, payload: Any = None) -> Any:
        self.writes.append(("DELETE", path, payload))
        return payload

    def delete_batches(self, path: str, items: list[dict[str, Any]]) -> None:
        self.writes.append(("DELETE_BATCH", path, items))

    def close(self) -> None:
        return None


def catalog_snapshot(*, coverage: list[dict[str, Any]] | None = None, offerings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "generatedAt": "2026-01-01T00:00:00Z",
        "snapshotSha256": "",
        "university": "itcr",
        "registry": {
            "campuses": [{"code": "CA", "name": "CENTRAL", "units": ["AE"]}],
            "modalities": [{"code": "S", "periods": 2}],
        },
        "terms": [{"year": 2026, "modality": "S", "period": 1, "events": []}],
        "catalog": {
            "courses": [
                {
                    "code": "AE1219",
                    "name": "ADMINISTRACION",
                    "defaultCredits": 4,
                    "defaultWeeklyHours": 11,
                }
            ],
            "plans": [],
            "unitCampuses": [{"unit": "AE", "unitName": "ESCUELA", "campus": "CA"}],
        },
        "offerings": offerings or [],
        "coverage": coverage or [],
    }


class PublisherCatalogTests(unittest.TestCase):
    def test_catalog_is_published_in_dependency_order(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="itcr", dry_run=False)
        publisher.publish_catalog(catalog_snapshot())

        paths = [path for _, path, _ in client.writes]
        self.assertEqual(
            paths,
            [
                f"{PREFIX}/campuses",
                f"{PREFIX}/academicunits",
                f"{PREFIX}/modalities",
                f"{PREFIX}/terms",
                f"{PREFIX}/courses",
                f"{PREFIX}/academicunits/AE/campuses",
            ],
        )
        self.assertEqual(client.writes[0][2][0]["code"], "CA")
        self.assertEqual(client.writes[1][2][0]["name"], "ESCUELA")
        self.assertEqual(client.writes[2][2][0]["periodsPerYear"], 2)
        self.assertEqual(client.writes[4][2][0]["code"], "AE1219")
        self.assertEqual(client.writes[5][2], ["CA"])


class PublisherGuardrailTests(unittest.TestCase):
    def test_incomplete_coverage_skips_scope_without_writes(self) -> None:
        coverage = [
            {
                "term": {"year": 2026, "modality": "S", "period": 2},
                "campus": "CA",
                "unit": "AE",
                "complete": False,
            }
        ]
        client = FakeClient()
        publisher = Publisher(client, university="itcr", dry_run=False)
        report = publisher.publish_offering(catalog_snapshot(coverage=coverage))
        self.assertEqual(client.writes, [])
        self.assertEqual(len(report.coverage_gaps), 1)
        self.assertTrue(report.blocked_scopes)
        self.assertEqual(report.blocked_scopes[0]["reason"], "incomplete_coverage")
        self.assertFalse(report.is_fully_complete())

    def test_massive_nested_delete_blocked_per_scope_without_writes(self) -> None:
        coverage = [
            {
                "term": {"year": 2026, "modality": "S", "period": 2},
                "campus": "CA",
                "unit": "AE",
                "complete": True,
            }
        ]
        desired = {
            "course": "AE1219",
            "campus": "CA",
            "unit": "AE",
            "term": {"year": 2026, "modality": "S", "period": 2},
            "credits": 4,
            "weeklyHours": 11,
            "courseType": "CURSO UNICO",
            "groups": [
                {
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 35,
                    "professors": [],
                    "meetings": [],
                }
            ],
        }
        existing = {
            "id": 1,
            "course": "AE1219",
            "campus": "CA",
            "unit": "AE",
            "term": {"year": 2026, "modality": "S", "period": 2},
            "credits": 4,
            "weeklyHours": 11,
            "courseType": "CURSO UNICO",
            "groups": [
                {"code": code, "type": "REGULAR", "capacity": 1, "professors": [], "meetings": []}
                for code in range(1, 61)
            ],
        }
        client = FakeClient({f"{PREFIX}/offerings": [existing]})
        publisher = Publisher(client, university="itcr", dry_run=False)
        report = publisher.publish_offering(
            catalog_snapshot(coverage=coverage, offerings=[desired])
        )
        deletes = [w for w in client.writes if w[0].startswith("DELETE")]
        self.assertEqual(deletes, [])
        self.assertTrue(
            any(e["reason"] == "delete_guardrail" for e in report.blocked_scopes)
        )
        self.assertFalse(report.is_fully_complete())

    def test_dry_run_computes_without_writing(self) -> None:
        coverage = [
            {
                "term": {"year": 2026, "modality": "S", "period": 2},
                "campus": "CA",
                "unit": "AE",
                "complete": True,
            }
        ]
        desired = {
            "course": "AE1219",
            "campus": "CA",
            "unit": "AE",
            "term": {"year": 2026, "modality": "S", "period": 2},
            "credits": 4,
            "weeklyHours": 11,
            "courseType": "CURSO UNICO",
            "groups": [],
        }
        client = FakeClient()
        publisher = Publisher(client, university="itcr", dry_run=True)
        report = publisher.publish_offering(
            catalog_snapshot(coverage=coverage, offerings=[desired])
        )
        self.assertEqual(client.writes, [])
        self.assertEqual(report.resources["offerings"].inserted, 1)


class PublisherCatalogPlanTests(unittest.TestCase):
    def test_plan_children_use_nested_natural_key_contracts(self) -> None:
        snapshot = catalog_snapshot()
        snapshot["catalog"]["plans"] = [
            {
                "unit": "AE",
                "externalPlanId": "412",
                "name": "INGENIERIA",
                "modality": "S",
                "academicDegree": "BACHILLERATO UNIVERSITARIO",
                "firstLevel": 1,
                "campuses": ["CA"],
                "levels": [
                    {
                        "number": 1,
                        "label": "NIVEL 1",
                        "courses": [
                            {
                                "code": "AE1219",
                                "credits": 4,
                                "weeklyHours": 11,
                                "sortOrder": 0,
                            }
                        ],
                    }
                ],
                "relations": [
                    {"from": "AE1219", "to": "MA1001", "type": "PREREQUISITE"}
                ],
            }
        ]
        client = FakeClient()
        publisher = Publisher(client, university="itcr", dry_run=False)
        publisher.publish_catalog(snapshot)

        writes = {(kind, path): payload for kind, path, payload in client.writes}
        self.assertEqual(
            writes[("POST_BATCH", f"{PREFIX}/academicunits/AE/studyplans")][0][
                "externalPlanId"
            ],
            "412",
        )
        self.assertEqual(
            writes[("POST_BATCH", f"{PREFIX}/academicunits/AE/studyplans")][0][
                "modality"
            ],
            "S",
        )
        self.assertEqual(
            writes[("POST_BATCH", f"{PREFIX}/academicunits/AE/studyplans")][0][
                "firstLevelNumber"
            ],
            1,
        )
        self.assertEqual(
            writes[("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/campuses")],
            ["CA"],
        )
        self.assertEqual(
            writes[("POST_BATCH", f"{PREFIX}/academicunits/AE/studyplans/412/levels")],
            [{"levelNumber": 1, "levelLabel": "NIVEL 1"}],
        )
        self.assertEqual(
            writes[
                (
                    "PUT",
                    f"{PREFIX}/academicunits/AE/studyplans/412/levels/1/courses",
                )
            ],
            [
                {
                    "courseCode": "AE1219",
                    "credits": 4,
                    "weeklyHours": 11,
                    "sortOrder": 0,
                }
            ],
        )
        self.assertEqual(
            writes[("PUT", f"{PREFIX}/academicunits/AE/studyplans/412/relations")],
            [
                {
                    "fromCourseCode": "AE1219",
                    "toCourseCode": "MA1001",
                    "relationType": "PREREQUISITE",
                }
            ],
        )


class PublisherOfferingApplyTests(unittest.TestCase):
    def test_nested_offering_payloads_match_the_public_contract(self) -> None:
        coverage = [
            {
                "term": {"year": 2026, "modality": "S", "period": 2},
                "campus": "CA",
                "unit": "AE",
                "complete": True,
            }
        ]
        existing = {
            "id": 10,
            "course": "AE1219",
            "campus": "CA",
            "unit": "AE",
            "term": {"year": 2026, "modality": "S", "period": 2},
            "credits": 4,
            "weeklyHours": 11,
            "courseType": "CURSO UNICO",
            "active": True,
            "groups": [
                {
                    "id": 100,
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 30,
                    "active": True,
                    "professors": [{"fullName": "ANA"}],
                    "meetings": [
                        {
                            "weekday": 3,
                            "startsAt": "13:00:00",
                            "endsAt": "15:50:00",
                            "classroom": "A4-04",
                        }
                    ],
                }
            ],
        }
        desired = {
            "course": "AE1219",
            "campus": "CA",
            "unit": "AE",
            "term": {"year": 2026, "modality": "S", "period": 2},
            "credits": 4,
            "weeklyHours": 11,
            "courseType": "CURSO UNICO",
            "groups": [
                {
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 35,
                    "professors": [{"fullName": "ANA"}, {"fullName": "LUIS"}],
                    "meetings": [
                        {
                            "weekday": 3,
                            "startsAt": "13:00",
                            "endsAt": "15:50",
                            "classroom": "A4-05",
                        }
                    ],
                },
                {
                    "code": 3,
                    "type": "LABORATORIO",
                    "capacity": 12,
                    "professors": [{"fullName": "LUIS"}],
                    "meetings": [],
                },
            ],
        }
        client = FakeClient({f"{PREFIX}/offerings": [existing]})
        publisher = Publisher(client, university="itcr", dry_run=False)
        publisher.publish_offering(
            catalog_snapshot(coverage=coverage, offerings=[desired])
        )

        writes = {(kind, path): payload for kind, path, payload in client.writes}
        self.assertEqual(
            writes[("PATCH", f"{PREFIX}/offerings/10/groups/1")],
            {"groupType": "REGULAR", "capacity": 35},
        )
        self.assertEqual(
            writes[("POST_BATCH", f"{PREFIX}/offerings/10/groups/1/professors")],
            [{"fullName": "LUIS"}],
        )
        self.assertEqual(
            writes[("PUT", f"{PREFIX}/offerings/10/groups/1/meetings")],
            [
                {
                    "weekday": 3,
                    "startsAt": "13:00",
                    "endsAt": "15:50",
                    "classroom": "A4-05",
                }
            ],
        )
        created = writes[("POST_BATCH", f"{PREFIX}/offerings/10/groups")]
        self.assertEqual(created[0]["groupNumber"], 3)
        self.assertIsInstance(created[0]["groupNumber"], int)
        self.assertEqual(created[0]["groupType"], "LABORATORIO")
        self.assertEqual(created[0]["professors"], [{"fullName": "LUIS"}])


if __name__ == "__main__":
    unittest.main()
