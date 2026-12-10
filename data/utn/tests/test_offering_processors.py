"""Offering processor tests: unit resolution, coverage, wrong period."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.domains.offering.models import GuiaCampusOutcome
from src.domains.offering.models import GuiaDownloadReport
from src.domains.offering.processors import build_unit_indexes
from src.domains.offering.processors import course_prefix
from src.domains.offering.processors import process_offerings
from src.domains.offering.processors import resolve_unit
from src.domains.registry import CampusRecord
from src.domains.registry import ModalityRecord
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.registry import TermRecord
from src.domains.registry import UnitRecord


def _registry(year: int = 2027) -> Registry:
    return Registry(
        year=year,
        campuses=[
            CampusRecord(code="CENTRAL", name="SEDE CENTRAL", units=["COFI", "ISW"]),
            CampusRecord(code="CFPTE", name="CFPTE", units=["MP"]),
        ],
        units=[
            UnitRecord(code="COFI", name="CONTABILIDAD", campuses=["CENTRAL"]),
            UnitRecord(code="ISW", name="SOFTWARE", campuses=["CENTRAL"]),
            UnitRecord(code="MP", name="MEDIACIÓN", campuses=["CFPTE"]),
        ],
        modalities=[ModalityRecord(code="CUATRIMESTRE", name="CUATRIMESTRE", periods=3)],
        terms=[
            TermRecord(key=TermKey(year=year, modality="CUATRIMESTRE", period=period))
            for period in (1, 2, 3)
        ],
    )


def _plans() -> list[dict]:
    return [
        {
            "unit": "ISW",
            "externalPlanId": "B06-2025",
            "campuses": ["CENTRAL"],
            "levels": [
                {
                    "number": 1,
                    "label": "NIVEL 1",
                    "courses": [
                        {"code": "ISW-121", "credits": 3, "weeklyHours": 0, "sortOrder": 10},
                        {"code": "AC-100", "credits": 1, "weeklyHours": 0, "sortOrder": 20},
                    ],
                }
            ],
            "relations": [],
        },
        {
            "unit": "COFI",
            "externalPlanId": "B10-2025",
            "campuses": ["CENTRAL"],
            "levels": [
                {
                    "number": 7,
                    "label": "NIVEL 7",
                    "courses": [
                        {"code": "COFI-721", "credits": 3, "weeklyHours": 0, "sortOrder": 10},
                        {"code": "AC-100", "credits": 1, "weeklyHours": 0, "sortOrder": 20},
                    ],
                }
            ],
            "relations": [],
        },
        {
            "unit": "MP",
            "externalPlanId": "L03-2022",
            "campuses": ["CFPTE"],
            "levels": [
                {
                    "number": 1,
                    "label": "NIVEL 1",
                    "courses": [
                        {"code": "MP-TFG", "credits": 3, "weeklyHours": 0, "sortOrder": 10}
                    ],
                }
            ],
            "relations": [],
        },
    ]


def _catalog() -> list[dict]:
    return [
        {"code": "ISW-121", "name": "INTRO", "defaultCredits": 3, "defaultWeeklyHours": 0},
        {"code": "AC-100", "name": "ACT CULTURAL", "defaultCredits": 1, "defaultWeeklyHours": 0},
        {"code": "COFI-721", "name": "CONTAB", "defaultCredits": 3, "defaultWeeklyHours": 0},
        {"code": "MP-TFG", "name": "TFG", "defaultCredits": 3, "defaultWeeklyHours": 0},
    ]


def _row(code: str, grupo: str = "1", **overrides: object) -> dict:
    row = {
        "campus": "CENTRAL",
        "codigo": code,
        "materia": "MATERIA X",
        "grupo": grupo,
        "horario_raw": "K de 18:00 a 21:59",
        "tipo": "Presencial",
        "aula": "Aula 8",
        "profesor": "PROFESOR UNO",
        "cupo": "30",
        "matriculados": "0",
    }
    row.update(overrides)
    return row


class ResolveUnitTests(unittest.TestCase):
    def test_prefix_and_exact(self) -> None:
        self.assertEqual(course_prefix("ISW-1022"), "ISW")
        self.assertEqual(course_prefix("IDCAD01"), "IDCAD")
        self.assertEqual(course_prefix("ISWEL-I"), "ISWEL")
        exact, prefix_index = build_unit_indexes(_plans())
        self.assertEqual(resolve_unit("ISW-121", "CENTRAL", exact, prefix_index), ("ISW", "exact"))
        self.assertEqual(
            resolve_unit("ISW-9999", "CENTRAL", exact, prefix_index), ("ISW", "prefix")
        )
        self.assertEqual(
            resolve_unit("ZZ-999", "CENTRAL", exact, prefix_index), (None, "unknown")
        )

    def test_campus_mismatch_fallback(self) -> None:
        plans = _plans()
        plans[2]["levels"][0]["courses"].append(
            {"code": "DG-121", "credits": 3, "weeklyHours": 0, "sortOrder": 20}
        )
        plans[2]["unit"] = "DG"
        exact, prefix_index = build_unit_indexes(plans)
        # DG-121 only exists in a PACIFICO plan; a CENTRAL row still resolves.
        self.assertEqual(
            resolve_unit("DG-121", "CENTRAL", exact, prefix_index),
            ("DG", "exact_campus_mismatch"),
        )

    def test_transversal_ambiguous_is_deterministic(self) -> None:
        exact, prefix_index = build_unit_indexes(_plans())
        unit, how = resolve_unit("AC-100", "CENTRAL", exact, prefix_index)
        self.assertEqual(how, "exact_ambiguous")
        self.assertEqual(unit, "COFI")  # smallest candidate code


class ProcessOfferingsTests(unittest.TestCase):
    def _report(self, year: int = 2027, guia_year: int | None = 2027) -> GuiaDownloadReport:
        return GuiaDownloadReport(
            year=year,
            guia_year=guia_year,
            guia_period=1,
            outcomes=[
                GuiaCampusOutcome(campus="CENTRAL", status="saved", rows=4),
                GuiaCampusOutcome(campus="CFPTE", status="saved", rows=1),
            ],
        )

    def test_matched_guide_builds_offerings_and_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "guia_rows").mkdir(parents=True)
            (raw / "guia_rows" / "CENTRAL.json").write_text(
                json.dumps(
                    {
                        "rows": [
                            _row(
                                "ISW-121",
                                horario_raw="L de 08:00 a 11:59 // K de 18:00 a 21:59",
                            ),
                            _row("AC-100"),
                            _row("ISW-9999", materia="CURSO NUEVO"),
                            _row("ZZ-999"),
                            _row("COFI-721", grupo="ABC"),
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (raw / "guia_rows" / "CFPTE.json").write_text(
                json.dumps({"rows": [_row("MP-TFG", campus="CFPTE")]}),
                encoding="utf-8",
            )
            offerings, coverage, diagnostics = process_offerings(
                raw, _registry(), self._report(), _catalog(), _plans()
            )
        by_key = {(o["course"], o["unit"]): o for o in offerings}
        isw = by_key[("ISW-121", "ISW")]
        self.assertEqual(isw["credits"], 3)
        self.assertEqual(isw["term"], {"year": 2027, "modality": "CUATRIMESTRE", "period": 1})
        group = isw["groups"][0]
        self.assertEqual(group["code"], 1)
        self.assertEqual(group["type"], "REGULAR")
        self.assertEqual(group["capacity"], 30)
        self.assertEqual(group["professors"], [{"fullName": "PROFESOR UNO"}])
        self.assertEqual([m["weekday"] for m in group["meetings"]], [1, 3])
        self.assertEqual(group["meetings"][0]["classroom"], "Aula 8")
        self.assertIn(("AC-100", "COFI"), by_key)
        self.assertIn(("ISW-9999", "ISW"), by_key)  # guide-only course kept
        self.assertIn(("MP-TFG", "MP"), by_key)
        guia_only = {c["code"] for c in diagnostics["guia_only_courses"]}
        self.assertEqual(guia_only, {"ISW-9999"})
        self.assertEqual(diagnostics["ambiguous_unit"], 1)
        self.assertEqual(diagnostics["skipped_unknown_course"], 1)
        self.assertEqual(diagnostics["skipped_invalid_group"], 1)
        scoped = diagnostics["by_scope"]["utn|CENTRAL|COFI|2027|CUATRIMESTRE|1"]
        self.assertEqual(scoped["ambiguous_unit"], 1)
        complete = {
            (entry["campus"], entry["unit"])
            for entry in coverage
            if entry["complete"]
        }
        self.assertEqual(
            complete,
            {("CENTRAL", "COFI"), ("CENTRAL", "ISW"), ("CFPTE", "MP")},
        )

    def test_wrong_period_publishes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            offerings, coverage, diagnostics = process_offerings(
                raw,
                _registry(year=2026),
                self._report(year=2026, guia_year=2027),
                _catalog(),
                _plans(),
            )
        self.assertEqual(offerings, [])
        self.assertTrue(coverage)
        self.assertTrue(all(not entry["complete"] for entry in coverage))
        self.assertEqual(diagnostics["wrong_period"]["requestedYear"], 2026)
        self.assertEqual(diagnostics["wrong_period"]["guiaYear"], 2027)
        self.assertTrue(
            any(entry["term"]["year"] == 2027 for entry in coverage)
        )


if __name__ == "__main__":
    unittest.main()
