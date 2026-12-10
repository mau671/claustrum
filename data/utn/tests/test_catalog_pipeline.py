"""Catalog coverage, pipeline state and CLI env-failure tests."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claustrum_publisher.publisher import PublishReport
from typer.testing import CliRunner

from src.app.cli import app
from src.domains.catalog.processors import CatalogExtraction
from src.domains.catalog.processors import build_catalog_coverage
from src.domains.catalog.processors import process_academic_period
from src.domains.catalog.processors import process_academic_unit
from src.domains.registry import CampusRecord
from src.domains.registry import ModalityRecord
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.registry import TermRecord
from src.domains.registry import UnitRecord
from src.workflows import pipeline


def _registry() -> Registry:
    return Registry(
        year=2027,
        campuses=[CampusRecord(code="CENTRAL", name="SEDE CENTRAL", units=["ISW"])],
        units=[UnitRecord(code="ISW", name="SOFTWARE", campuses=["CENTRAL"])],
        modalities=[ModalityRecord(code="CUATRIMESTRE", name="CUATRIMESTRE", periods=3)],
        terms=[
            TermRecord(key=TermKey(year=2027, modality="CUATRIMESTRE", period=1))
        ],
        ficha_units={"https://www.utn.ac.cr/content/isw": "ISW"},
    )


class CatalogCoverageTests(unittest.TestCase):
    def test_unit_relations_and_period(self) -> None:
        units, relations = process_academic_unit(_registry())
        self.assertEqual(units, [{"code": "ISW", "name": "SOFTWARE"}])
        self.assertEqual(
            relations,
            [{"unit": "ISW", "unitName": "SOFTWARE", "campus": "CENTRAL"}],
        )
        modalities, terms = process_academic_period(_registry())
        self.assertEqual(modalities[0]["code"], "CUATRIMESTRE")
        self.assertEqual(modalities[0]["periods"], 3)
        self.assertEqual(terms[0]["period"], 1)

    def test_coverage_manifest_failures(self) -> None:
        extraction = CatalogExtraction(
            diagnostics={"phrase_requirements": 2},
            failed_draws=[
                {"unit": "ISW", "externalPlanId": "B06-2025", "error": "boom"}
            ],
        )
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "carreras").mkdir(parents=True)
            (raw / "carreras" / "fichas.json").write_text(
                json.dumps(
                    [
                        {
                            "url": "https://www.utn.ac.cr/content/isw",
                            "title": "SOFTWARE",
                            "campus_codes": ["CENTRAL"],
                            "plan_urls": ["https://www.utn.ac.cr/a.pdf"],
                        },
                        {
                            "url": "https://www.utn.ac.cr/content/otra",
                            "title": "OTRA",
                            "campus_codes": [],
                            "plan_urls": [],
                        },
                    ]
                ),
                encoding="utf-8",
            )
            manifest = build_catalog_coverage(raw, _registry(), extraction)
        self.assertFalse(manifest["complete"])
        self.assertFalse(manifest["unit_campuses_complete"])
        self.assertFalse(manifest["study_plan_listings_complete"])
        self.assertFalse(manifest["plan_draws_complete"])
        self.assertEqual(
            manifest["failed_plan_draws"][0]["externalPlanId"], "B06-2025"
        )
        self.assertIn("ISW", manifest["incomplete_units"])
        self.assertEqual(manifest["plan_diagnostics"]["phrase_requirements"], 2)


class PipelineStateTests(unittest.TestCase):
    def test_state_complete_partial_and_skip(self) -> None:
        partial = PublishReport()
        partial.blocked_scopes.append(
            {"campus": "CENTRAL", "reason": "delete_guardrail"}
        )
        self.assertFalse(pipeline._report_is_complete(partial))
        self.assertTrue(pipeline._report_is_complete(PublishReport()))
        payload = pipeline.state_payload("abc", complete=True, report=partial)
        self.assertFalse(payload["complete"])
        self.assertEqual(payload["university"], "utn")

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "last-published.json"
            with mock.patch.object(pipeline, "STATE_PATH", state_path):
                pipeline._write_state("abc", complete=False, report=partial)
                stored = json.loads(state_path.read_text())
            self.assertFalse(stored["complete"])
            self.assertFalse(pipeline._should_skip(stored, "abc"))
        self.assertTrue(pipeline._should_skip({"snapshotSha256": "abc"}, "abc"))
        self.assertFalse(
            pipeline._should_skip(
                {"snapshotSha256": "abc", "complete": True}, "abc", force=True
            )
        )

    def test_merge_existing_courses_catalog_precedence(self) -> None:
        merged = pipeline._merge_existing_courses(
            [{"code": "ISW-121", "name": "CATALOG", "defaultCredits": 3, "defaultWeeklyHours": 0}],
            [
                {"code": "ISW-121", "name": "OLD", "defaultCredits": 1},
                {"code": "CB-001", "name": "BIOLOGIA", "default_credits": 4},
            ],
        )
        by_code = {row["code"]: row for row in merged}
        self.assertEqual(by_code["ISW-121"]["name"], "CATALOG")
        self.assertEqual(by_code["CB-001"]["defaultCredits"], 4)


class CliTests(unittest.TestCase):
    def test_help_lists_options(self) -> None:
        result = CliRunner().invoke(app, ["--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("--force-deletes", result.output)
        self.assertIn("--dry-run", result.output)
        self.assertIn("--year", result.output)

    def test_missing_env_fails_cleanly(self) -> None:
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("API_BASE_URL", "CLAUSTRUM_API_KEY", "CLAUSTRUM_API_KEY_UTN", "CLAUSTRUM_UNIVERSITY")
        }
        with mock.patch.dict(os.environ, env, clear=True):
            result = CliRunner().invoke(app, ["--year", "2027", "--dry-run"])
        self.assertEqual(result.exit_code, 1)
        output = result.output or ""
        stderr = getattr(result, "stderr", "") or ""
        self.assertIn("API_BASE_URL", output + stderr)


if __name__ == "__main__":
    unittest.main()
