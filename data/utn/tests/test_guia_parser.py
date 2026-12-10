"""Guide parser tests with real Jasper text-layer rows (spike fixtures)."""

from __future__ import annotations

import unittest

from src.domains.offering.guia_parser import find_code
from src.domains.offering.guia_parser import is_footer_or_header
from src.domains.offering.guia_parser import parse_buffer
from src.domains.offering.guia_parser import parse_guia_lines
from src.domains.offering.guia_parser import parse_schedule


class FindCodeTests(unittest.TestCase):
    def test_glued_aula_and_room_codes(self) -> None:
        cases = [
            ("VILLALOBOS VARGAS CARLOS EDUARDO302AAI-1011 ADMINISTRACIÓN", "AAI-1011"),
            ("ARGUELLO MURILLO MARCELO ALONSOA-02AA-0311 PLANEAMIENTO", "AA-0311"),
            ("SANCHEZ PORRAS BENHIL JOSEAula UNEDAAI-111 METODOLOGÍA", "AAI-111"),
            ("402AAI-1011 ADMINISTRACIÓN", "AAI-1011"),
            ("PROFESOR XAula 5IDCAD01 INGLÉS I", "IDCAD01"),
            ("PROFESOR XAula 3MP-TFG TRABAJO FINAL", "MP-TFG"),
            ("PROFESOR XAula 3TCU-104A TRABAJO COMUNAL", "TCU-104A"),
        ]
        for rest, expected in cases:
            with self.subTest(rest=rest):
                found = find_code(rest)
                self.assertIsNotNone(found)
                self.assertEqual(found[2], expected)  # type: ignore[union-attr]

    def test_no_code_returns_none(self) -> None:
        self.assertIsNone(find_code("PROFESOR XAula 101 PPS TUTORÍA"))


class ParseBufferTests(unittest.TestCase):
    def test_san_carlos_row(self) -> None:
        row = parse_buffer(
            "30 0 VILLALOBOS VARGAS CARLOS EDUARDO302AAI-1011 "
            "ADMINISTRACIÓN ESTRATÉGICA EN 1 K de 18:00 a 21:59Presencial",
            "SANCARLOS",
        )
        self.assertNotIn("parse_error", row)
        self.assertEqual(row["codigo"], "AAI-1011")
        self.assertEqual(row["profesor"], "VILLALOBOS VARGAS CARLOS EDUARDO")
        self.assertEqual(row["aula"], "302")
        self.assertEqual(row["materia"], "ADMINISTRACIÓN ESTRATÉGICA EN")
        self.assertEqual(row["grupo"], "1")
        self.assertEqual(row["tipo"], "Presencial")
        self.assertEqual(row["cupo"], "30")
        self.assertEqual(row["matriculados"], "0")

    def test_central_row_with_building_classroom(self) -> None:
        row = parse_buffer(
            "35 0 ARGUELLO MURILLO MARCELO ALONSOA-02AA-0311 "
            "PLANEAMIENTO ESTRATÉGICO 1 M de 18:00 a 21:59Híbrido",
            "CENTRAL",
        )
        self.assertEqual(row["codigo"], "AA-0311")
        self.assertEqual(row["profesor"], "ARGUELLO MURILLO MARCELO ALONSO")
        self.assertEqual(row["aula"], "A-02")
        self.assertEqual(row["tipo"], "Híbrido")

    def test_uned_classroom_marker(self) -> None:
        row = parse_buffer(
            "35 0 SANCHEZ PORRAS BENHIL JOSEAula UNEDAAI-111 "
            "METODOLOGÍA DE LA INVESTIGACIÓN 2 M de 08:00 a 11:59Presencial",
            "SANCARLOS",
        )
        self.assertEqual(row["codigo"], "AAI-111")
        self.assertEqual(row["profesor"], "SANCHEZ PORRAS BENHIL JOSE")
        self.assertEqual(row["aula"], "Aula UNED")
        self.assertEqual(row["grupo"], "2")

    def test_letter_code_tfg(self) -> None:
        row = parse_buffer(
            "30 0 MONTERO ALVARADO MELISSA"
            "AulaMP-TFG TRABAJO FINAL DE GRADUACIÓN 1 D de 17:00 a 20:59Presencial",
            "CFPTE",
        )
        self.assertEqual(row["codigo"], "MP-TFG")
        self.assertEqual(row["profesor"], "MONTERO ALVARADO MELISSA")
        self.assertEqual(row["aula"], "Aula")

    def test_no_hyphen_institutional_code(self) -> None:
        row = parse_buffer(
            "30 0 PROFESOR XAula 5IDCAD01 INGLÉS I 1 L de 08:00 a 11:59Presencial",
            "CENTRAL",
        )
        self.assertEqual(row["codigo"], "IDCAD01")
        self.assertEqual(row["aula"], "Aula 5")

    def test_unparseable_code_row(self) -> None:
        row = parse_buffer("25 0 PROFESOR XAula 101PPS TUTORÍA 1 Presencial", "ATENAS")
        self.assertEqual(row.get("parse_error"), "no_code")


