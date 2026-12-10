"""Parser unit tests with fixtures taken from the measured spike outputs."""

from __future__ import annotations

import unittest

from src.domains.offering.processors import hhmm_to_hh_mm
from src.domains.offering.processors import parse_meeting_time
from src.domains.offering.processors import reorder_professor_name
from src.domains.offering.processors import resolve_section_campus
from src.domains.offering.processors import section_professors
from src.domains.registry import TERM_SUFFIX_MAP
from src.domains.registry import build_post_associations
from src.domains.registry import resolve_campus_code
from src.domains.registry import term_key_from_banner_code
from src.domains.study_plan.processors import infer_academic_degree
from src.domains.study_plan.processors import parse_plan_text
from src.infra.una_api.endpoints.banner8 import normalize_course_code
from src.infra.una_api.endpoints.banner8 import parse_course_detail_html
from src.infra.una_api.endpoints.banner8 import parse_crn_detail_html
from src.infra.una_api.endpoints.banner8 import split_course_code
from src.infra.una_api.endpoints.calendar import parse_calendar_html
from src.infra.una_api.endpoints.dspace import parse_item_page
from src.infra.una_api.endpoints.dspace import slugify_filename
from src.infra.una_api.endpoints.wp import extract_dspace_handle_ids


class TermSuffixTests(unittest.TestCase):
    def test_every_documented_suffix_maps(self) -> None:
        expected = {
            "202610": (2026, "CICLO", 1),
            "202620": (2026, "CICLO", 2),
            "202695": (2026, "VERANO", 1),
            "202605": (2026, "TRIMESTRE", 1),
            "202615": (2026, "TRIMESTRE", 2),
            "202625": (2026, "TRIMESTRE", 3),
            "202603": (2026, "CUATRIMESTRE", 1),
            "202613": (2026, "CUATRIMESTRE", 2),
            "202623": (2026, "CUATRIMESTRE", 3),
            "202600": (2026, "ANUAL", 1),
        }
        self.assertEqual(len(TERM_SUFFIX_MAP), 10)
        for code, (year, modality, period) in expected.items():
            key = term_key_from_banner_code(code)
            self.assertIsNotNone(key, code)
            self.assertEqual((key.year, key.modality, key.period), (year, modality, period))

    def test_unknown_codes_return_none(self) -> None:
        for code in ("202630", "20261", "abcdef", "", None):
            self.assertIsNone(term_key_from_banner_code(code), code)


class CampusResolveTests(unittest.TestCase):
    def test_wp_campus_names_map_to_banner_codes(self) -> None:
        cases = {
            "Campus Omar Dengo": "HO",
            "Campus Benjamín Núñez": "HB",
            "Campus Pérez Zeledón": "BP",
            "Campus Liberia": "CL",
            "Campus Nicoya": "CN",
            "Campus Coto": "BC",
            "Campus Sarapiquí": "HS",
            "Sede Interuniversitaria": "SA",
        }
        for name, code in cases.items():
            self.assertEqual(resolve_campus_code(name), code, name)

    def test_banner_descriptions_and_codes(self) -> None:
        self.assertEqual(resolve_campus_code("Sec.Reg.Ctrl.Occ.Camp.Alajuela"), "SA")
        self.assertEqual(resolve_campus_code("SRHNC-Campus Sarapiqu&iacute;"), "HS")
        self.assertEqual(resolve_campus_code("SRCh: Campus Liberia"), "CL")
        self.assertEqual(resolve_campus_code("ho"), "HO")
        self.assertIsNone(resolve_campus_code("UCR: Limón"))


class ProfessorNameTests(unittest.TestCase):
    def test_display_name_is_reordered(self) -> None:
        self.assertEqual(
            reorder_professor_name("CARRANZA MARCHENA, PRISCILLA"),
            "PRISCILLA CARRANZA MARCHENA",
        )
        self.assertEqual(
            reorder_professor_name("LOPEZ LOPEZ, EDDIER"), "EDDIER LOPEZ LOPEZ"
        )

    def test_name_without_comma_is_kept(self) -> None:
        self.assertEqual(reorder_professor_name("  SIN PROFESOR  "), "SIN PROFESOR")
        self.assertEqual(reorder_professor_name(""), "")

    def test_section_professors_use_section_faculty_only(self) -> None:
        section = {
            "faculty": [
                {"displayName": "CARRANZA MARCHENA, PRISCILLA", "emailAddress": "x@una.cr"},
                {"displayName": "SIN PROFESOR ASIGNADO"},
            ],
            "meetingsFaculty": [
                {"faculty": [{"displayName": "OTRO, PROFESOR"}], "meetingTime": {}}
            ],
        }
        self.assertEqual(
            section_professors(section),
            [{"fullName": "PRISCILLA CARRANZA MARCHENA"}],
        )


