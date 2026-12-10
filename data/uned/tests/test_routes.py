"""Multi-route plan discovery tests: challenge detection + candidates."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.domains.registry import CampusRecord, Registry, parse_careers_from_lines
from src.domains.study_plan.processors import parse_ficha_lines, process_study_plans
from src.infra.uned_api.endpoints.planes import (
    career_html_candidates,
    detect_challenge,
    ficha_candidates_with_route,
    ficha_pdf_candidates,
    slugify_variants,
)

FIXTURES = Path(__file__).parent / "fixtures"


class ChallengeDetectionTests(unittest.TestCase):
    def test_radware_captcha_fixture(self) -> None:
        html = (FIXTURES / "captcha_radware.html").read_text(encoding="utf-8")
        self.assertTrue(detect_challenge(html, "Radware Bot Manager Captcha", ""))
        self.assertTrue(detect_challenge(html, "", ""))

    def test_real_html_not_challenge(self) -> None:
        html = (FIXTURES / "planes_ecen_sample.html").read_text(encoding="utf-8")
        self.assertFalse(
            detect_challenge(html, "Ingeniería Informática (Licenciatura)", "https://ecen.uned.ac.cr/x")
        )

    def test_perfdrive_final_url(self) -> None:
        self.assertTrue(
            detect_challenge("<html></html>", "", "https://validate.perfdrive.com/captcha?x=1")
        )

    def test_empty_inputs(self) -> None:
        self.assertFalse(detect_challenge("", "", ""))


class CandidateGenerationTests(unittest.TestCase):
    def test_slugify_variants(self) -> None:
        variants = slugify_variants("Educación General Básica en I y II Ciclos")
        self.assertEqual(variants[0], "educacion-general-basica-en-i-y-ii-ciclos")
        self.assertIn("educacion-general-basica-i-ii-ciclos", variants)

    def test_ecen_html_candidates_include_grado_suffix(self) -> None:
        career = {
            "school": "ECEN",
            "name": "Ingeniería Informática",
            "code": "00089",
            "grados": ["Licenciatura"],
        }
        candidates = career_html_candidates("ECEN", career)
        self.assertIn(
            "https://ecen.uned.ac.cr/ingenieria-informatica-licenciatura", candidates
        )
        self.assertIn("https://ecen.uned.ac.cr/ingenieria-informatica", candidates)

    def test_ecen_ficha_known_url_first(self) -> None:
        career = {
            "school": "ECEN",
            "name": "Ingeniería Informática",
            "code": "00089",
            "grados": ["Licenciatura"],
        }
        candidates = ficha_pdf_candidates("ECEN", career)
        self.assertTrue(candidates[0].endswith("edicion_2024.pdf"))
        self.assertIn("Ficha_profesiografica_", candidates[0])

    def test_eca_fp_pattern(self) -> None:
        career = {
            "school": "ECA",
            "name": "Contaduría",
            "code": "00015",
            "grados": ["Bachillerato", "Licenciatura"],
        }
        candidates = ficha_pdf_candidates("ECA", career)
        self.assertIn(
            "https://eca.uned.ac.cr/sites/eca/files/content/documents/fichas-profesiograficas/FP_Contaduria.pdf",
            candidates,
        )

    def test_ece_known_and_template_patterns(self) -> None:
        career = {
            "school": "ECE",
            "name": "Educación Preescolar",
            "code": "00067",
            "grados": ["Diplomado"],
        }
        candidates = ficha_pdf_candidates("ECE", career)
        self.assertIn("profesiografica2026.pdf", candidates[0])
        self.assertTrue(
            any("2026-03/educacion_preescolar_profesiografica2026.pdf" in c.replace("%20_", "_") for c in candidates)
        )

    def test_ecsh_html_candidates_grado_first(self) -> None:
        career = {
            "school": "ECSH",
            "name": "Bibliotecología y Nuevas Tecnologías de Información y Comunicación",
            "code": "00093",
            "grados": ["Diplomado", "Bachillerato", "Licenciatura"],
        }
        candidates = career_html_candidates("ECSH", career)
        self.assertTrue(candidates[0].endswith("-diplomado"))


class CareersEnumerationTests(unittest.TestCase):
    def test_instructivo_careers_fixture(self) -> None:
        lines = (FIXTURES / "carreras_lines.txt").read_text(encoding="utf-8").splitlines()
        careers = parse_careers_from_lines(lines)
        by_code = {c["code"]: c for c in careers}
        self.assertEqual(set(by_code), {"00004", "00015", "00093", "00008"})
        self.assertEqual(by_code["00015"]["school"], "ECA")
        self.assertEqual(by_code["00015"]["grados"], ["Bachillerato", "Licenciatura"])
        self.assertIn("Bibliotecología y Nuevas", by_code["00093"]["name"])
        self.assertIn("Comunicación", by_code["00093"]["name"])
        self.assertEqual(by_code["00093"]["school"], "ECSH")


class SeedPdfRouteTests(unittest.TestCase):
    def test_seed_urls_take_precedence_with_seed_pdf_route(self) -> None:
        career = {
            "school": "ECSH",
            "name": "Bibliotecología y Nuevas Tecnologías de Información y Comunicación",
            "code": "00093",
            "grados": ["Diplomado"],
        }
        combined = ficha_candidates_with_route("ECSH", career)
        self.assertEqual(combined[0][0], "seed-pdf")
        self.assertIn("2025-05", combined[0][1])
        self.assertTrue(all(route == "pdf" for route, _ in combined[1:]))

    def test_seed_route_propagates_to_plan(self) -> None:
        registry = Registry(
            year=2026,
            campuses=[CampusRecord(code="01", name="SAN JOSÉ", units=["ECSH"])],
            units=[],
            modalities=[],
            terms=[],
        )
        raw_plan = {
            "label": "Nivel de Diplomado",
            "externalPlanId": "seedplan-00093-diplomado",
            "degree_word": "DIPLOMADO",
            "school": "ECSH",
            "source_url": "https://uned.ac.cr/seed.pdf",
            "blocks": [
                {
                    "label": "Bloque A",
                    "items": [
                        {
                            "kind": "course",
                            "code": "00709",
                            "name": "Comunicación Oral y Escrita",
                            "credits": 3,
                            "requirements_raw": "",
                        }
                    ],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            (raw_dir / "planes").mkdir()
            (raw_dir / "planes" / "seed.pdf").write_bytes(b"%PDF-fake")
            (raw_dir / "planes" / "planes_manifest.json").write_text(
                json.dumps(
                    [
                        {
                            "school": "ECSH",
                            "url": "https://uned.ac.cr/seed.pdf",
                            "kind": "pdf",
                            "route": "seed-pdf",
                            "edition_year": 2025,
                            "status": "ok",
                            "html_file": "",
                            "pdf_files": ["seed.pdf"],
                            "career_code": "00093",
                            "error": "",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            with mock.patch(
                "src.domains.study_plan.processors.parse_ficha_pdf",
                return_value=([raw_plan], {"items_total": 1}),
            ):
                _courses, plans, diagnostics = process_study_plans(raw_dir, registry)
            seed_plans = [p for p in plans if p["sourceRoute"] == "seed-pdf"]
            self.assertEqual(len(seed_plans), 1)
            self.assertEqual(
                diagnostics["plans_by_route"],
                {"seed-pdf": 1, "flexible-plan": 1},
            )


    def test_shared_ficha_url_parsed_once(self) -> None:
        registry = Registry(
            year=2026,
            campuses=[CampusRecord(code="01", name="SAN JOSÉ", units=["ECSH"])],
            units=[],
            modalities=[],
            terms=[],
        )
        raw_plan = {
            "label": "Nivel de Bachillerato",
            "externalPlanId": "shared-00068-bachillerato",
            "degree_word": "BACHILLERATO",
            "school": "ECSH",
            "source_url": "https://uned.ac.cr/shared.pdf",
            "blocks": [
                {
                    "label": "Bloque A",
                    "items": [
                        {
                            "kind": "course",
                            "code": "05282",
                            "name": "Fundamentos de Sociología",
                            "credits": 3,
                            "requirements_raw": "",
                        }
                    ],
                }
            ],
        }
        entry = {
            "school": "ECSH",
            "url": "https://uned.ac.cr/shared.pdf",
            "kind": "pdf",
            "route": "seed-pdf",
            "status": "ok",
            "html_file": "",
            "pdf_files": ["shared.pdf"],
            "career_code": "00068",
            "error": "",
        }
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            (raw_dir / "planes").mkdir()
            (raw_dir / "planes" / "shared.pdf").write_bytes(b"%PDF-fake")
            (raw_dir / "planes" / "planes_manifest.json").write_text(
                json.dumps([entry, {**entry, "career_code": "00103"}]),
                encoding="utf-8",
            )
            with mock.patch(
                "src.domains.study_plan.processors.parse_ficha_pdf",
                return_value=([raw_plan], {"items_total": 1}),
            ) as parse_mock:
                _courses, plans, diagnostics = process_study_plans(raw_dir, registry)
            self.assertEqual(parse_mock.call_count, 1)
            seed_plans = [p for p in plans if p["sourceRoute"] == "seed-pdf"]
            self.assertEqual(len(seed_plans), 1)
            self.assertEqual(diagnostics["duplicate_sources"], 1)
            self.assertEqual(diagnostics["duplicate_plan_keys"], [])


class FichaFormatVariantTests(unittest.TestCase):
    def test_module_prefixed_rows_join_wrapped_lines(self) -> None:
        lines = [
            "Nivel de Licenciatura",
            "Módulo I 09903 La profesión docente en Costa Rica 10",
            "Módulo IV 09906",
            "La integración de las Tecnologías de Información y",
            "Comunicación en los procesos de mediación pedagó-",
            "gica. (***)",
            "4",
            "Módulo V 09907",
            "El desarrollo de la investigación educativa",
            "Total créditos nivel de Licenciatura 32",
        ]
        plans, diag = parse_ficha_lines(
            lines, school="ECE", source_url="https://www.uned.ac.cr/docencia.pdf"
        )
        self.assertEqual(diag["items_total"], 3)
        codes = [
            item["code"] for plan in plans for block in plan["blocks"] for item in block["items"]
        ]
        self.assertEqual(codes, ["09903", "09906", "09907"])

    def test_credits_first_rows(self) -> None:
        lines = [
            "B2",
            "3 Cálculo II y Aplicaciones (03469) Cálculo I y Aplicaciones",
            "3 Lógica para Ingeniería (03114) nivelatorio de matemática",
        ]
        plans, diag = parse_ficha_lines(
            lines, school="ECEN", source_url="https://ecen.uned.ac.cr/bit.pdf"
        )
        self.assertEqual(diag["items_total"], 2)
        item = plans[0]["blocks"][0]["items"][0]
        self.assertEqual(item["code"], "03469")
        self.assertEqual(item["credits"], 3)


if __name__ == "__main__":
    unittest.main()
