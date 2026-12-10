"""Scoped natural keys, group canonicalisation and snapshot hashing."""

from __future__ import annotations

import unittest

from claustrum_publisher.diff import campus_key
from claustrum_publisher.diff import coverage_key
from claustrum_publisher.diff import course_key
from claustrum_publisher.diff import external_plan_id
from claustrum_publisher.diff import group_code
from claustrum_publisher.diff import group_key
from claustrum_publisher.diff import offering_key
from claustrum_publisher.diff import offering_term_key
from claustrum_publisher.snapshot import build_snapshot
from claustrum_publisher.snapshot import snapshot_sha256
from claustrum_publisher.text import canonical_group_code
from claustrum_publisher.text import group_code_as_int


class ScopedKeyTests(unittest.TestCase):
    def test_same_code_in_different_universities_does_not_collide(self) -> None:
        campus_row = {"code": "CA", "name": "CENTRAL"}
        self.assertNotEqual(
            campus_key(campus_row, university="itcr"),
            campus_key(campus_row, university="ucr"),
        )
        self.assertEqual(campus_key(campus_row, university="itcr"), ("itcr", "CA"))

        course_row = {"code": "MA101", "name": "CALCULO"}
        self.assertNotEqual(
            course_key(course_row, university="itcr"),
            course_key(course_row, university="ucr"),
        )

        offering_row = {
            "course": "MA101",
            "campus": "CA",
            "unit": "MA",
            "term": {"year": 2026, "modality": "S", "period": 1},
        }
        self.assertNotEqual(
            offering_key(offering_row, university="itcr"),
            offering_key(offering_row, university="ucr"),
        )
        self.assertEqual(
            offering_term_key(offering_row, university="ucr"),
            ("ucr", "CA", "MA", 2026, "S", 1),
        )

        coverage = {
            "term": {"year": 2026, "modality": "S", "period": 1},
            "campus": "CA",
            "unit": "MA",
            "complete": True,
        }
        self.assertNotEqual(
            coverage_key(coverage, university="itcr"),
            coverage_key(coverage, university="ucr"),
        )

    def test_university_field_on_row_scopes_the_key(self) -> None:
        row = {"code": "CA", "university": "utn"}
        self.assertEqual(campus_key(row), ("utn", "CA"))


class GroupCanonicalisationTests(unittest.TestCase):
    def test_prefixed_and_padded_groups_collapse_to_int(self) -> None:
        self.assertEqual(canonical_group_code("gr1"), 1)
        self.assertEqual(canonical_group_code("001"), 1)
        self.assertEqual(canonical_group_code("G01"), 1)
        self.assertEqual(canonical_group_code("01"), 1)
        self.assertEqual(canonical_group_code(1), 1)
        self.assertIsInstance(canonical_group_code("gr1"), int)

    def test_interleaved_groups_stay_strings_for_the_processor(self) -> None:
        self.assertEqual(canonical_group_code("A1B2"), "A1B2")
        self.assertEqual(group_code("A1B2"), "A1B2")

    def test_group_key_reads_group_number_as_int(self) -> None:
        self.assertEqual(group_key({"groupNumber": "001"}), 1)
        self.assertEqual(group_key({"code": "gr1"}), 1)
        self.assertEqual(group_key({"groupNumber": 3}), 3)

    def test_group_code_as_int_rejects_interleaved(self) -> None:
        self.assertEqual(group_code_as_int("G01"), 1)
        with self.assertRaises(ValueError):
            group_code_as_int("A1B2")


class ExternalPlanIdTests(unittest.TestCase):
    def test_external_plan_id_is_always_a_string(self) -> None:
        value = external_plan_id({"externalPlanId": 412})
        self.assertEqual(value, "412")
        self.assertIsInstance(value, str)
        self.assertEqual(external_plan_id({"externalPlanId": "B06-2025"}), "B06-2025")

    def test_missing_external_plan_id_raises(self) -> None:
        with self.assertRaises(ValueError):
            external_plan_id({"name": "SIN ID"})


class SnapshotUniversityTests(unittest.TestCase):
    def _snapshot(self, university: str) -> dict:
        return build_snapshot(
            university=university,
            campuses=[{"code": "CA", "name": "CENTRAL", "units": ["AE"]}],
            modalities=[{"code": "S", "name": "SEMESTRAL", "periods": 2}],
            terms=[{"year": 2026, "modality": "S", "period": 1, "events": []}],
            courses=[],
            plans=[],
            unit_campuses=[],
            offerings=[],
            coverage=[],
        )

    def test_university_field_is_in_snapshot_and_hash(self) -> None:
        snapshot = self._snapshot("itcr")
        self.assertEqual(snapshot["university"], "itcr")
        self.assertEqual(snapshot["snapshotSha256"], snapshot_sha256(snapshot))
        other = self._snapshot("ucr")
        self.assertNotEqual(snapshot["snapshotSha256"], other["snapshotSha256"])


if __name__ == "__main__":
    unittest.main()