class MeetingTimeTests(unittest.TestCase):
    def test_hhmm_conversion(self) -> None:
        self.assertEqual(hhmm_to_hh_mm("1300"), "13:00")
        self.assertEqual(hhmm_to_hh_mm("0900"), "09:00")
        self.assertEqual(hhmm_to_hh_mm("900"), "09:00")
        self.assertIsNone(hhmm_to_hh_mm("2400"))
        self.assertIsNone(hhmm_to_hh_mm(""))
        self.assertIsNone(hhmm_to_hh_mm(None))

    def test_meeting_with_building_and_room(self) -> None:
        meetings, invalid = parse_meeting_time(
            {
                "monday": True,
                "tuesday": False,
                "beginTime": "1300",
                "endTime": "1710",
                "building": "N201CL",
                "room": "12",
                "campus": "CL",
            }
        )
        self.assertEqual(invalid, 0)
        self.assertEqual(
            meetings,
            [
                {
                    "weekday": 1,
                    "startsAt": "13:00",
                    "endsAt": "17:10",
                    "classroom": "N201CL-12",
                }
            ],
        )

    def test_meeting_building_only_and_multiple_weekdays(self) -> None:
        meetings, invalid = parse_meeting_time(
            {
                "tuesday": True,
                "thursday": True,
                "beginTime": "0900",
                "endTime": "1130",
                "building": "S201CC",
                "room": None,
            }
        )
        self.assertEqual(invalid, 0)
        self.assertEqual([m["weekday"] for m in meetings], [2, 4])
        self.assertEqual(meetings[0]["classroom"], "S201CC")

    def test_meeting_without_room_or_building(self) -> None:
        meetings, invalid = parse_meeting_time(
            {"friday": True, "beginTime": "1300", "endTime": "1620"}
        )
        self.assertEqual(invalid, 0)
        self.assertIsNone(meetings[0]["classroom"])

    def test_invalid_meeting_is_counted(self) -> None:
        meetings, invalid = parse_meeting_time(
            {"monday": False, "beginTime": "", "endTime": ""}
        )
        self.assertEqual(meetings, [])
        self.assertEqual(invalid, 1)

    def test_section_campus_prefers_meeting_code_then_description(self) -> None:
        section = {
            "campusDescription": "Campus Omar Dengo",
            "meetingsFaculty": [
                {"meetingTime": {"campus": "EP", "building": "E101BM"}}
            ],
        }
        self.assertEqual(resolve_section_campus(section), "HO")
        alajuela = {
            "campusDescription": "Sec.Reg.Ctrl.Occ.Camp.Alajuela",
            "meetingsFaculty": [{"meetingTime": {"campus": None}}],
        }
        self.assertEqual(resolve_section_campus(alajuela), "SA")
        sarapiqui = {
            "campusDescription": "SRHNC-Campus Sarapiqu&iacute;",
            "meetingsFaculty": [{"meetingTime": {}}],
        }
        self.assertEqual(resolve_section_campus(sarapiqui), "HS")


