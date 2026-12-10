"""Processor-level tests: offerings, catalog shells and coverage."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.domains.catalog.processors import build_catalog_coverage
from src.domains.catalog.processors import process_catalog
from src.domains.offering.models import GuideOutcome
from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.processors import process_offerings
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.domains.study_plan.processors import PlanParseResult

GUIDE_TEXT = """\
Recinto: RECINTO DE LIMON. Área:.. Facultad:.. Escuela:ESTUDIOS GENERALES
Sigla: EG0124 - CURSO INTEGRADO DE HUMANIDADES I
Tipo curso: Teórico
Créditos: 6
 Grupo: 001. Modalidad:PRESENCIAL Profesor: 
 L,J 07:00 a 10:50 0201 EG - ESTUDIOS GENERALES
 PROF. MANUEL ROJAS/ANDREA MEJÍA
 Grupo: 002. Modalidad:BAJO VIRTUAL CERRADO Profesor: MARIA SOLIS VARGAS
 A CONVENIR CON EL PROFESOR
Recinto: RECINTO DE LIMON. Área:.. Facultad:.. Escuela:FISICA
Sigla: FS0210 - FISICA GENERAL I
Tipo curso: Teórico
Créditos: 4
 Grupo: 001. Modalidad:PRESENCIAL *** CERRADO *** Profesor: JUAN PEREZ
 K 13:00 a 16:50 -
