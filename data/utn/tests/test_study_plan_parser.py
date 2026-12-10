"""Study-plan parser tests (spike 16 fixtures, real plan text)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.domains.registry import CampusRecord
from src.domains.registry import ModalityRecord
from src.domains.registry import Registry
from src.domains.registry import UnitRecord
from src.domains.study_plan.processors import extract_plan_lines
from src.domains.study_plan.processors import normalize_plan_degree
from src.domains.study_plan.processors import parse_course_buffer
from src.domains.study_plan.processors import process_study_plans


class ParseCourseBufferTests(unittest.TestCase):
    def test_plain_course(self) -> None:
        parsed = parse_course_buffer(
            "ISW-121 INTRODUCCIÓN A LA INGENIERÍA DEL SOFTWARE 3", 1, "principal"
        )
        self.assertEqual(parsed["codigo"], "ISW-121")
        self.assertEqual(parsed["creditos"], 3)
        self.assertEqual(parsed["requisitos_codigos"], [])

    def test_requirement_codes_and(self) -> None:
        parsed = parse_course_buffer(
            "ISW-321 PROGRAMACIÓN ORIENTADA A OBJETOS 6 ISW-221", 3, "principal"
        )
        self.assertEqual(parsed["creditos"], 6)
        self.assertEqual(parsed["requisitos_codigos"], ["ISW-221"])

    def test_wrapped_requirement_list(self) -> None:
        parsed = parse_course_buffer(
            "ISW-1022 FORMULACIÓN DE SOLUCIONES INFORMÁTICAS 3 ISW-721 ISW-722 "
            "ISW-723 ISW-821 ISW-822 ISW-823 ISW-921 ISW-922 ISW-923 ISWEL-I",
            10,
            "principal",
        )
        self.assertEqual(len(parsed["requisitos_codigos"]), 10)

    def test_level_phrase_only(self) -> None:
        parsed = parse_course_buffer(
            "ISW-1121 PRÁCTICA PROFESIONAL 7 Niveles anteriores aprobados",
            11,
            "principal",
        )
        self.assertEqual(parsed["requisito_frase"], "Niveles anteriores aprobados")
        self.assertEqual(parsed["requisitos_codigos"], [])

    def test_level_phrase_plus_codes(self) -> None:
        parsed = parse_course_buffer(
            "AAI-614 PRÁCTICA PROFESIONAL 5 Niveles anteriores aprobados "
            "AAI-611 AAI-612 AAI-613",
            6,
            "principal",
        )
        self.assertEqual(parsed["requisito_frase"], "Niveles anteriores aprobados")
        self.assertEqual(
            parsed["requisitos_codigos"], ["AAI-611", "AAI-612", "AAI-613"]
        )

    def test_hyphen_split_code(self) -> None:
        parsed = parse_course_buffer("ISW- 1411 ALGO 3", 1, "principal")
        self.assertEqual(parsed["codigo"], "ISW-1411")

    def test_elective_course(self) -> None:
        parsed = parse_course_buffer(
            "ISWEL-11 GOBERNANZA Y GESTIÓN DE SEGURIDAD EN SISTEMAS INFORMÁTICOS 3",
            None,
            "electivos",
            "I",
        )
        self.assertEqual(parsed["creditos"], 3)
        self.assertEqual(parsed["electiva_block"], "I")


class ExtractPlanLinesTests(unittest.TestCase):
    def test_header_and_levels(self) -> None:
        lines = [
            "Ref.: P_ISW B06-2025  ",
            "DGEC 22/11/2024",
            "Universidad Técnica Nacional",
            "Carrera: ISW Ingeniería del Software",
            "Énfasis: 0 Sin énfasis",
            "Plan: B06 Ingeniería del Software 2025",
            "Grado Académico: 00 Diplomado",
            "Nivel 1",
            "Código Materia Créditos Requisitos",
            "IDTEC01 INGLÉS I 0",
            "ISW-121 INTRODUCCIÓN A LA INGENIERÍA DEL SOFTWARE 3",
            "Nivel 2",
            "Código Materia Créditos Requisitos",
            "IDTEC02 INGLÉS II 0 IDTEC01",
            "FH-100 FORMACIÓN HUMANÍSTICA: FILOSOFÍA Y",
            "PENSAMIENTO",
            "3",
            "Diplomado en Tecnologías Informáticas 78 Subtotal de Créditos",
            "Cursos Electivos",
            "ELECTIVA I",
            "CÓDIGO MATERIA CRÉDITOS",
            "ISWEL-11 GOBERNANZA Y GESTIÓN DE SEGURIDAD 3",
        ]
        header, courses = extract_plan_lines(lines)
        self.assertEqual(header["plan_code"], "B06-2025")
        self.assertEqual(header["ref_sigla"], "ISW")
        self.assertEqual(header["grado_raw"], "00 Diplomado")
        by_code = {course["codigo"]: course for course in courses}
        self.assertEqual(by_code["ISW-121"]["nivel"], 1)
        self.assertEqual(by_code["FH-100"]["creditos"], 3)
        self.assertIn("PENSAMIENTO", by_code["FH-100"]["materia"])
        self.assertEqual(by_code["ISWEL-11"]["seccion"], "electivos")
        self.assertEqual(by_code["ISWEL-11"]["electiva_block"], "I")


class DegreeTests(unittest.TestCase):
    def test_degree_normalization(self) -> None:
        self.assertEqual(normalize_plan_degree("00 Diplomado"), "DIPLOMADO")
        self.assertEqual(
            normalize_plan_degree("02 Bachillerato"), "BACHILLERATO UNIVERSITARIO"
        )
        self.assertEqual(normalize_plan_degree("03 Licenciatura"), "LICENCIATURA")
        self.assertEqual(normalize_plan_degree(""), "NO OTORGA")


def _registry() -> Registry:
    return Registry(
        year=2027,
        campuses=[CampusRecord(code="CENTRAL", name="SEDE CENTRAL", units=["ISW"])],
        units=[
            UnitRecord(code="ISW", name="INGENIERÍA DEL SOFTWARE", campuses=["CENTRAL"])
        ],
        modalities=[ModalityRecord(code="CUATRIMESTRE", name="CUATRIMESTRE", periods=3)],
        terms=[],
    )


class MergePlansTests(unittest.TestCase):
    def test_same_plan_code_merges_degree_pdfs(self) -> None:
        header_diplomado = {
            "ref_sigla": "ISW",
            "plan_code": "B06-2025",
            "carrera_line": "ISW Ingeniería del Software",
            "plan_line": "B06 Ingeniería del Software 2025",
            "grado_raw": "00 Diplomado",
            "enfasis": "",
        }
        header_bachillerato = {
            **header_diplomado,
            "grado_raw": "02 Bachillerato",
        }
        courses_diplomado = [
            {
                "codigo": "ISW-121",
                "materia": "INTRODUCCIÓN A LA INGENIERÍA DEL SOFTWARE",
                "creditos": 3,
                "requisitos_codigos": [],
                "requisito_frase": "",
                "nivel": 1,
                "seccion": "principal",
                "electiva_block": None,
            },
            {
                "codigo": "ISW-221",
                "materia": "INTRODUCCIÓN A LA PROGRAMACIÓN",
                "creditos": 6,
                "requisitos_codigos": ["ISW-121"],
                "requisito_frase": "",
                "nivel": 2,
                "seccion": "principal",
                "electiva_block": None,
            },
        ]
        courses_bachillerato = [
            {
                "codigo": "ISW-721",
                "materia": "PROGRAMACIÓN EN AMBIENTE WEB III",
                "creditos": 3,
                "requisitos_codigos": ["ISW-621"],
                "requisito_frase": "",
                "nivel": 7,
                "seccion": "principal",
                "electiva_block": None,
            },
            {
                "codigo": "ISWEL-I",
                "materia": "ELECTIVA I",
                "creditos": 3,
                "requisitos_codigos": [],
                "requisito_frase": "",
                "nivel": 9,
                "seccion": "principal",
                "electiva_block": None,
            },
            {
                "codigo": "ISWEL-11",
                "materia": "GOBERNANZA Y GESTIÓN DE SEGURIDAD",
                "creditos": 3,
                "requisitos_codigos": [],
                "requisito_frase": "",
                "nivel": None,
                "seccion": "electivos",
                "electiva_block": "I",
            },
            {
                "codigo": "ISW-1121",
                "materia": "PRÁCTICA PROFESIONAL",
                "creditos": 7,
                "requisitos_codigos": [],
                "requisito_frase": "Niveles anteriores aprobados",
                "nivel": 11,
                "seccion": "principal",
                "electiva_block": None,
            },
        ]
        fixtures = {
            "plans/a.pdf": (header_diplomado, courses_diplomado),
            "plans/b.pdf": (header_bachillerato, courses_bachillerato),
            "plans/c.pdf": ({"plan_code": "", "carrera_line": "", "ref_sigla": "", "grado_raw": "", "plan_line": "", "enfasis": ""}, []),
        }

        def fake_extract(path: Path):
            return fixtures[str(path.relative_to(raw))]

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "carreras").mkdir(parents=True)
            (raw / "plans").mkdir(parents=True)
            (raw / "carreras" / "fichas.json").write_text(
                json.dumps(
                    [
                        {
                            "title": "INGENIERÍA DEL SOFTWARE",
                            "url": "https://www.utn.ac.cr/content/isw",
                            "area": "Tecnología",
                            "campus_codes": ["CENTRAL"],
                            "plan_urls": ["https://www.utn.ac.cr/a.pdf"],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            manifest = []
            for index, rel in enumerate(fixtures):
                (raw / rel).write_bytes(b"%PDF-fake")
                manifest.append(
                    {
                        "url": f"https://www.utn.ac.cr/{index}.pdf",
                        "path": rel,
                        "status": "saved",
                        "ficha_urls": ["https://www.utn.ac.cr/content/isw"],
                    }
                )
            (raw / "plans" / "manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            with mock.patch(
                "src.domains.study_plan.processors.extract_plan_pdf",
                side_effect=fake_extract,
            ):
                extraction = process_study_plans(raw, _registry())

        self.assertEqual(len(extraction.plans), 1)
        plan = extraction.plans[0]
        self.assertEqual(plan["externalPlanId"], "B06-2025")
        self.assertEqual(plan["unit"], "ISW")
        self.assertEqual(plan["academicDegree"], "BACHILLERATO UNIVERSITARIO")
        self.assertEqual(plan["firstLevel"], 1)
        self.assertEqual(plan["modality"], "CUATRIMESTRE")
        self.assertEqual(plan["campuses"], ["CENTRAL"])
        self.assertEqual([level["number"] for level in plan["levels"]], [1, 2, 7, 9, 11])
        level9_codes = {
            course["code"]
            for level in plan["levels"]
            if level["number"] == 9
            for course in level["courses"]
        }
        self.assertEqual(level9_codes, {"ISWEL-I", "ISWEL-11"})
        relations = {(r["from"], r["to"], r["type"]) for r in plan["relations"]}
        self.assertIn(("ISW-221", "ISW-121", "PREREQUISITE"), relations)
        self.assertFalse(any(source == "ISW-1121" for source, _, _ in relations))
        self.assertEqual(extraction.diagnostics["phrase_requirements"], 1)
        self.assertEqual(len(extraction.failed_draws), 1)
        codes = {course["code"] for course in extraction.courses}
        self.assertIn("ISW-621", codes)  # stub prerequisite target


if __name__ == "__main__":
    unittest.main()
