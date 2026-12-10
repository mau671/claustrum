"""Publisher contract: slug-prefixed paths, snapshot slug check, payloads."""

from __future__ import annotations

import unittest
from typing import Any

from claustrum_publisher.publisher import Publisher
from claustrum_publisher.publisher import UniversityMismatchError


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


def catalog_snapshot(university: str = "itcr") -> dict[str, Any]:
    return {
        "generatedAt": "2026-01-01T00:00:00Z",
        "snapshotSha256": "",
        "university": university,
        "registry": {
            "campuses": [{"code": "CA", "name": "CENTRAL", "units": ["AE"]}],
            "modalities": [{"code": "S", "name": "SEMESTRAL", "periods": 2}],
        },
        "terms": [{"year": 2026, "modality": "S", "period": 1, "events": []}],
        "catalog": {
            "courses": [],
            "plans": [],
            "unitCampuses": [{"unit": "AE", "unitName": "ESCUELA", "campus": "CA"}],
        },
        "offerings": [],
        "coverage": [],
    }


class PublisherPathTests(unittest.TestCase):
    def test_all_writes_carry_the_university_prefix(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        publisher.publish_catalog(catalog_snapshot())
        paths = [path for _, path, _ in client.writes]
        self.assertTrue(paths)
        for path in paths:
            self.assertTrue(
                path.startswith("/universities/itcr/"), f"unprefixed path: {path}"
            )
        self.assertIn("/universities/itcr/modalities", paths)
        modalities = next(
            payload for kind, path, payload in client.writes if path.endswith("/modalities")
        )
        self.assertEqual(
            modalities, [{"code": "S", "name": "SEMESTRAL", "periodsPerYear": 2}]
        )

    def test_snapshot_from_another_university_aborts(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        with self.assertRaises(UniversityMismatchError):
            publisher.publish_catalog(catalog_snapshot(university="ucr"))
        with self.assertRaises(UniversityMismatchError):
            publisher.publish_offering(catalog_snapshot(university="ucr"))
        self.assertEqual(client.writes, [])


class PlanPayloadTests(unittest.TestCase):
    def test_plan_payload_uses_string_external_id_and_modality(self) -> None:
        payload = Publisher._plan_payload(
            {
                "externalPlanId": 412,
                "name": "INGENIERIA",
                "modality": "S",
                "academicDegree": "BACHILLERATO UNIVERSITARIO",
                "firstLevel": 1,
            }
        )
        self.assertEqual(payload["externalPlanId"], "412")
        self.assertIsInstance(payload["externalPlanId"], str)
        self.assertEqual(payload["modality"], "S")

    def test_plan_without_modality_is_never_created(self) -> None:
        snapshot = catalog_snapshot()
        snapshot["catalog"]["plans"] = [
            {
                "unit": "AE",
                "externalPlanId": "412",
                "name": "INGENIERIA",
                "modality": None,
                "academicDegree": "BACHILLERATO UNIVERSITARIO",
                "firstLevel": 1,
                "campuses": ["CA"],
                "levels": [],
                "relations": [],
            }
        ]
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_catalog(snapshot)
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


class OfferingPayloadTests(unittest.TestCase):
    def test_offering_payload_group_number_is_numeric(self) -> None:
        payload = Publisher._offering_payload(
            {
                "course": "AE1219",
                "campus": "CA",
                "unit": "AE",
                "term": {"year": 2026, "modality": "S", "period": 2},
                "credits": 4,
                "weeklyHours": 11,
                "courseType": "CURSO UNICO",
                "groups": [
                    {
                        "code": "003",
                        "type": "LABORATORIO",
                        "capacity": 12,
                        "professors": [],
                        "meetings": [],
                    }
                ],
            }
        )
        self.assertEqual(payload["groups"][0]["groupNumber"], 3)
        self.assertIsInstance(payload["groups"][0]["groupNumber"], int)
        self.assertNotIn("groupCode", payload["groups"][0])


if __name__ == "__main__":
    unittest.main()
