"""Unit tests for publisher diff rules and parsing normalisation."""

from __future__ import annotations

import unittest

from claustrum_publisher.diff import active_counts
from claustrum_publisher.diff import collection_diff
from claustrum_publisher.diff import coverage_is_complete
from claustrum_publisher.diff import coverage_key
from claustrum_publisher.diff import group_code
from claustrum_publisher.diff import nested_diff
from claustrum_publisher.diff import offering_key
from claustrum_publisher.snapshot import snapshot_sha256
from claustrum_publisher.text import is_placeholder_professor_name
from claustrum_publisher.text import normalize_academic_degree
from claustrum_publisher.text import normalize_classroom
from claustrum_publisher.text import normalize_group_type
from claustrum_publisher.text import weekday_from_name


class GroupCodeTests(unittest.TestCase):
    def test_padding_is_collapsed_to_int(self) -> None:
        self.assertEqual(group_code("01"), 1)
        self.assertEqual(group_code("001"), 1)
        self.assertEqual(group_code(1), 1)
        self.assertEqual(group_code("020"), 20)
        self.assertEqual(group_code("gr1"), 1)
        self.assertEqual(group_code("G01"), 1)

    def test_non_numeric_is_preserved(self) -> None:
        self.assertEqual(group_code("A1B2"), "A1B2")


class NormalizationTests(unittest.TestCase):
    def test_weekday_mapping_accepts_accents_and_plain_text(self) -> None:
        self.assertEqual(weekday_from_name("MIÉRCOLES"), 3)
        self.assertEqual(weekday_from_name("MIERCOLES"), 3)
        self.assertEqual(weekday_from_name("Sábado"), 6)
        self.assertIsNone(weekday_from_name("FERIADO"))

    def test_group_type_aliases(self) -> None:
        self.assertEqual(normalize_group_type("Corriente"), "REGULAR")
        self.assertEqual(
            normalize_group_type("Trabajo final de graduación (TFG)"),
            "TRABAJO FINAL DE GRADUACIÓN",
        )
        self.assertEqual(normalize_group_type("Nuevo tipo"), "NUEVO TIPO")

    def test_classroom_padding(self) -> None:
        self.assertEqual(normalize_classroom("A-4"), "A-004")
        self.assertEqual(normalize_classroom("UTN-603"), "UTN-603")
        self.assertIsNone(normalize_classroom("NO DISPONIBLE"))
        self.assertIsNone(normalize_classroom(""))

    def test_academic_degree_aliases(self) -> None:
        self.assertEqual(
            normalize_academic_degree("Bachillerato"),
            "BACHILLERATO UNIVERSITARIO",
        )
        self.assertEqual(normalize_academic_degree("DOctorado académico"), "DOCTORADO ACADÉMICO")
        self.assertEqual(normalize_academic_degree("Otro"), "NO OTORGA")

    def test_placeholder_professors(self) -> None:
        self.assertTrue(is_placeholder_professor_name("Sin profesor asignado"))
        self.assertFalse(is_placeholder_professor_name("PEREZ ANA"))


class CollectionDiffTests(unittest.TestCase):
    FIELDS = {
        "name": ("name",),
        "credits": ("credits", "default_credits"),
    }

    def test_insert_update_restore_and_delete(self) -> None:
        desired = [
            {"code": "AE", "name": "ESCUELA A", "credits": 4},
            {"code": "MA", "name": "ESCUELA M", "credits": 3},
            {"code": "CI", "name": "ESCUELA C", "credits": 3},
        ]
        existing = [
            {"id": 1, "code": "AE", "name": "OLD", "credits": 4, "isActive": True},
            {"id": 2, "code": "MA", "name": "ESCUELA M", "credits": 3, "isActive": True},
            {"id": 3, "code": "CI", "name": "ESCUELA C", "credits": 3, "isActive": False},
            {"id": 4, "code": "ZZ", "name": "OLD UNIT", "credits": 2, "isActive": True},
        ]

        diff = collection_diff(
            desired,
            existing,
            key_fn=lambda row: row["code"],
            fields=self.FIELDS,
            allow_delete=True,
        )

        self.assertEqual([row["code"] for row in diff.inserted], [])
        self.assertEqual([row["id"] for row in diff.updated], [1])
        self.assertEqual([row["code"] for row in diff.restored], ["CI"])
        self.assertEqual([row["code"] for row in diff.deleted], ["ZZ"])
        self.assertEqual(diff.unchanged, 1)

    def test_courses_and_professors_are_never_deleted(self) -> None:
        diff = collection_diff(
            [],
            [{"id": 1, "code": "AE1219", "isActive": True}],
            key_fn=lambda row: row["code"],
            fields={"name": ("name",)},
            allow_delete=False,
        )
        self.assertEqual(diff.deleted, [])
        self.assertEqual([row["code"] for row in diff.not_seen], ["AE1219"])