class ScheduleTests(unittest.TestCase):
    def test_single_session_wednesday_k(self) -> None:
        sessions, invalid = parse_schedule("K de 18:00 a 21:59")
        self.assertEqual(invalid, 0)
        self.assertEqual(
            sessions, [{"weekday": 3, "startsAt": "18:00", "endsAt": "21:59"}]
        )

    def test_multi_session(self) -> None:
        sessions, invalid = parse_schedule("L de 08:00 a 11:59 // K de 18:00 a 21:59")
        self.assertEqual(invalid, 0)
        self.assertEqual([s["weekday"] for s in sessions], [1, 3])

    def test_end_before_start_is_invalid(self) -> None:
        sessions, invalid = parse_schedule("K de 14:00 a 13:59")
        self.assertEqual(sessions, [])
        self.assertEqual(invalid, 1)

    def test_empty_schedule(self) -> None:
        sessions, invalid = parse_schedule("")
        self.assertEqual(sessions, [])
        self.assertEqual(invalid, 0)


class GuiaLinesTests(unittest.TestCase):
    def test_header_period_campus_and_rows(self) -> None:
        lines = [
            "Sede Central",
            "UTN Sede Central",
            "Depto. Registro",
            "Reporte de Horarios por Materia",
            " Periodo I - 2027",
            "Materia Cupo Mat. ProfesorAulaGr. HorarioTipo",
            "35 0 ARGUELLO MURILLO MARCELO ALONSOA-02AA-0311 "
            "PLANEAMIENTO ESTRATÉGICO 1 M de 18:00 a 21:59Híbrido",
            "1Impresión: 07/12/2026",
            "35 0 HERRERA OVIEDO STEVEN GERARDOA-02AA-0312 "
            "ÉTICA PROFESIONAL PARA LA GESTIÓN ADUANERA 1 K de 18:00 a 21:59Híbrido",
        ]
        parsed = parse_guia_lines(lines)
        self.assertEqual(parsed["campus"], "CENTRAL")
        self.assertEqual(parsed["period"], 1)
        self.assertEqual(parsed["year"], 2027)
        self.assertEqual(len(parsed["rows"]), 2)
        self.assertEqual(parsed["rows"][0]["codigo"], "AA-0311")

    def test_footer_detection(self) -> None:
        self.assertTrue(is_footer_or_header("Materia Cupo Mat. ProfesorAulaGr. HorarioTipo"))
        self.assertTrue(is_footer_or_header("2Impresión: 07/12/2026"))
        self.assertTrue(is_footer_or_header(" Periodo I - 2027"))
        self.assertFalse(is_footer_or_header("35 0 PROFESOR XAula 1AA-1011 MATERIA 1"))


if __name__ == "__main__":
    unittest.main()
