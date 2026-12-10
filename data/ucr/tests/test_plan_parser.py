"""Study-plan PDF parser tests with real excerpts from CEA plan PDFs."""

import unittest
from pathlib import Path

from src.domains.catalog.processors import derive_external_plan_id
from src.domains.study_plan.processors import extract_relation_codes
from src.domains.study_plan.processors import normalize_course_code
from src.domains.study_plan.processors import parse_plan_layout_slices
from src.domains.study_plan.processors import parse_plan_plain_pages

# Real plain-mode lines from 420201-2 (Ingenieria Electrica), first page.
ELECTRICA_PLAIN = """\
T P L TP
PRIMER AÑO
I CICLO
EG-I CURSO INTEGRADO DE HUMANIDADES I - - - - --- --- 6
MA-1101 CÁLCULO I 5 - - - --- --- 3
QU-0100 QUÍMICA GENERAL I 4 - - - --- QU-0101 3
SUBTOTAL 18
II CICLO
FS-0210 FÍSICA GENERAL I 4 - - - MA-0250 o MA-1001 o MA-1210 o MA-1101 FS-0211 3
MA-1002 CÁLCULO II 5 - - - MA-1001 o MA-1101 --- 4
SUBTOTAL 18
"""

# Real layout-mode lines from 420705-01 (Computacion e Informatica).
COMPUTACION_LAYOUT = """\
NIVEL Y     NOMBRE DEL CURSO                                                                             HORAS                     REQUISITOS                   CORREQUISITOS                 CRÉDITOS
 SIGLA                                                                                              T    P     L    TP
PRIMER AÑO
I CICLO
EG-I        CURSO INTEGRADO DE HUMANIDADES I                                                        -     -    -     -                   ---                             ---                       6
MA-0291     INTRODUCCIÓN A LA MATEMÁTICA PARA COMPUTACIÓN                                           5     -    -     -                   ---                             ---                       4
SUBTOTAL                       18
SEGUNDO AÑO
III CICLO
MA-0294     CÁLCULO PARA COMPUTACIÓN II                                                             5     -    -     -                MA-0293                        MA-0292                       4
MA-0292     ÁLGEBRA LINEAL PARA COMPUTACIÓN                                                         5     -    -     -                MA-0291                            ---                       4
"""

# Real plain lines from 540101-2 (Farmacia): layout extraction returns
# empty for this rotated PDF; plain parsing still yields courses.
FARMACIA_PLAIN = """\
PRIMER AÑO
I CICLO
FS-0132 FÍSICA APLICADA A FARMACIA 6 - - - --- MA-1210 o MA-0225 o 3
MA-1001, FS-0133
B-0106 BIOLOGÍA GENERAL 4 - - - --- B-0107 3
"""


class PlanPlainParserTests(unittest.TestCase):
    def test_curso_basico_nivel_creditos_horas(self) -> None:
        courses = parse_plan_plain_pages([ELECTRICA_PLAIN])
        by_code = {course["code"]: course for course in courses}
        self.assertEqual(by_code["MA1101"]["level_number"], 1)
        self.assertIn("I CICLO", by_code["MA1101"]["level_label"])
        self.assertEqual(by_code["MA1101"]["credits"], 3)
        self.assertEqual(by_code["MA1101"]["weekly_hours"], 5)
        self.assertEqual(by_code["MA1101"]["name"], "CÁLCULO I")

    def test_segundo_ciclo_y_sigla_generica(self) -> None:
        courses = parse_plan_plain_pages([ELECTRICA_PLAIN])
        by_code = {course["code"]: course for course in courses}
        self.assertEqual(by_code["MA1002"]["level_number"], 2)
        self.assertEqual(by_code["EGI"]["credits"], 6)
        self.assertEqual(by_code["EGI"]["weekly_hours"], 0)

    def test_guardia_columna_cero(self) -> None:
        # A wrapped continuation line indented in plain extraction whose
        # text looks like a course must not become a new course.
        text = (
            "I CICLO\n"
            "MA-1001 ALGO 5 - - - --- --- 3\n"
            " FS-9999 NO ES CURSO 3 - - - --- --- 2\n"
        )
        courses = parse_plan_plain_pages([text])
        self.assertEqual([course["code"] for course in courses], ["MA1001"])

    def test_farmacia_plain_parsea_sin_layout(self) -> None:
        courses = parse_plan_plain_pages([FARMACIA_PLAIN])
        by_code = {course["code"]: course for course in courses}
        self.assertEqual(by_code["FS0132"]["credits"], 3)
        self.assertEqual(by_code["FS0132"]["weekly_hours"], 6)
        self.assertIn("MA-1001, FS-0133", by_code["FS0132"]["continuation_lines"])


