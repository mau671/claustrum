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


class CampusPayloadTests(unittest.TestCase):
    def test_campus_create_payload_never_carries_units(self) -> None:
        # CampusCreate (Writes.ts) is {code, name, universityId?, main?}:
        # sending the snapshot's embedded ``units`` would be excess baggage
        # even if the schema tolerates it. The unit-campus relation goes
        # through its own replace PUT endpoint.
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        publisher.publish_catalog(catalog_snapshot())
        campus_posts = [
            payload
            for kind, path, payload in client.writes
            if path == "/universities/itcr/campuses" and kind.startswith("POST")
        ]
        self.assertTrue(campus_posts)
        for batch in campus_posts:
            for row in batch:
                self.assertEqual(set(row), {"code", "name"})


class ModalityPeriodsGuardTests(unittest.TestCase):
    def test_modalities_without_valid_periods_are_skipped_and_counted(self) -> None:
        snapshot = catalog_snapshot()
        snapshot["registry"]["modalities"] = [
            {"code": "S", "name": "SEMESTRAL", "periods": 2},
            {"code": "X", "name": "ROTA", "periods": 0},
            {"code": "Y", "name": "SIN DATOS"},
            {"code": "Z", "name": "TEXTO", "periods": "bad"},
        ]
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        report = publisher.publish_catalog(snapshot)
        modality_posts = [
            payload
            for _kind, path, payload in client.writes
            if path == "/universities/itcr/modalities"
        ]
        self.assertEqual(
            modality_posts,
            [[{"code": "S", "name": "SEMESTRAL", "periodsPerYear": 2}]],
        )
        skipped = [
            entry
            for entry in report.failed_writes
            if str(entry.get("reason", "")).startswith("invalid_modality_periods")
        ]
        self.assertEqual(len(skipped), 3)
        self.assertEqual({entry["item"] for entry in skipped}, {"X", "Y", "Z"})
        self.assertFalse(report.is_fully_complete())


class ReplaceGuardTests(unittest.TestCase):
    def test_codes_put_guard_is_200_and_sends_nothing_oversized(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        stats = publisher.report.stats("unitCampuses")
        with self.assertRaises(ValueError):
            publisher._replace_codes(
                stats,
                "/universities/itcr/academicunits/AE/campuses",
                {f"C{i}" for i in range(201)},
                set(),
            )
        self.assertEqual(client.writes, [])
        publisher._replace_codes(
            stats,
            "/universities/itcr/academicunits/AE/campuses",
            {f"C{i}" for i in range(200)},
            set(),
        )
        self.assertEqual(len(client.writes), 1)
        self.assertEqual(client.writes[0][0], "PUT")
        self.assertEqual(len(client.writes[0][2]), 200)

    def test_collection_replace_guard_is_2000(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="itcr")
        stats = publisher.report.stats("studyPlanLevelCourses")
        with self.assertRaises(ValueError):
            publisher._replace_collection(
                stats,
                "/universities/itcr/x",
                [{"code": f"C{i}"} for i in range(2001)],
                [],
                key_fn=lambda row: row["code"],
                value_fn=lambda row: (),
            )
        self.assertEqual(client.writes, [])
        publisher._replace_collection(
            stats,
            "/universities/itcr/x",
            [{"code": f"C{i}"} for i in range(2000)],
            [],
            key_fn=lambda row: row["code"],
            value_fn=lambda row: (),
        )
        self.assertEqual(len(client.writes[0][2]), 2000)


class OversizedMeetingsTests(unittest.TestCase):
    def test_meetings_over_200_converge_additively_without_replace_put(self) -> None:
        desired_meetings = [
            {
                "weekday": (i % 7) + 1,
                "startsAt": f"{i // 7:02d}:00",
                "endsAt": f"{(i // 7) + 1:02d}:00",
                "classroom": "A-001",
            }
            for i in range(201)
        ]
        old_meeting = {"weekday": 7, "startsAt": "23:58", "endsAt": "23:59", "classroom": "OLD"}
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
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 35,
                    "active": True,
                    "professors": [],
                    "meetings": [old_meeting],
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
                    "professors": [],
                    "meetings": desired_meetings,
                }
            ],
        }
        snapshot = catalog_snapshot()
        snapshot["offerings"] = [desired]
        snapshot["coverage"] = [
            {
                "university": "itcr",
                "term": {"year": 2026, "modality": "S", "period": 2},
                "campus": "CA",
                "unit": "AE",
                "complete": True,
            }
        ]
        client = FakeClient({"/universities/itcr/offerings": [existing]})
        publisher = Publisher(client, university="itcr")
        publisher.publish_offering(snapshot)

        meetings_path = "/universities/itcr/offerings/10/groups/1/meetings"
        puts = [w for w in client.writes if w[0] == "PUT" and w[1] == meetings_path]
        self.assertEqual(puts, [])
        posts = [payload for kind, path, payload in client.writes if path == meetings_path and kind.startswith("POST")]
        posted = [row for batch in posts for row in batch]
        self.assertEqual(len(posted), 201)
        self.assertTrue(all(len(batch) <= 200 for batch in posts))
        deletes = [
            payload
            for kind, path, payload in client.writes
            if path == meetings_path and kind.startswith("DELETE")
        ]
        removed = [row for batch in deletes for row in (batch if isinstance(batch, list) else [batch])]
        self.assertEqual(
            removed, [{"weekday": 7, "startsAt": "23:58", "endsAt": "23:59"}]
        )


if __name__ == "__main__":
    unittest.main()