class WpAssociationTests(unittest.TestCase):
    def fixture(self) -> tuple[list[dict], dict]:
        taxonomies = {
            "campus": [
                {"id": 426, "slug": "campus-omar-dengo", "name": "Campus Omar Dengo"},
                {
                    "id": 431,
                    "slug": "sede-interuniversitaria",
                    "name": "Sede Interuniversitaria",
                },
            ],
            "grado_academico": [
                {"id": 388, "slug": "licenciatura", "name": "Licenciatura"}
            ],
            "categories": [
                {
                    "id": 283,
                    "slug": "facultad-de-ciencias-exactas-y-naturales",
                    "name": "Facultad de Ciencias Exactas y Naturales",
                    "parent": 0,
                },
                {
                    "id": 284,
                    "slug": "escuela-de-ciencias-biologicas",
                    "name": "Escuela de Ciencias Biológicas",
                    "parent": 283,
                },
            ],
        }
        posts = [
            {
                "id": 6349,
                "slug": "ingenieria-en-biotecnologia-aplicada",
                "title": {"rendered": "Ingeniería en Biotecnología Aplicada"},
                "content": {
                    "rendered": (
                        '<a href="https://documentos.una.ac.cr/bitstream/handle/'
                        "unadocs/19199/EC%20LIC%20INGEN%20BIOTEC%20APLIC.pdf"
                        '?sequence=1&amp;isAllowed=y">Plan</a>'
                        '<a href="https://documentos.una.ac.cr/handle/unadocs/19199">'
                        "Item</a>"
                    )
                },
                "campus": [426, 431],
                "grado_academico": [388],
                "categories": [284, 283],
            }
        ]
        return posts, taxonomies

    def test_post_resolves_unit_campuses_degrees_and_handles(self) -> None:
        posts, taxonomies = self.fixture()
        associations, diagnostics = build_post_associations(posts, taxonomies)
        self.assertEqual(len(associations), 1)
        assoc = associations[0]
        self.assertEqual(assoc["unit_code"], "escuela-de-ciencias-biologicas")
        self.assertEqual(assoc["unit_name"], "ESCUELA DE CIENCIAS BIOLÓGICAS")
        self.assertEqual(assoc["faculty_code"], "facultad-de-ciencias-exactas-y-naturales")
        self.assertEqual(
            assoc["faculty_name"], "FACULTAD DE CIENCIAS EXACTAS Y NATURALES"
        )
        self.assertEqual(assoc["campus_codes"], ["HO", "SA"])
        self.assertEqual(assoc["grados"], ["Licenciatura"])
        self.assertEqual(assoc["handles"], ["19199"])
        self.assertEqual(diagnostics["posts_without_unit"], 0)

    def test_handle_extraction_dedupes_bitstream_and_item_links(self) -> None:
        content = (
            '<a href="/handle/unadocs/13581">Lopez</a>'
            '<a href="/bitstream/handle/unadocs/13581/Bach.pdf?sequence=1">Pdf</a>'
            '<a href="/bitstream/handle/unadocs/13601/B.pdf">Otro</a>'
        )
        self.assertEqual(extract_dspace_handle_ids(content), ["13581", "13601"])


DSPACE_FIXTURE = """\
NIVEL CICLO CÓDIGO NOMBRE DEL CURSO No. CRÉDITOS HORAS POR SEMANA* T P L EI HT HD
I I EIF200 Fundamentos de Informática 3 2 2 0 4 8 4
I I GEN Estudios Generales I 3 0 0 0 0 8 0
I I EST GEN Estudios Generales II 3 0 0 0 no 0 8 0
I II MVB500 Zoología 3 3 0 0 no 3 6 3
I II MVB500L Zoología-Laboratorio 0 0 0 2 si 0 2 2
II I FIY 310L Laboratorio de Física General I 1 0 0 3A 0 0 0 3 3
II I Por asignar Biología general 3 3 0 0 0 0 5 8 3
  QUX101L Laboratorio de Química General I 1 0 0 3 0 0 0 3 3
III I EIF200 Curso repetido 3 2 2 0 4 8 4
"""


