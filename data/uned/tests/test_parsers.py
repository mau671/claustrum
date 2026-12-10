"""Parser tests for UNED sources (SIGOA, sedes, plans, horarios)."""

from __future__ import annotations

import unittest
from pathlib import Path

from src.domains.registry import parse_sedes_from_lines
from src.domains.study_plan.processors import (
    external_plan_id,
    parse_ficha_lines,
    parse_plan_html,
    requirement_codes,
)
from src.infra.uned_api.endpoints.horarios import (
    pac_value_to_term,
    parse_horario_section,
    parse_index_options,
)
from src.infra.uned_api.endpoints.sigoa import parse_sigoa_rows

FIXTURES = Path(__file__).parent / "fixtures"


class SigoaParserTests(unittest.TestCase):
    def test_rows_and_unparsed(self) -> None:
        html = (FIXTURES / "sigoa_sample.html").read_text(encoding="utf-8")
        rows, unparsed = parse_sigoa_rows(html)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["codigo"], "03303")
        self.assertEqual(
            rows[0]["nombre"], "Ingeniería de Requerimientos Avanzada"
        )
        self.assertEqual(rows[1]["codigo"], "03501")
        self.assertEqual(unparsed, 1)


class SedesParserTests(unittest.TestCase):
    def test_instructivo_table(self) -> None:
        lines = (FIXTURES / "sedes_lines.txt").read_text(encoding="utf-8").splitlines()
        sedes = parse_sedes_from_lines(lines)
        by_code = {row["code"]: row["name"] for row in sedes}
        self.assertEqual(
            by_code,
            {
                "01": "SAN JOSÉ",
                "16": "GUÁPILES",
                "31": "ESTUDIANTES EN EL EXTERIOR",
                "33": "LA REFORMA",
                "34": "HEREDIA",
                "45": "ACOSTA",
                "47": "SUB-SEDE ESCAZÚ",
            },
        )


class PlanHtmlParserTests(unittest.TestCase):
    def test_ecen_tabs_two_cohorts(self) -> None:
        html = (FIXTURES / "planes_ecen_sample.html").read_text(encoding="utf-8")
        plans, diagnostics = parse_plan_html(
            html,
            school="ECEN",
            source_url="https://ecen.uned.ac.cr/ingenieria-informatica-licenciatura",
        )
        self.assertEqual(len(plans), 2)
        self.assertEqual(plans[0]["externalPlanId"], "2016-2026")
        self.assertEqual(plans[1]["externalPlanId"], "IIC-2026")
        # Bloque V counts: the <p> 03109 item is included.
        codes = [
            item["code"]
            for block in plans[0]["blocks"]
            for item in block["items"]
        ]
        self.assertIn("03109", codes)
        self.assertIn("03106", codes)
        self.assertEqual(diagnostics["wildcard_rows"], 1)
        # Bloque II only held the wildcard row, so it is filtered out.
        item_03399 = plans[0]["blocks"][1]["items"][0]
        self.assertEqual(item_03399["credits"], 4)
        self.assertEqual(item_03399["requirements_raw"], "03085/03086/03087/03303")

    def test_external_plan_id_derivation(self) -> None:
        self.assertEqual(
            external_plan_id("Licenciatura 2016-2026", "https://x/y"), "2016-2026"
        )
        self.assertEqual(
            external_plan_id("Licenciatura IIC 2026", "https://x/y"), "IIC-2026"
        )


class FichaParserTests(unittest.TestCase):
    def test_ecen_ficha_lines(self) -> None:
        lines = (FIXTURES / "ficha_ecen_lines.txt").read_text(encoding="utf-8").splitlines()
        plans, diagnostics = parse_ficha_lines(
            lines,
            school="ECEN",
            source_url="https://ecen.uned.ac.cr/sites/ecen/files/content/documents/Ficha_X.pdf",
        )
        self.assertEqual(len(plans), 1)
        codes = [
            item["code"]
            for block in plans[0]["blocks"]
            for item in block["items"]
        ]
        self.assertEqual(
            codes, ["03303", "03087", "03399", "03109", "03106", "09502"]
        )
        self.assertEqual(diagnostics["wildcard_rows"], 3)
        item_03109 = plans[0]["blocks"][-1]["items"][0]
        self.assertEqual(item_03109["credits"], 3)
        self.assertIn("Aprobar Solicitud", item_03109["requirements_raw"])
        item_03106 = plans[0]["blocks"][-1]["items"][1]
        self.assertIsNone(item_03106["credits"])
        self.assertEqual(item_03106["requirements_raw"], "03109")