class OfferingDiffTests(unittest.TestCase):
    def test_offering_natural_key_ignores_ids(self) -> None:
        row = {
            "id": 99,
            "course": "AE1219",
            "campus": "CA",
            "unit": "AE",
            "term": {"year": 2026, "modality": "S", "period": 2},
        }
        self.assertEqual(
            offering_key(row, university="itcr"),
            ("itcr", "AE1219", "CA", "AE", 2026, "S", 2),
        )

    def test_nested_diff_has_no_delete_when_unknown_group_types(self) -> None:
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
                    "professors": [{"fullName": "PEREZ ANA"}],
                    "meetings": [
                        {
                            "weekday": 3,
                            "startsAt": "13:00",
                            "endsAt": "15:50",
                            "classroom": "A4-04",
                        }
                    ],
                }
            ],
        }
        existing = {
            "id": 1,
            "groups": [
                {
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 30,
                    "professors": [{"fullName": "PEREZ ANA"}],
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
        plan = nested_diff(desired, existing)
        self.assertEqual(plan.group_inserts, [])
        self.assertEqual(plan.group_deletes, [])
        self.assertEqual(plan.group_updates[0]["payload"]["capacity"], 35)
        self.assertEqual(plan.meeting_adds, {})
        self.assertEqual(plan.delete_count, 0)

    def test_nested_diff_detects_removals(self) -> None:
        desired = {
            "groups": [
                {
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 35,
                    "professors": [{"fullName": "ANA"}],
                    "meetings": [],
                }
            ]
        }
        existing = {
            "groups": [
                {
                    "code": 1,
                    "type": "REGULAR",
                    "capacity": 35,
                    "professors": [{"fullName": "ANA"}, {"fullName": "LUIS"}],
                    "meetings": [],
                },
                {"code": 2, "type": "LAB", "capacity": 10, "professors": [], "meetings": []},
            ]
        }
        plan = nested_diff(desired, existing)
        self.assertEqual(plan.group_deletes, [{"groupNumber": 2}])
        self.assertEqual(plan.professor_removes, {1: [{"fullName": "LUIS"}]})
        self.assertEqual(plan.delete_count, 2)

    def test_active_counts_include_nested_rows(self) -> None:
        rows = [
            {
                "isActive": True,
                "groups": [
                    {
                        "isActive": True,
                        "professors": [{"fullName": "A"}],
                        "meetings": [{"weekday": 1}],
                    }
                ],
            }
        ]
        self.assertEqual(active_counts(rows), 4)


class CoverageAndSnapshotTests(unittest.TestCase):
    def test_coverage_key_and_complete(self) -> None:
        entry = {
            "university": "itcr",
            "term": {"year": 2026, "modality": "S", "period": 2},
            "campus": "CA",
            "unit": "AE",
            "complete": True,
        }
        self.assertEqual(coverage_key(entry), ("itcr", "CA", "AE", 2026, "S", 2))
        self.assertTrue(coverage_is_complete(entry))
        self.assertFalse(coverage_is_complete({**entry, "complete": False}))

    def test_snapshot_hash_is_stable_and_excludes_itself(self) -> None:
        snapshot = {
            "generatedAt": "2026-01-01T00:00:00Z",
            "snapshotSha256": "",
            "university": "itcr",
            "registry": {"campuses": [], "modalities": []},
            "terms": [],
            "catalog": {"courses": [], "plans": [], "unitCampuses": []},
            "offerings": [],
            "coverage": [],
        }
        digest = snapshot_sha256(snapshot)
        snapshot["snapshotSha256"] = digest
        self.assertEqual(snapshot_sha256(snapshot), digest)
        self.assertEqual(len(digest), 64)
        snapshot["generatedAt"] = "2027-02-03T04:05:06Z"
        self.assertEqual(snapshot_sha256(snapshot), digest)


class InactiveLeafDiffTests(unittest.TestCase):
    def test_inactive_professor_links_and_meetings_are_not_removals(self) -> None:
        desired = {
            "groups": [
                {
                    "code": 1,
                    "type": "teorico",
                    "capacity": 20,
                    "professors": [{"fullName": "PROF A"}],
                    "meetings": [
                        {
                            "weekday": 1,
                            "startsAt": "08:00",
                            "endsAt": "10:00",
                            "classroom": "A1",
                        }
                    ],
                }
            ]
        }
        current = {
            "groups": [
                {
                    "code": 1,
                    "type": "teorico",
                    "capacity": 20,
                    "active": True,
                    "professors": [
                        {"fullName": "PROF A", "active": True, "linkActive": True},
                        {"fullName": "PROF B", "active": True, "linkActive": False},
                    ],
                    "meetings": [
                        {
                            "weekday": 1,
                            "startsAt": "08:00",
                            "endsAt": "10:00",
                            "classroom": "A1",
                            "active": True,
                        },
                        {
                            "weekday": 2,
                            "startsAt": "08:00",
                            "endsAt": "10:00",
                            "classroom": "A1",
                            "active": False,
                        },
                    ],
                }
            ]
        }
        plan = nested_diff(desired, current)
        self.assertEqual(plan.professor_removes, {})
        self.assertEqual(plan.meeting_removes, {})


if __name__ == "__main__":
    unittest.main()