class PlanOcrContextTests(unittest.TestCase):
    def test_contexto_ocr_ano_sin_tilde_y_ciclo_con_digito(self) -> None:
        # OCR real de Medicina 510201: "PRIMER ANO" / "1 CICLO" / "11 CICLO".
        text = (
            "PRIMER ANO\n"
            "1 CICLO\n"
            "EG-I CURSO INTEGRADO DE HUMANIDADES I - - 6\n"
            "11 CICLO\n"
            "QU-0114 QUIMICA GENERAL INTENSIVA -6 QU-0115 4\n"
        )
        courses = parse_plan_plain_pages(
            [text], guarded_pages=set(), ocr_pages={1}
        )
        by_code = {course["code"]: course for course in courses}
        self.assertEqual(by_code["EGI"]["level_number"], 1)
        # "11 CICLO" es OCR de "II CICLO": supera 10 y se ignora el contexto.
        self.assertEqual(by_code["QU0114"]["level_number"], 1)

    def test_has_text_tras_ocr(self) -> None:
        from src.domains.study_plan.processors import PlanParseResult

        recovered = PlanParseResult(
            pages=2,
            zero_text_pages=2,
            ocr_pages=[1, 2],
            unresolved_zero_pages=[],
            pages_with_text=2,
        )
        self.assertTrue(recovered.has_text)
        self.assertTrue(recovered.complete)
        unreadable = PlanParseResult(
            pages=2, zero_text_pages=2, unresolved_zero_pages=[1, 2]
        )
        self.assertFalse(unreadable.has_text)
        blank_without_total = PlanParseResult(
            pages=2, unresolved_zero_pages=[], blank_pages=[2], pages_with_text=1
        )
        self.assertFalse(blank_without_total.complete)
        blank_with_total = PlanParseResult(
            pages=2,
            unresolved_zero_pages=[],
            blank_pages=[2],
            pages_with_text=1,
            has_closing_total=True,
        )
        self.assertTrue(blank_with_total.complete)


# Real OCR output (tesseract eng --psm 6 @300dpi) of CEA 120307 p.1.
OCR_120307_PSM6 = """\
QUINTO ANO
IX CICLO
LM-1613 METODOS DE INVESTIGACION 4 - - - 4
LM-1590 ADQUISICION DE UNA SEGUNDA LENGUA 3 - - - - - 3
LM-1034 METODOS I 4 - - - - LM-1590, LM-1613 4
OPT- OPTATIVO 3 - - - - --- 3
SUBTOTAL 14
X CICLO
LM-1035 METODOS II 4 - - - LM-1034 4
TOTAL 30
"""


class OcrLadderAndBlankTests(unittest.TestCase):
    def _patch_pdf(self, page_texts, ocr_side_effect, ink=0.0):
        from unittest import mock

        return [
            mock.patch(
                "src.domains.study_plan.processors.extract_page_texts",
                return_value=list(page_texts),
            ),
            mock.patch(
                "src.domains.study_plan.processors.extract_layout_texts",
                return_value=[""] * len(page_texts),
            ),
            mock.patch(
                "src.domains.study_plan.processors.ocr_pdf_page",
                side_effect=ocr_side_effect,
            ),
            mock.patch(
                "src.domains.study_plan.processors.page_ink_fraction",
                return_value=ink,
            ),
            mock.patch(
                "src.domains.study_plan.processors.ocr_available",
                return_value=True,
            ),
        ]

    def test_ladder_recupera_cursos_con_psm6(self) -> None:
        from src.domains.study_plan.processors import process_plan_pdf

        def fake_ocr(path, page, dpi=200, psm=3):
            if (dpi, psm) == (300, 6):
                return OCR_120307_PSM6
            return "basura lateral sin cursos\n" * 5

        patches = self._patch_pdf([""], fake_ocr)
        for patcher in patches:
            patcher.start()
        try:
            result = process_plan_pdf(Path("fake.pdf"))
        finally:
            for patcher in patches:
                patcher.stop()
        codes = {course["code"] for course in result.courses}
        self.assertIn("LM1613", codes)
        self.assertIn("LM1035", codes)
        self.assertTrue(result.has_text)

    def test_pagina_en_blanco_con_total_cierra_completa(self) -> None:
        from src.domains.study_plan.processors import process_plan_pdf

        text_page = (
            "I CICLO\n"
            "MA-1001 CALCULO I 5 - - - --- --- 3\n"
            "TOTAL 36\n"
        )
        patches = self._patch_pdf([text_page, ""], lambda *a, **k: "", ink=0.0)
        for patcher in patches:
            patcher.start()
        try:
            result = process_plan_pdf(Path("fake.pdf"))
        finally:
            for patcher in patches:
                patcher.stop()
        self.assertEqual(result.blank_pages, [2])
        self.assertTrue(result.has_closing_total)
        self.assertTrue(result.complete)

    def test_pagina_en_blanco_sin_total_queda_incompleta(self) -> None:
        from src.domains.study_plan.processors import process_plan_pdf

        text_page = "I CICLO\nMA-1001 CALCULO I 5 - - - --- --- 3\nSUBTOTAL 18\n"
        patches = self._patch_pdf([text_page, ""], lambda *a, **k: "", ink=0.0)
        for patcher in patches:
            patcher.start()
        try:
            result = process_plan_pdf(Path("fake.pdf"))
        finally:
            for patcher in patches:
                patcher.stop()
        self.assertEqual(result.blank_pages, [2])
        self.assertFalse(result.has_closing_total)
        self.assertFalse(result.complete)
        self.assertTrue(result.has_text)

    def test_pgm_dark_fraction(self) -> None:
        from src.infra.pdf import pgm_dark_fraction

        # 2x2, maxval 255: two dark (0), two white (255)
        data = b"P5\n# comentario\n2 2\n255\n" + bytes([0, 255, 0, 255])
        self.assertEqual(pgm_dark_fraction(data), 0.5)
        data_all_white = b"P5 2 2 255\n" + bytes([255, 255, 255, 255])
        self.assertEqual(pgm_dark_fraction(data_all_white), 0.0)