class FichaPreNivelMergeTests(unittest.TestCase):
    def test_rows_before_first_nivel_merge_into_first_segment(self) -> None:
        lines = (
            (FIXTURES / "ficha_pre_nivel_lines.txt")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        plans, _diag = parse_ficha_lines(
            lines,
            school="ECE",
            source_url="https://www.uned.ac.cr/sites/default/files/2026-03/carrera_profesiografica2026.pdf",
        )
        # No unlabeled duplicate plan; header row is not a bloque.
        self.assertEqual(len(plans), 2)
        diplomado = plans[0]
        codes = [
            item["code"] for block in diplomado["blocks"] for item in block["items"]
        ]
        self.assertEqual(codes.count("02232"), 1)
        self.assertIn("02223", codes)
        labels = [block["label"] for block in diplomado["blocks"]]
        self.assertFalse(any("CÓDIGO ASIGNATURA" in label for label in labels))


class RequirementCodesTests(unittest.TestCase):
    def test_code_only(self) -> None:
        codes, remainder = requirement_codes("03085 / 03086 / 03087 / 03303")
        self.assertEqual(codes, ["03085", "03086", "03087", "03303"])
        self.assertEqual(remainder, "")

    def test_non_course_text(self) -> None:
        codes, remainder = requirement_codes("Aprobar Solicitud de Tema TFG")
        self.assertEqual(codes, [])
        self.assertIn("Aprobar", remainder)

    def test_mixed_and_padded(self) -> None:
        codes, remainder = requirement_codes(
            "03638 Proceso solicitud de tema TFG aprobado"
        )
        self.assertEqual(codes, ["03638"])
        self.assertIn("Proceso", remainder)
        codes, _ = requirement_codes("Asignatura 2223")
        self.assertEqual(codes, ["02223"])


class HorariosParserTests(unittest.TestCase):
    def test_cards(self) -> None:
        html = (FIXTURES / "horarios_section.html").read_text(encoding="utf-8")
        parsed = parse_horario_section(html)
        self.assertEqual(len(parsed["events"]), 2)
        first = parsed["events"][0]
        self.assertEqual(first["tipo"], "TUTORÍA")
        self.assertEqual(first["codigo"], "03064")
        self.assertEqual(first["grupo_raw"], "01")
        self.assertEqual(first["sede_consultada"], "34 - HEREDIA")
        self.assertEqual(first["sede_impartida"], "01 - SAN JOSE")
        self.assertEqual(first["responsable"], "KARLA RAMIREZ AMADOR")
        self.assertEqual(first["dia"], "Domingo")
        self.assertEqual(first["horario"], "08:00 A 12:00")
        self.assertEqual(len(first["calendario"]), 1)
        second = parsed["events"][1]
        self.assertEqual(second["responsable_tipo"], "Técnico(a)")
        self.assertEqual(second["responsable"], "ADOLFO SOLANO ARIAS")

    def test_index_options_and_pac_terms(self) -> None:
        html = """
        <select id="periodo">
          <option value="">Seleccione un PAC</option>
          <option value="2026|2">Segundo Semestre (2026)</option>
          <option value="2026|5">Tercer Cuatrimestre (2026)</option>
        </select>
        <input id="centro"><datalist id="centrosUniversitarios">
          <option value="01 - SAN JOSE"></option>
          <option value="99 - "></option>
        </datalist>
        <input id="asignatura"><datalist id="asignaturasDisponibles">
          <option value="03064 - LABORATORIO DE QUIMICA I"></option>
        </datalist>
        """
        options = parse_index_options(html)
        self.assertEqual(len(options["periods"]), 2)
        self.assertEqual(options["centros"][0]["code"], "01")
        self.assertEqual(
            options["asignaturas"]["03064"], "03064 - LABORATORIO DE QUIMICA I"
        )
        self.assertEqual(pac_value_to_term("2026|5"), (2026, "C", 3))
        self.assertEqual(pac_value_to_term("2026|2"), (2026, "S", 2))
        self.assertIsNone(pac_value_to_term("garbage"))


if __name__ == "__main__":
    unittest.main()
