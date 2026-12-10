"""Unit-resolution precedence tests: plan -> Banner 8 faculty -> description."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.models import SubjectOutcome
from src.domains.offering.processors import process_offerings
from src.domains.offering.processors import resolve_banner_faculty
from src.domains.registry import CampusRecord
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.registry import TermRecord
from src.domains.registry import UnitRecord

TERM = TermKey(year=2026, modality="CICLO", period=2)
EXACTAS = "facultad-de-ciencias-exactas-y-naturales"
SOCIALES = "facultad-de-ciencias-sociales"


def make_registry() -> Registry:
    return Registry(
        year=2026,
        campuses=[CampusRecord(code="HO", name="CAMPUS OMAR DENGO", units=[])],
        units=[
            UnitRecord("escuela-matematicas", "ESCUELA DE MATEMATICAS", ["HO"]),
            UnitRecord("escuela-fisica", "ESCUELA DE FISICA", ["HO"]),
            UnitRecord("escuela-sociologia", "ESCUELA DE SOCIOLOGIA", ["HO"]),
            UnitRecord(
                "escuela-arte", "ESCUELA DE ARTE Y COMUNICACION VISUAL", ["HO"]
            ),
        ],
        modalities=[],
        terms=[TermRecord(key=TERM)],
        banner_terms={TERM: "202620"},
        faculties=[
            UnitRecord(EXACTAS, "FACULTAD DE CIENCIAS EXACTAS Y NATURALES", ["HO"]),
            UnitRecord(SOCIALES, "FACULTAD DE CIENCIAS SOCIALES", ["HO"]),
            UnitRecord(
                "centro-de-investigacion-docencia-y-extension-artistica-cidea",
                "CENTRO DE INVESTIGACION DOCENCIA Y EXTENSION ARTISTICA",
                ["HO"],
            ),
            UnitRecord(
                "centro-de-investigacion-y-docencia-en-educacion-cide",
                "CENTRO DE INVESTIGACION Y DOCENCIA EN EDUCACION",
                ["HO"],
            ),
            UnitRecord(
                "sede-regional-chorotega", "SEDE REGIONAL CHOROTEGA", ["HO"]
            ),
        ],
        unit_faculty={
            "escuela-matematicas": EXACTAS,
            "escuela-fisica": EXACTAS,
            "escuela-sociologia": SOCIALES,
            "escuela-arte": SOCIALES,
        },
    )


def plan(unit: str, codes: list[str]) -> dict:
    return {
        "unit": unit,
        "levels": [
            {
                "number": 1,
                "label": "NIVEL 1",
                "courses": [{"code": code} for code in codes],
            }
        ],
    }


def section(subject: str, number: str, description: str = "") -> dict:
    return {
        "subject": subject,
        "courseNumber": number,
        "courseReferenceNumber": "50001",
        "sequenceNumber": "01",
        "campusDescription": "Campus Omar Dengo",
        "subjectDescription": description,
        "scheduleTypeDescription": "Teoria",
        "creditHourLow": 3,
        "courseTitle": "CURSO DE PRUEBA",
        "faculty": [],
        "meetingsFaculty": [],
    }


def run_resolution(
    sections: list[dict],
    plans: list[dict],
    course_faculties: dict[str, str] | None = None,
) -> tuple[list[dict], dict, list[dict]]:
    raw_dir = Path(tempfile.mkdtemp(prefix="una-resolution-"))
    sections_dir = raw_dir / "banner9" / "sections"
    sections_dir.mkdir(parents=True)
    (sections_dir / "202620_MAT.json").write_text(
        json.dumps({"term": "202620", "subject": "MAT", "sections": sections}),
        encoding="utf-8",
    )
    report = OfferingDownloadReport(
        year=2026,
        subjects=[
            SubjectOutcome(
                term=TERM,
                term_code="202620",
                subject="MAT",
                status="saved",
                total_count=len(sections),
                fetched=len(sections),
            )
        ],
    )
    offerings, _coverage, diagnostics, _extra, relations = process_offerings(
        raw_dir,
        make_registry(),
        report,
        [],
        plans,
        course_faculties=course_faculties or {},
    )
    return offerings, diagnostics, relations


class BannerFacultyResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.faculties = make_registry().faculties

    def test_abbreviated_exactas(self) -> None:
        self.assertEqual(
            resolve_banner_faculty("Facult. de Exactas y Naturales", self.faculties),
            EXACTAS,
        )

    def test_full_sociales(self) -> None:
        self.assertEqual(
            resolve_banner_faculty("Facultad de Ciencias Sociales", self.faculties),
            SOCIALES,
        )

    def test_regional_sede_variant(self) -> None:
        self.assertEqual(
            resolve_banner_faculty("Sede Región Chorotega", self.faculties),
            "sede-regional-chorotega",
        )

    def test_abbreviated_cidea(self) -> None:
        self.assertEqual(
            resolve_banner_faculty("Centro Inv. Doc.Ex.Art. CIDEA", self.faculties),
            "centro-de-investigacion-docencia-y-extension-artistica-cidea",
        )

    def test_ambiguous_and_unknown_return_none(self) -> None:
        self.assertIsNone(
            resolve_banner_faculty("Facultad de Ciencias", self.faculties)
        )
        self.assertIsNone(
            resolve_banner_faculty("Facultad de Magia", self.faculties)
        )
        self.assertIsNone(resolve_banner_faculty("", self.faculties))


class UnitResolutionTests(unittest.TestCase):
    def test_single_plan_unit(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("MAT", "001")],
            [plan("escuela-matematicas", ["MAT001"])],
        )
        self.assertEqual(offerings[0]["unit"], "escuela-matematicas")
        self.assertEqual(diagnostics["unit_resolution"]["by_source"]["plan"], 1)
        self.assertEqual(diagnostics["unit_resolution"]["ambiguous"], [])

    def test_service_course_mother_subject_affinity(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("MAT", "002")],
            [
                plan("escuela-matematicas", ["MAT001", "MAT002", "MAT003"]),
                plan("escuela-fisica", ["MAT002", "FIS100", "FIS101"]),
            ],
        )
        self.assertEqual(offerings[0]["unit"], "escuela-matematicas")
        self.assertEqual(diagnostics["unit_resolution"]["by_source"]["plan"], 1)

    def test_service_course_faculty_tiebreak(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("MAT", "002")],
            [
                plan("escuela-matematicas", ["MAT002"]),
                plan("escuela-sociologia", ["MAT002"]),
            ],
            course_faculties={"MAT002": "Facultad de Ciencias Sociales"},
        )
        self.assertEqual(offerings[0]["unit"], "escuela-sociologia")
        self.assertEqual(diagnostics["unit_resolution"]["by_source"]["plan"], 1)

    def test_faculty_only_resolution(self) -> None:
        offerings, diagnostics, relations = run_resolution(
            [section("XYZ", "100")],
            [],
            course_faculties={"XYZ100": "Facult. de Exactas y Naturales"},
        )
        self.assertEqual(offerings[0]["unit"], EXACTAS)
        self.assertEqual(diagnostics["unit_resolution"]["by_source"]["facultad"], 1)
        self.assertTrue(
            any(rel["unit"] == EXACTAS and rel["campus"] == "HO" for rel in relations)
        )

    def test_description_match_as_last_resort(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("ACA", "100", "Arte Comunicación Visual -ACA")],
            [],
        )
        self.assertEqual(offerings[0]["unit"], "escuela-arte")
        self.assertEqual(diagnostics["unit_resolution"]["by_source"]["descripcion"], 1)

    def test_nothing_falls_back_to_subject_with_diagnostics(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("ZZZ", "100", "Cosa Rara -ZZZ")],
            [],
        )
        self.assertEqual(offerings[0]["unit"], "ZZZ")
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["materia"], 1)
        self.assertEqual(len(resolution["ambiguous"]), 1)
        ambiguous = resolution["ambiguous"][0]
        self.assertEqual(ambiguous["subject"], "ZZZ")
        self.assertEqual(ambiguous["reason"], "no_sources")
        self.assertEqual(ambiguous["courses"], ["ZZZ100"])


class BannerOrgResolutionTests(unittest.TestCase):
    def test_consistent_org_creates_pipeline_unit(self) -> None:
        offerings, diagnostics, relations = run_resolution(
            [
                section("PROM", "001", "Promoción Estudiantil -PROM"),
                section("PROM", "002", "Promoción Estudiantil -PROM"),
            ],
            [],
            course_faculties={
                "PROM001": "Órganos superiores",
                "PROM002": "Órganos superiores",
            },
        )
        self.assertEqual({offering["unit"] for offering in offerings}, {"PROM"})
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["banner_org"], 2)
        self.assertEqual(resolution["by_source"]["materia"], 0)
        self.assertEqual(resolution["ambiguous"], [])
        self.assertTrue(
            any(
                rel["unit"] == "PROM" and rel["unitName"] == "Promoción Estudiantil"
                for rel in relations
            )
        )

    def test_inconsistent_org_falls_back_to_materia(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [
                section("PROM", "001", "Promoción Estudiantil -PROM"),
                section("PROM", "002", "Promoción Estudiantil -PROM"),
            ],
            [],
            course_faculties={
                "PROM001": "Órganos superiores",
                "PROM002": "Otra dependencia",
            },
        )
        self.assertEqual({offering["unit"] for offering in offerings}, {"PROM"})
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["banner_org"], 0)
        self.assertEqual(resolution["by_source"]["materia"], 2)
        self.assertEqual(len(resolution["ambiguous"]), 1)
        self.assertIn(
            "Órganos superiores", resolution["ambiguous"][0]["faculty_raws"]
        )

    def test_single_course_org_is_not_consistent(self) -> None:
        _offerings, diagnostics, _relations = run_resolution(
            [
                section("PROM", "001", "Promoción Estudiantil -PROM"),
                section("PROM", "002", "Promoción Estudiantil -PROM"),
            ],
            [],
            course_faculties={"PROM001": "Órganos superiores"},
        )
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["banner_org"], 0)
        self.assertEqual(resolution["by_source"]["materia"], 2)

    def test_plan_beats_banner_org(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("MAT", "001")],
            [plan("escuela-matematicas", ["MAT001"])],
            course_faculties={
                "MAT001": "Órganos superiores",
                "MAT002": "Órganos superiores",
            },
        )
        self.assertEqual(offerings[0]["unit"], "escuela-matematicas")
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["plan"], 1)
        self.assertEqual(resolution["by_source"]["banner_org"], 0)

    def test_faculty_beats_banner_org(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("XYZ", "100"), section("XYZ", "101")],
            [],
            course_faculties={
                "XYZ100": "Facult. de Exactas y Naturales",
                "XYZ101": "Facult. de Exactas y Naturales",
            },
        )
        self.assertEqual({offering["unit"] for offering in offerings}, {EXACTAS})
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["facultad"], 2)
        self.assertEqual(resolution["by_source"]["banner_org"], 0)

    def test_description_beats_banner_org(self) -> None:
        offerings, diagnostics, _relations = run_resolution(
            [section("ACA", "100", "Arte Comunicación Visual -ACA")],
            [],
            course_faculties={
                "ACA100": "Órganos superiores",
                "ACA101": "Órganos superiores",
            },
        )
        self.assertEqual(offerings[0]["unit"], "escuela-arte")
        resolution = diagnostics["unit_resolution"]
        self.assertEqual(resolution["by_source"]["descripcion"], 1)
        self.assertEqual(resolution["by_source"]["banner_org"], 0)


if __name__ == "__main__":
    unittest.main()