class PlanLayoutParserTests(unittest.TestCase):
    def test_slicing_requisitos_correquisitos(self) -> None:
        slices = parse_plan_layout_slices([COMPUTACION_LAYOUT])
        by_sigla = {entry["sigla"]: entry for entry in slices}
        self.assertEqual(by_sigla["MA-0294"]["req_slice"], "MA-0293")
        self.assertEqual(by_sigla["MA-0294"]["corr_slice"], "MA-0292")
        self.assertEqual(by_sigla["MA-0292"]["req_slice"], "MA-0291")
        self.assertEqual(by_sigla["EG-I"]["cred_slice"], "6")


class RelationAndCodeTests(unittest.TestCase):
    def test_extract_relation_codes(self) -> None:
        self.assertEqual(
            extract_relation_codes("MA-1001 o MA-1101, FS-0210"),
            ["MA1001", "MA1101", "FS0210"],
        )
        self.assertEqual(extract_relation_codes("---"), [])
        self.assertEqual(extract_relation_codes(None), [])

    def test_normalize_course_code(self) -> None:
        self.assertEqual(normalize_course_code("MA-1101"), "MA1101")
        self.assertEqual(normalize_course_code("F 2002"), "F2002")
        self.assertEqual(normalize_course_code("EG-I"), "EGI")

    def test_derive_external_plan_id(self) -> None:
        row = {"codigo": "420201", "plan_label": "Plan 2"}
        self.assertEqual(
            derive_external_plan_id(
                row, "https://cea.ucr.ac.cr/images/planes/Ingenieria/Electrica/420201-2.pdf"
            ),
            ("420201", "420201-2"),
        )
        self.assertEqual(
            derive_external_plan_id(
                row,
                "https://cea.ucr.ac.cr/images/planes/Sedes_Regionales/600503-2_rotated.pdf",
            ),
            ("600503", "600503-2"),
        )
        self.assertEqual(
            derive_external_plan_id(
                {"codigo": "320103", "plan_label": "Plan 1"},
                "https://cea.ucr.ac.cr/images/planes/Ciencias_Sociales/Educacion/Administracion_Educativa/320103.pdf",
            ),
            ("320103", "320103-1"),
        )
        self.assertEqual(
            derive_external_plan_id(
                {"codigo": "110316", "plan_label": "Plan 1"},
                "https://cea.ucr.ac.cr/images/planes/Artes/Artes_Musicales/LICENCIATURA%20EN%20MSICA_rotated.pdf",
            ),
            ("110316", "110316-1"),
        )
        self.assertEqual(
            derive_external_plan_id(
                {"codigo": "420602", "plan_label": "Plan 1"},
                "https://cea.ucr.ac.cr/images/planes/Ingenieria/Arquitectura/%20420602-1.pdf?rvn=1",
            ),
            ("420602", "420602-1"),
        )


if __name__ == "__main__":
    unittest.main()
