"""Flexible-plan (00008 Estudios Universitarios) tests."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.domains.catalog.processors import build_catalog_coverage
from src.domains.registry import CampusRecord, Registry
from src.domains.study_plan.flexible_sources import (
    build_flexible_plan_00008,
    parse_flexible_plan_text,
)
from src.domains.study_plan.processors import process_study_plans

FIXTURES = Path(__file__).parent / "fixtures"


def _registry() -> Registry:
    return Registry(
        year=2026,
        campuses=[
            CampusRecord(code="01", name="SAN JOSÉ", units=["ECSH"]),
            CampusRecord(code="34", name="HEREDIA", units=["ECSH"]),
        ],
        units=[],
        modalities=[],
        terms=[],
    )


class FlexiblePlanParserTests(unittest.TestCase):
    def test_official_text_composition(self) -> None:
        text = (FIXTURES / "estudios_universitarios_text.txt").read_text(
            encoding="utf-8"
        )
        spec = parse_flexible_plan_text(text)
        self.assertEqual(spec["total_credits"], 120)
        self.assertEqual(spec["humanidades_credits"], 18)
        self.assertEqual(spec["per_school_credits"], 30)
        self.assertEqual(len(spec["courses"]), 16)
        ciclo_i = [c for c in spec["courses"] if c["ciclo"] == 1]
        ciclo_ii = [c for c in spec["courses"] if c["ciclo"] == 2]
        self.assertEqual(len(ciclo_i), 9)
        self.assertEqual(len(ciclo_ii), 7)
        self.assertIn("05442", {c["code"] for c in ciclo_i})


class FlexiblePlanBuilderTests(unittest.TestCase):
    def test_plan_shape_and_courses(self) -> None:
        courses: dict = {}
        diagnostics: dict = {}
        plan = build_flexible_plan_00008(_registry(), courses, diagnostics)
        self.assertEqual(plan["externalPlanId"], "00008")
        self.assertEqual(plan["unit"], "ECSH")
        self.assertEqual(plan["modality"], "C")
        self.assertEqual(plan["academicDegree"], "BACHILLERATO UNIVERSITARIO")
        self.assertEqual(plan["sourceRoute"], "flexible-plan")
        self.assertEqual(plan["campuses"], ["01", "34"])
        self.assertEqual(len(plan["levels"]), 3)
        self.assertEqual(len(plan["levels"][0]["courses"]), 9)
        self.assertEqual(len(plan["levels"][1]["courses"]), 7)
        self.assertEqual(plan["levels"][2]["courses"], [])
        self.assertIn("102", plan["levels"][2]["label"])
        self.assertEqual(len(courses), 16)
        self.assertEqual(diagnostics["flexible_elective_block"], 1)

    def test_emitted_in_process_study_plans(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            (raw_dir / "planes").mkdir()
            (raw_dir / "planes" / "planes_manifest.json").write_text(
                json.dumps([]), encoding="utf-8"
            )
            _courses, plans, diagnostics = process_study_plans(
                raw_dir, _registry()
            )
            self.assertEqual(len(plans), 1)
            self.assertEqual(plans[0]["externalPlanId"], "00008")
            self.assertEqual(diagnostics["flexible_plan_codes"], ["00008"])
            self.assertEqual(diagnostics["plans_by_route"], {"flexible-plan": 1})

    def test_coverage_not_failed_draw(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            (raw_dir / "planes").mkdir()
            (raw_dir / "planes" / "planes_manifest.json").write_text(
                json.dumps(
                    [
                        {
                            "school": "ECSH",
                            "url": "https://ecsh.uned.ac.cr/estudios-universitarios",
                            "kind": "career",
                            "route": "captcha",
                            "status": "captcha",
                            "career_code": "00008",
                            "error": "captcha/html-requests",
                        },
                        {
                            "school": "ECSH",
                            "url": "https://ecsh.uned.ac.cr/otra",
                            "kind": "career",
                            "route": "captcha",
                            "status": "captcha",
                            "career_code": "00103",
                            "error": "captcha/html-requests",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            coverage = build_catalog_coverage(raw_dir, _registry())
            failed_codes = {
                entry.get("career_code") for entry in coverage["failed_plan_draws"]
            }
            # 00008 is evidenced as flexible, not a failed draw; 00103 stays.
            self.assertNotIn("00008", failed_codes)
            self.assertEqual(len(coverage["flexible_plans"]), 1)
            self.assertEqual(
                coverage["flexible_plans"][0]["sourceRoute"], "flexible-plan"
            )
            kinds = {w["kind"] for w in coverage["warnings"]}
            self.assertIn("flexible_elective_block", kinds)


if __name__ == "__main__":
    unittest.main()
