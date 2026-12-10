"""Shared-publisher contract tests for the UNA snapshot shapes."""

from __future__ import annotations

import unittest
from typing import Any

from claustrum_publisher.publisher import Publisher
from claustrum_publisher.publisher import UniversityMismatchError

PREFIX = "/universities/una"
UNIT_CODE = "escuela-de-informatica"


class FakeClient:
    def __init__(
        self, collections: dict[str, list[dict[str, Any]]] | None = None
    ) -> None:
        self.collections = collections or {}
        self.writes: list[tuple[str, str, Any]] = []

    def get_list(
        self, path: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return [dict(row) for row in self.collections.get(path, [])]

    def post_batches(
        self, path: str, items: list[Any], batch_size: int = 200
    ) -> list[Any]:
        self.writes.append(("POST_BATCH", path, items))
        return [items]

    def post(self, path: str, payload: Any) -> Any:
        self.writes.append(("POST", path, payload))
        return payload

    def patch(self, path: str, payload: Any) -> Any:
        self.writes.append(("PATCH", path, payload))
        return payload

    def patch_batches(self, path: str, items: list[Any]) -> list[Any]:
        self.writes.append(("PATCH_BATCH", path, items))
        return [items]

    def put(self, path: str, payload: Any) -> Any:
        self.writes.append(("PUT", path, payload))
        return payload

    def delete(self, path: str, payload: Any = None) -> Any:
        self.writes.append(("DELETE", path, payload))
        return payload

    def delete_batches(self, path: str, items: list[Any]) -> None:
        self.writes.append(("DELETE_BATCH", path, items))

    def close(self) -> None:
        return None


def catalog_snapshot(
    university: str = "una",
    *,
    plans: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "generatedAt": "2026-01-01T00:00:00Z",
        "snapshotSha256": "",
        "university": university,
        "registry": {
            "campuses": [{"code": "HO", "name": "CAMPUS OMAR DENGO", "units": [UNIT_CODE]}],
            "modalities": [{"code": "CICLO", "name": "CICLO", "periods": 2}],
        },
        "terms": [{"year": 2026, "modality": "CICLO", "period": 1, "events": []}],
        "catalog": {
            "courses": [
                {
                    "code": "EIF401",
                    "name": "INGENIERIA DE SISTEMAS II",
                    "defaultCredits": 4,
                    "defaultWeeklyHours": 8,
                }
            ],
            "plans": plans or [],
            "unitCampuses": [
                {"unit": UNIT_CODE, "unitName": "ESCUELA DE INFORMATICA", "campus": "HO"}
            ],
        },
        "offerings": [],
        "coverage": [],
    }


class UnaPublisherPathTests(unittest.TestCase):
    def test_writes_carry_the_una_prefix(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="una")
        publisher.publish_catalog(catalog_snapshot())
        paths = [path for _, path, _ in client.writes]
        self.assertTrue(paths)
        for path in paths:
            self.assertTrue(path.startswith(f"{PREFIX}/"), f"unprefixed: {path}")
        self.assertIn(f"{PREFIX}/modalities", paths)

    def test_snapshot_from_another_university_aborts(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="una")
        with self.assertRaises(UniversityMismatchError):
            publisher.publish_catalog(catalog_snapshot(university="itcr"))
        self.assertEqual(client.writes, [])


class UnaPlanPayloadTests(unittest.TestCase):
    def _plan(self, modality: str | None = "CICLO") -> dict[str, Any]:
        return {
            "unit": UNIT_CODE,
            "externalPlanId": "13581-bach-informatica",
            "name": "INGENIERIA EN SISTEMAS DE INFORMACION",
            "modality": modality,
            "academicDegree": "BACHILLERATO UNIVERSITARIO",
            "firstLevel": 1,
            "campuses": ["HO"],
            "levels": [],
            "relations": [],
        }

    def test_plan_payload_uses_string_external_id_and_modality(self) -> None:
        payload = Publisher._plan_payload(self._plan())
        self.assertEqual(payload["externalPlanId"], "13581-bach-informatica")
        self.assertIsInstance(payload["externalPlanId"], str)
        self.assertEqual(payload["modality"], "CICLO")

    def test_plan_without_modality_is_never_created(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="una")
        report = publisher.publish_catalog(
            catalog_snapshot(plans=[self._plan(modality=None)])
        )
        self.assertTrue(
            any(
                str(entry.get("reason", "")).startswith("missing_modality")
                for entry in report.failed_writes
            )
        )
        self.assertFalse(
            any(
                kind == "POST_BATCH" and path.endswith("/studyplans")
                for kind, path, _ in client.writes
            )
        )


class UnaOfferingPayloadTests(unittest.TestCase):
    def test_group_number_is_numeric_and_capacity_defaults_to_zero(self) -> None:
        payload = Publisher._offering_payload(
            {
                "course": "EIF401",
                "campus": "HO",
                "unit": UNIT_CODE,
                "term": {"year": 2026, "modality": "CICLO", "period": 1},
                "credits": 4,
                "weeklyHours": 8,
                "courseType": "TEORIA Y LABORATORIO",
                "groups": [
                    {
                        "code": "01",
                        "type": "REGULAR",
                        "professors": [{"fullName": "PRISCILLA CARRANZA"}],
                        "meetings": [
                            {
                                "weekday": 1,
                                "startsAt": "13:00",
                                "endsAt": "17:10",
                                "classroom": None,
                            }
                        ],
                    }
                ],
            }
        )
        group = payload["groups"][0]
        self.assertEqual(group["groupNumber"], 1)
        self.assertIsInstance(group["groupNumber"], int)
        # The group carries no capacity in this snapshot: the shared
        # publisher defaults the wire field to 0.
        self.assertEqual(group["capacity"], 0)


if __name__ == "__main__":
    unittest.main()