class DSpacePlanTextTests(unittest.TestCase):
    def test_rows_levels_codes_and_skips(self) -> None:
        rows, diagnostics = parse_plan_text(DSPACE_FIXTURE)
        by_code = {row["code"]: row for row in rows}
        self.assertEqual(set(by_code), {"EIF200", "MVB500", "MVB500L", "FIY310L", "QUX101L"})
        self.assertEqual(by_code["EIF200"]["credits"], 3)
        self.assertEqual(by_code["EIF200"]["weekly_hours"], 8)
        self.assertEqual(by_code["EIF200"]["level"], 1)
        self.assertEqual(by_code["MVB500"]["ciclo"], 2)
        self.assertEqual(by_code["MVB500L"]["credits"], 0)
        self.assertEqual(by_code["MVB500L"]["weekly_hours"], 2)
        self.assertEqual(by_code["FIY310L"]["level"], 2)
        self.assertEqual(by_code["QUX101L"]["level"], 2)
        self.assertEqual(by_code["QUX101L"]["ciclo"], 1)
        self.assertEqual(diagnostics["skipped_no_code"], 3)
        self.assertEqual(diagnostics["skipped_duplicate"], 1)
        self.assertEqual(diagnostics["rows_kept"], 5)

    def test_degree_inference_from_filename(self) -> None:
        self.assertEqual(
            infer_academic_degree("13581_Bach._20Informatica.pdf", []),
            "BACHILLERATO UNIVERSITARIO",
        )
        self.assertEqual(
            infer_academic_degree("13601_LIC_ADMINISTRACION_GESTION_FINANCIERA.pdf", []),
            "LICENCIATURA",
        )
        self.assertEqual(
            infer_academic_degree("MA_ADMIN_RR.HH.pdf", ["Maestría"]), "MAESTRÍA"
        )
        self.assertEqual(
            infer_academic_degree("plan.pdf", ["Licenciatura"]), "LICENCIATURA"
        )

    def test_item_page_bitstreams_and_slug(self) -> None:
        page_html = """
        <html><body><h2>Ingeniería en Sistemas</h2>
        <a href="/bitstream/handle/unadocs/13581/Bach.%20Informatica.pdf?sequence=1&amp;isAllowed=y">Bach</a>
        <a href="/bitstream/handle/unadocs/13581/Lic.%20Informatica.pdf?sequence=2&amp;isAllowed=y">Lic</a>
        <a href="/bitstream/handle/unadocs/13581/Bach.%20Informatica.pdf?sequence=1&amp;isAllowed=y">Bach</a>
        </body></html>
        """
        page = parse_item_page(page_html, "13581")
        self.assertEqual(page["title"], "Ingeniería en Sistemas")
        self.assertEqual(len(page["bitstreams"]), 2)
        self.assertEqual(page["bitstreams"][0]["filename"], "Bach. Informatica.pdf")
        self.assertEqual(
            slugify_filename("EC LIC INGEN BIOTEC APLIC.pdf"),
            "ec-lic-ingen-biotec-aplic",
        )


class Banner8ParseTests(unittest.TestCase):
    def test_course_detail_conjunction(self) -> None:
        html_text = """
        <html><body><pre>
        EIF 401 - Ingeniería de sistemas II
        4.000 Horas crédito
        Tipos de Horario:
        Teoría y laboratorio
        Facult. de Exactas y Naturales División
        Atributos de Curso:
        Prerrequisitos:
        PREGRADO Y GRADO nivel
        EIF 210
        Calificación Mínima de 7.00
        Regresar a Anterior
        </pre></body></html>
        """
        detail = parse_course_detail_html(html_text)
        self.assertEqual(detail["credits"], 4)
        self.assertIn("Ingeniería de sistemas II", detail["name"])
        self.assertEqual(detail["faculty"], "Facult. de Exactas y Naturales")
        self.assertEqual(detail["prereq_codes"], ["EIF210"])
        self.assertFalse(detail["has_disjunction"])

    def test_course_detail_disjunction(self) -> None:
        html_text = """
        <html><body><pre>
        EIF 201 - Programación I
        4.000 Horas crédito
        Prerrequisitos:
        PREGRADO Y GRADO nivel
        EIF 200
        Calificación Mínima de 7.00 y (PREGRADO Y GRADO nivel
        MAY 220
        Calificación Mínima de 7.00 o PREGRADO Y GRADO nivel
        MAX 082
        Calificación Mínima de 7.00 o PREGRADO Y GRADO nivel
        MAT 001
        Calificación Mínima de 7.00)
        Regresar a Anterior
        </pre></body></html>
        """
        detail = parse_course_detail_html(html_text)
        self.assertEqual(detail["credits"], 4)
        self.assertEqual(
            detail["prereq_codes"],
            ["EIF200", "MAY220", "MAX082", "MAT001"],
        )
        self.assertTrue(detail["has_disjunction"])

    def test_faculty_line_after_multiline_schedule_types(self) -> None:
        html_text = """
        <html><body><pre>
        QUD 400 - Química General para Ingenierías
        4.000 Horas crédito
        Tipos de Horario:
        Teoría
        , Teoría y laboratorio,
        Laboratorio
        Todas las Secciones para este Curso
        Facult. de Exactas y Naturales División
        Atributos de Curso:
        </pre></body></html>
        """
        detail = parse_course_detail_html(html_text)
        self.assertEqual(detail["faculty"], "Facult. de Exactas y Naturales")

    def test_course_detail_without_prerequisites(self) -> None:
        html_text = """
        <html><body><pre>
        EIF 200 - Fundamentos de informática
        3.000 Horas crédito
        Regresar a Anterior
        </pre></body></html>
        """
        detail = parse_course_detail_html(html_text)
        self.assertEqual(detail["credits"], 3)
        self.assertEqual(detail["prereq_codes"], [])

    def test_split_and_normalize_course_codes(self) -> None:
        self.assertEqual(split_course_code("QUY515L"), ("QUY", "515", "L"))
        self.assertEqual(split_course_code("EIF401"), ("EIF", "401", ""))
        self.assertEqual(split_course_code("BIJ002OP"), ("BIJ", "002", "OP"))
        self.assertEqual(split_course_code("ND1008"), ("ND", "1008", ""))
        self.assertEqual(normalize_course_code("EIF-401"), "EIF401")
        self.assertEqual(normalize_course_code("FIY 310L"), "FIY310L")
        with self.assertRaises(ValueError):
            split_course_code("GEN")

    def test_fetch_retries_with_full_suffix_number(self) -> None:
        from src.infra.una_api.endpoints.banner8 import Banner8Client

        calls: list[tuple[str, str]] = []

        def fake_get_html(path, params):  # noqa: ANN001 - test stub
            calls.append((params["crse_numb_in"], params["cat_term_in"]))
            if params["crse_numb_in"] == "010":
                return "<html><body><pre>No hay cursos a desplegar</pre></body></html>"
            return (
                "<html><body><pre>IDX 010O - Proyecto\n3.000 Horas crédito\n"
                "Tipos de Horario:\nTeoría\n"
                "Facultad de Ciencias Sociales División\n</pre></body></html>"
            )

        client = Banner8Client.__new__(Banner8Client)
        client._get_html = fake_get_html  # type: ignore[method-assign]
        detail = client.fetch_course_detail("IDX010O", "202610")
        self.assertEqual(calls, [("010", "202610"), ("010O", "202610")])
        self.assertEqual(detail["faculty"], "Facultad de Ciencias Sociales")
        self.assertEqual(detail["credits"], 3)

    def test_crn_detail_capacity(self) -> None:
        html_text = """
        <html><body><pre>
        Disponibilidad de Inscripción
        Capacidad
        Real
        Restante
        Lugares
        20
        18
        2
        </pre></body></html>
        """
        detail = parse_crn_detail_html(html_text)
        self.assertEqual(detail["capacity"], 20)
        self.assertEqual(detail["enrolled"], 18)
        self.assertEqual(detail["seats_available"], 2)
        self.assertIsNone(parse_crn_detail_html("<html></html>")["capacity"])


