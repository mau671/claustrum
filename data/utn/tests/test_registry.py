"""Registry, calendar and discovery tests (spike fixtures)."""

from __future__ import annotations

import unittest

from src.domains.registry import calendar_file_priority
from src.domains.registry import parse_calendar_events
from src.infra.utn_site.client import drive_file_id
from src.infra.utn_site.client import drive_download_url
from src.infra.utn_site.client import filename_from_content_disposition
from src.infra.utn_site.discovery import campus_code_from_name
from src.infra.utn_site.discovery import extract_sedes_from_lines
from src.infra.utn_site.discovery import normalize_plan_url
from src.infra.utn_site.pdf import clean_plan_code
from src.infra.utn_site.pdf import parse_plan_header


class CampusMappingTests(unittest.TestCase):
    def test_name_variants(self) -> None:
        self.assertEqual(campus_code_from_name("Sede Central"), "CENTRAL")
        self.assertEqual(campus_code_from_name("Sede de Atenas"), "ATENAS")
        self.assertEqual(campus_code_from_name("Sede de Guanacaste"), "GUANACASTE")
        self.assertEqual(campus_code_from_name("Sede de San Carlos"), "SANCARLOS")
        self.assertEqual(campus_code_from_name("Sede del Pacífico"), "PACIFICO")
        self.assertEqual(campus_code_from_name("Sede Pacifico"), "PACIFICO")
        self.assertEqual(
            campus_code_from_name(
                "Centro de Formación Pedagógica y Tecnología Educativa"
            ),
            "CFPTE",
        )
        self.assertIsNone(campus_code_from_name("Sede de Liberia"))

    def test_director_table(self) -> None:
        lines = [
            "Director de Carrera",
            "NOMBRE DEL DIRECTOR",
            "Sede Central",
            "Sede de San Carlos",
            "Bachillerato",
            "Sedes",
            "Sede de Atenas",
        ]
        self.assertEqual(
            extract_sedes_from_lines(lines), ["CENTRAL", "SANCARLOS"]
        )

    def test_taxonomy_fallback(self) -> None:
        lines = ["relleno"] * 210 + ["Sedes", "Sede de Guanacaste", "Otra"]
        self.assertEqual(extract_sedes_from_lines(lines), ["GUANACASTE"])

    def test_fallback_skips_navigation_menu(self) -> None:
        lines = (
            ["relleno"] * 210
            + [
                "Sedes", "Sede Central", "Sede de Atenas", "Sede de Guanacaste",
                "Sede de San Carlos", "Sede del Pacífico",
            ]
            + ["relleno"] * 10
            + ["Sedes", "Sede de Guanacaste", "Grado"]
        )
        self.assertEqual(extract_sedes_from_lines(lines), ["GUANACASTE"])


class CalendarTests(unittest.TestCase):
    LINES = [
        "I CUATRIMESTRE 2026",
        "DEL 19 DE ENERO AL 17 DE MAYO",
        "ACTIVIDADES FECHAS",
        "Inicio del periodo lectivo",
        "",
        "19 de enero",
        "Fin del periodo lectivo",
        "",
        "3 de mayo",
        "II CUATRIMESTRE 2026",
        "DEL 18 DE MAYO AL 13 DE SETIEMBRE",
        "Inicio del periodo lectivo",
        "",
        "18 de mayo",
    ]

    def test_events_for_requested_year(self) -> None:
        events = parse_calendar_events(self.LINES, 2026)
        first = {event["type"]: event["date"] for event in events[(2026, 1)]}
        self.assertEqual(first["PERIOD_START"], "2026-01-19")
        self.assertEqual(first["PERIOD_END"], "2026-05-17")
        self.assertEqual(first["LECTIVE_START"], "2026-01-19")
        self.assertEqual(first["LECTIVE_END"], "2026-05-03")
        second = {event["type"]: event["date"] for event in events[(2026, 2)]}
        self.assertEqual(second["PERIOD_END"], "2026-09-13")

    def test_other_year_has_no_events(self) -> None:
        self.assertEqual(parse_calendar_events(self.LINES, 2027), {})

    def test_official_calendar_of_requested_year_wins(self) -> None:
        official_2027 = ["Calendario Institucional 2027 V.2"]
        official_2026 = ["Calendario Institucional 2026 V.5"]
        summary_2027 = ["Calendario Institucional 2027 Por Procesos V.2"]
        self.assertLess(
            calendar_file_priority(official_2027, 2027),
            calendar_file_priority(official_2026, 2027),
        )
        self.assertLess(
            calendar_file_priority(official_2027, 2027),
            calendar_file_priority(summary_2027, 2027),
        )


class DiscoveryHelpersTests(unittest.TestCase):
    def test_drive_file_id(self) -> None:
        self.assertEqual(
            drive_file_id(
                "https://drive.google.com/file/d/1AbC_dEf-123/view?usp=drive_link"
            ),
            "1AbC_dEf-123",
        )
        self.assertEqual(drive_file_id("1AbC_dEf-123"), "1AbC_dEf-123")
        self.assertIsNone(drive_file_id("https://www.utn.ac.cr/carreras"))
        self.assertIn("export=download", drive_download_url("XyZ-123"))
        self.assertIn("confirm=t", drive_download_url("XyZ-123", "t"))

    def test_content_disposition_filename(self) -> None:
        header = 'attachment; filename="Listado de Horarios IC2027 CFPTE.pdf"'
        self.assertEqual(
            filename_from_content_disposition(header),
            "Listado de Horarios IC2027 CFPTE.pdf",
        )
        self.assertIsNone(filename_from_content_disposition(""))

    def test_plan_url_nfc_normalization(self) -> None:
        nfd = (
            "https://www.utn.ac.cr/sites/default/files/carreras/"
            "Diplomado%20en%20Tecnologi%CC%81as%20Informa%CC%81ticas%202025.pdf"
        )
        nfc = (
            "https://www.utn.ac.cr/carreras/field_plan_estudios/"
            "Bachillerato%20en%20Ingenier%C3%ADa%20del%20Software%202025.pdf"
        )
        self.assertNotEqual(nfd, nfc)
        normalized_nfd = normalize_plan_url(nfd)
        self.assertIn("Tecnologías", normalized_nfd)  # type: ignore[arg-type]
        # Same URL written NFD and NFC collapses to one normalized form.
        reencoded = normalize_plan_url(
            "https://www.utn.ac.cr/sites/default/files/carreras/"
            "Diplomado en Tecnologías Informáticas 2025.pdf"
        )
        self.assertEqual(normalized_nfd, reencoded)

    def test_plan_header_variants(self) -> None:
        header = parse_plan_header(["P_GEC B04-2021", "Carrera: GEC Turismo"])
        self.assertEqual((header["ref_sigla"], header["plan_code"]), ("GEC", "B04-2021"))
        header = parse_plan_header(["Réf. : P_COEX B08-2024", "Carrera: COEX Comercio"])
        self.assertEqual(header["plan_code"], "B08-2024")
        header = parse_plan_header(["P_ISOA L04B-2021Bach", "Carrera: ISOA Salud"])
        self.assertEqual(header["plan_code"], "L04B-2021")
        header = parse_plan_header(
            ["Plan: B06 Ingeniería del Software 2025", "Carrera: ISW Software"]
        )
        self.assertEqual(header["plan_code"], "B06-2025")
        self.assertEqual(clean_plan_code("L01TM-2018-TM"), "L01TM-2018-TM")


if __name__ == "__main__":
    unittest.main()