"""


def _registry() -> Registry:
    return Registry(year=2026, campuses=[], units=[], modalities=[], terms=[])


class OfferingProcessorTests(unittest.TestCase):
    def test_offerings_cursos_guia_y_cobertura(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            raw_dir = Path(temp_dir)
            guide_dir = raw_dir / "guia" / "2026"
            guide_dir.mkdir(parents=True)
            (guide_dir / "51_SEMESTRE_1.pdf").write_bytes(b"%PDF-fake")
            report = OfferingDownloadReport(
                year=2026,
                guides=[
                    GuideOutcome(
                        term=TermKey(2026, "SEMESTRE", 1),
                        campus="51",
                        status="downloaded",
                    ),
                    GuideOutcome(
                        term=TermKey(2026, "SEMESTRE", 2),
                        campus="51",
                        status="error",
                    ),
                ],
            )
            with mock.patch(
                "src.domains.offering.processors.extract_page_texts",
                return_value=[GUIDE_TEXT],
            ):
                offerings, coverage, diagnostics, guide_courses = process_offerings(
                    raw_dir, _registry(), report, []
                )

        by_course = {offering["course"]: offering for offering in offerings}
        self.assertEqual(set(by_course), {"EG0124", "FS0210"})

        eg = by_course["EG0124"]
        self.assertEqual(eg["unit"], "ESTUDIOS-GENERALES")
        self.assertEqual(eg["credits"], 6)
        self.assertEqual(eg["term"], {"year": 2026, "modality": "SEMESTRE", "period": 1})
        group_one, group_two = eg["groups"]
        # Sin clave capacity: el publisher compartido la trata como omitida.
        self.assertNotIn("capacity", group_one)
        self.assertEqual(
            [prof["fullName"] for prof in group_one["professors"]],
            ["ANDREA MEJÍA", "MANUEL ROJAS"],
        )
        self.assertEqual(
            [(m["weekday"], m["classroom"]) for m in group_one["meetings"]],
            [(1, "0201 EG - ESTUDIOS GENERALES"), (4, "0201 EG - ESTUDIOS GENERALES")],
        )
        self.assertEqual(group_two["type"], "BAJO VIRTUAL")
        self.assertEqual(group_two["meetings"], [])
        self.assertEqual(
            [prof["fullName"] for prof in group_two["professors"]], ["MARIA SOLIS VARGAS"]
        )

        # Aula "-" en origen -> classroom null; "*** CERRADO ***" se limpia.
        self.assertIsNone(by_course["FS0210"]["groups"][0]["meetings"][0]["classroom"])
        self.assertEqual(by_course["FS0210"]["groups"][0]["meetings"][0]["weekday"], 3)
        self.assertEqual(by_course["FS0210"]["groups"][0]["type"], "REGULAR")

        self.assertEqual({c["code"] for c in guide_courses}, {"EG0124", "FS0210"})
        self.assertEqual(diagnostics["guide_only_courses"], 2)
        self.assertEqual(diagnostics["grupos_cerrados"], 2)
        self.assertEqual(diagnostics["grupos_sin_horario"], 1)

        coverage_by_key = {
            (entry["term"]["period"], entry["unit"]): entry["complete"]
            for entry in coverage
        }
        self.assertTrue(coverage_by_key[(1, "ESTUDIOS-GENERALES")])
        self.assertTrue(coverage_by_key[(1, "FISICA")])
        self.assertFalse(coverage_by_key[(2, "ESTUDIOS-GENERALES")])
        self.assertFalse(coverage_by_key[(2, "FISICA")])


def _write_catalog_fixture(raw_dir: Path, manifest: dict) -> None:
    (raw_dir / "cea").mkdir(parents=True, exist_ok=True)
    (raw_dir / "cortes").mkdir(parents=True, exist_ok=True)
    (raw_dir / "cea" / "cea.json").write_text(
        json.dumps(
            {
                "complete": True,
                "rows": [
                    {
                        "area": "Facultad de Artes",
                        "carrera": "Artes Teatrales",
                        "plan_label": "Plan 1",
                        "grado": "Bachillerato y Licenciatura",
                        "codigo": "110103",
                        "sedes": "Rodrigo Facio",
                        "escuela": "Artes Dramáticas",
                        "pdf_urls": ["https://cea.ucr.ac.cr/images/planes/Artes/Artes_Dramaticas/110103-1.pdf"],
                    },
                    {
                        "area": "Facultad de Medicina",
                        "carrera": "Medicina",
                        "plan_label": "Plan 1",
                        "grado": "Bachillerato y Licenciatura",
                        "codigo": "510201",
                        "sedes": "Rodrigo Facio",
                        "escuela": "Medicina",
                        "pdf_urls": ["https://cea.ucr.ac.cr/images/planes/Salud/Medicina/510201-1.pdf?rvn=1"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    (raw_dir / "cortes" / "cortes.json").write_text(
        json.dumps(
            {
                "anio": 2026,
                "per_recinto": {
                    "11": {
                        "codigo": "11",
                        "complete": True,
                        "rows": [{"codigo": "110103", "carrera": "ARTES TEATRALES"}],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (raw_dir / "cea" / "planes_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


class CatalogProcessorTests(unittest.TestCase):
    def test_plan_imagen_queda_cascara_y_plan_legible_completo(self) -> None:
        manifest = {
            "https://cea.ucr.ac.cr/images/planes/Artes/Artes_Dramaticas/110103-1.pdf": {
                "is_pdf": True,
                "path": "/tmp/fake-110103.pdf",
            },
            "https://cea.ucr.ac.cr/images/planes/Salud/Medicina/510201-1.pdf?rvn=1": {
                "is_pdf": True,
                "path": "/tmp/fake-510201.pdf",
            },
        }
        readable = PlanParseResult(pages=2, zero_text_pages=0, pages_with_text=2)
        readable.courses = [
            {
                "code": "TM1100",
                "name": "TALLER",
                "level_number": 1,
                "level_label": "PRIMER AÑO I CICLO",
                "credits": 3,
                "weekly_hours": 5,
                "layout_req": "EG-I",
                "layout_corr": None,
            }
        ]
        image_only = PlanParseResult(
            pages=3,
            zero_text_pages=3,
            ocr_available=False,
            unresolved_zero_pages=[1, 2, 3],
        )
        image_only.courses = []

        def fake_process(path: Path, *, use_ocr: bool = True) -> PlanParseResult:
            return image_only if "510201" in str(path) else readable

        with tempfile.TemporaryDirectory() as temp_dir:
            raw_dir = Path(temp_dir)
            _write_catalog_fixture(raw_dir, manifest)
            with mock.patch(
                "src.domains.catalog.processors.process_plan_pdf",
                side_effect=fake_process,
            ):

                courses, plans, unit_campuses, draw_outcomes, diagnostics = (
                    process_catalog(_registry(), raw_dir)
                )
            coverage = build_catalog_coverage(
                raw_dir, _registry(), draw_outcomes, unit_campuses, diagnostics
            )

        by_id = {plan["externalPlanId"]: plan for plan in plans}
        artes = by_id["110103-1"]
        self.assertEqual(artes["unit"], "ARTES-DRAMATICAS")
        self.assertEqual(artes["campuses"], ["11"])  # desde Cortes
        self.assertEqual(artes["modality"], "SEMESTRE")
        self.assertEqual(len(artes["levels"]), 1)
        self.assertEqual(
            artes["levels"][0]["courses"],
            [{"code": "TM1100", "credits": 3, "weeklyHours": 5, "sortOrder": 0}],
        )
        self.assertEqual(
            artes["relations"],
            [{"from": "TM1100", "to": "EGI", "type": "PREREQUISITE"}],
        )

        medicina = by_id["510201-1"]
        self.assertEqual(medicina["levels"], [])
        self.assertEqual(medicina["relations"], [])
        # Sin Cortes para 510201: respaldo por la columna SEDES del CEA.
        self.assertEqual(medicina["campuses"], ["11"])

        failed = coverage["failed_plan_draws"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["externalPlanId"], "510201-1")
        self.assertEqual(failed[0]["error"], "image_only_no_ocr")
        self.assertFalse(coverage["complete"])
        self.assertEqual(diagnostics["image_only_plans"], 1)
        self.assertEqual(diagnostics["plans_from_cea_sedes"], 1)


class AltFallbackTests(unittest.TestCase):
    def test_alt_recovery_evidencia_y_diagnosticos(self) -> None:
        from src.workflows.download_workflow import url_variants

        self.assertEqual(
            url_variants("https://cea.ucr.ac.cr/images/planes/Sedes_Regionales/600503-2_rotated.pdf"),
            ["https://cea.ucr.ac.cr/images/planes/Sedes_Regionales/600503-2.pdf"],
        )
        self.assertEqual(url_variants("https://cea.ucr.ac.cr/x/420201-2.pdf"), [])

        manifest = {
            "https://cea.ucr.ac.cr/images/planes/Artes/Artes_Dramaticas/110103-1.pdf": {
                "is_pdf": True,
                "path": "/tmp/fake-110103.pdf",
            },
            "https://cea.ucr.ac.cr/images/planes/Salud/Medicina/510201-1.pdf?rvn=1": {
                "is_pdf": True,
                "path": "/tmp/fake-510201.pdf",
            },
        }
        # CEA arroja un dibujo parcial (incompleto); la alternativa VD, completo.
        partial = PlanParseResult(
            pages=10, zero_text_pages=5, pages_with_text=5,
            unresolved_zero_pages=[6, 7, 8, 9, 10], ocr_available=True,
        )
        partial.courses = [{"code": "FA0001", "name": "X", "level_number": 1,
                            "level_label": "I CICLO", "credits": 3, "weekly_hours": 3,
                            "layout_req": None, "layout_corr": None}]
        complete_alt = PlanParseResult(pages=4, zero_text_pages=0, pages_with_text=4)
        complete_alt.courses = [
            {"code": "FA0001", "name": "CURSO ALT", "level_number": 1,
             "level_label": "I CICLO", "credits": 3, "weekly_hours": 3,
             "layout_req": None, "layout_corr": None}
        ]

        def fake_process(path: Path, *, use_ocr: bool = True) -> PlanParseResult:
            return complete_alt if "alt" in str(path) else partial

        alt_manifest = {
            "110103-1": [
                {
                    "label": "VD-13859-2026 estructura",
                    "url": "https://vd.ucr.ac.cr/sites/default/files/x.pdf",
                    "path": "/tmp/alt-110103.pdf",
                    "is_pdf": True,
                }
            ]
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            raw_dir = Path(temp_dir)
            _write_catalog_fixture(raw_dir, manifest)
            with mock.patch(
                "src.domains.catalog.processors.process_plan_pdf",
                side_effect=fake_process,
            ):
                _courses, plans, _uc, outcomes, diagnostics = process_catalog(
                    _registry(), raw_dir, alt_manifest
                )

        by_id = {plan["externalPlanId"]: plan for plan in plans}
        self.assertEqual(len(by_id["110103-1"]["levels"]), 1)
        outcome = next(o for o in outcomes if o.get("externalPlanId") == "110103-1")
        self.assertTrue(outcome["complete"])
        self.assertTrue(str(outcome["source"]).startswith("alt:"))
        self.assertIn("vd.ucr.ac.cr", outcome["source_url"])
        self.assertEqual(diagnostics["alt_recovered_plans"], 1)
        self.assertEqual(diagnostics["alt_attempted_plans"], 1)


if __name__ == "__main__":
    unittest.main()