CALENDAR_FIXTURE = """
<html><body><article>
<h1>Fechas importantes de matrícula 2026</h1>
I Trimestre y I Cuatrimestre
Publicación padrón de citas de matrícula:
5 de enero
Matrícula vía web:
6 y 7 de enero
Periodo lectivo:
Trimestre : del 12 de enero al 11 de abril
Cuatrimestre : del 12 de enero al 25 de abril
I Ciclo
Publicación padrón de citas de matrícula:
6 de enero
Matrícula vía web:
7 al 9 de enero
Periodo lectivo: 16 de febrero al 13 de junio
Exámenes finales: 15 al 20 de junio
</article></body></html>
"""


class CalendarParseTests(unittest.TestCase):
    def test_cycle_and_combined_blocks(self) -> None:
        events, diagnostics = parse_calendar_html(CALENDAR_FIXTURE, 2026)
        self.assertTrue(diagnostics["applies_to_year"])
        by_key = {
            (event["modality"], event["period"], event["label"]): event["value"]
            for event in events
        }
        self.assertEqual(by_key[("CICLO", 1, "matricula_web")], "7 al 9 de enero")
        self.assertIn(
            "12 de enero al 11 de abril", by_key[("TRIMESTRE", 1, "periodo_lectivo")]
        )
        self.assertNotIn(
            "25 de abril", by_key[("TRIMESTRE", 1, "periodo_lectivo")]
        )
        self.assertIn(
            "25 de abril", by_key[("CUATRIMESTRE", 1, "periodo_lectivo")]
        )

    def test_other_year_page_is_ignored(self) -> None:
        events, diagnostics = parse_calendar_html(CALENDAR_FIXTURE, 2025)
        self.assertEqual(events, [])
        self.assertFalse(diagnostics["applies_to_year"])


if __name__ == "__main__":
    unittest.main()
