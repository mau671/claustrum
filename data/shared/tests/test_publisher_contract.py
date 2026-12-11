"""Publisher contract: slug-prefixed paths, snapshot slug check, payloads."""

from __future__ import annotations

import unittest
from typing import Any

from claustrum_publisher.client import ApiError
from claustrum_publisher.publisher import Publisher
from claustrum_publisher.publisher import UniversityMismatchError


class FakeClient:
    def __init__(self, collections: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.collections = collections or {}
        self.writes: list[tuple[str, str, Any]] = []
        self.gets: list[tuple[str, dict[str, Any] | None]] = []
        self.fail_get_paths: set[str] = set()

    def get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self.gets.append((path, dict(params) if params else None))
        if path in self.fail_get_paths:
            raise ApiError("GET", path, 500, "boom")
        rows = self.collections.get(path, [])
        if params and "limit" in params:
            offset = int(params.get("offset", 0))
            rows = rows[offset : offset + int(params["limit"])]
        return [dict(row) for row in rows]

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


def _professor_docs(*names: str) -> list[dict[str, Any]]:
    return [{"groups": [{"professors": [{"fullName": name} for name in names]}]}]


class ProfessorCatalogTests(unittest.TestCase):
    """Existing professors are resolved via GET /professors (paginated)."""

    def test_existing_active_professors_skip_posts(self) -> None:
        client = FakeClient(
            {
                "/universities/itcr/professors": [
                    {"fullName": "ANA", "active": True},
                    {"fullName": "LUIS", "active": True},
                ]
            }
        )
        publisher = Publisher(client, university="itcr")
        # No existing offerings at all (interrupted previous run): the
        # catalog GET alone must prevent re-POSTing known professors.
        publisher._publish_professors(_professor_docs("ANA", "LUIS"), [])
        posts = [w for w in client.writes if w[1] == "/universities/itcr/professors"]
        self.assertEqual(posts, [])
        stats = publisher.report.stats("professors")
        self.assertEqual((stats.inserted, stats.restored, stats.unchanged), (0, 0, 2))
        prof_gets = [(p, params) for p, params in client.gets if p.endswith("/professors")]
        self.assertEqual(len(prof_gets), 1)
        self.assertEqual(prof_gets[0][1]["includeInactive"], "true")
        self.assertEqual(prof_gets[0][1]["limit"], 500)
        self.assertEqual(prof_gets[0][1]["offset"], 0)

    def test_professor_catalog_paginates_beyond_first_page(self) -> None:
        rows = [
            {"fullName": f"P{i:04d}", "active": True} for i in range(501)
        ]
        client = FakeClient({"/universities/itcr/professors": rows})
        publisher = Publisher(client, university="itcr")
        publisher._publish_professors(_professor_docs("P0000", "P0500"), [])
        posts = [w for w in client.writes if w[1] == "/universities/itcr/professors"]
        self.assertEqual(posts, [])
        offsets = [
            params["offset"]
            for path, params in client.gets
            if path.endswith("/professors") and params
        ]
        self.assertEqual(offsets, [0, 500])
        self.assertEqual(publisher.report.stats("professors").unchanged, 2)

    def test_inactive_catalog_professor_is_restored_via_get(self) -> None:
        client = FakeClient(
            {
                "/universities/itcr/professors": [
                    {"fullName": "ANA", "active": False},
                    {"fullName": "LUIS", "active": True},
                ]
            }
        )
        publisher = Publisher(client, university="itcr")
        publisher._publish_professors(_professor_docs("ANA", "LUIS"), [])
        posts = [
            payload
            for _kind, path, payload in client.writes
            if path == "/universities/itcr/professors"
        ]
        self.assertEqual(posts, [[{"fullName": "ANA"}]])
        stats = publisher.report.stats("professors")
        self.assertEqual((stats.inserted, stats.restored, stats.unchanged), (0, 1, 1))

    def test_get_failure_falls_back_to_offerings_and_records_it(self) -> None:
        client = FakeClient()
        client.fail_get_paths = {"/universities/itcr/professors"}
        publisher = Publisher(client, university="itcr")
        existing_offerings = [
            {
                "isActive": True,
                "groups": [
                    {
                        "isActive": True,
                        "professors": [{"fullName": "ANA", "isActive": True}],
                    }
                ],
            }
        ]
        publisher._publish_professors(_professor_docs("ANA"), existing_offerings)
        posts = [w for w in client.writes if w[1] == "/universities/itcr/professors"]
        self.assertEqual(posts, [])
        fallbacks = [
            entry
            for entry in publisher.report.failed_writes
            if str(entry.get("reason", "")).startswith("professor_catalog_fallback")
            and entry.get("method") == "GET"
        ]
        self.assertEqual(len(fallbacks), 1)
        self.assertEqual(publisher.report.stats("professors").unchanged, 1)

    def test_dry_run_still_reads_catalog_and_writes_nothing(self) -> None:
        client = FakeClient({"/universities/itcr/professors": []})
        publisher = Publisher(client, university="itcr", dry_run=True)
        publisher._publish_professors(_professor_docs("ANA"), [])
        self.assertEqual(client.writes, [])
        self.assertTrue(
            any(path.endswith("/professors") for path, _ in client.gets)
        )
        self.assertEqual(publisher.report.stats("professors").inserted, 1)


if __name__ == "__main__":
    unittest.main()
