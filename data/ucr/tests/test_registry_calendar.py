"""Registry helpers and ORI calendar parser tests (real excerpts)."""

import unittest

from src.domains.registry import map_sedes_to_recintos
from src.domains.registry import parse_calendario_events
from src.domains.registry import unit_slug

# Real lines from the ORI calendario 2026, section 3.1 (semestral table).
CALENDARIO_SECTION = """\
3.1. Oficina de Registro e Información (ORI)
Calendario de Matrícula Semestral
Calendario de matrícula semestral
I ciclo II ciclo III ciclo
Inicio Final Inicio Final Inicio Final
GUÍA DE HORARIOS (Publicación) (Disponible en 
“https://guiahorarios.ucr.ac.cr/ggh/“). 02-02-2026 03-07-2026 11-11-2026
PREMATRÍCULA ORDINARIA (Trámite en 
“https://ematricula.ucr.ac.cr”). 07-02-2026 10-02-2026 10-07-2026 14-07-2026 18-11-2026 20-11-2026
MATRÍCULA ORDINARIA (Trámite en la dirección 
electrónica “https://ematricula.ucr.ac.cr”, según la hora 
de la cita de matrícula y el horario publicado en dicha 
página).
12-02-2026 16-02-2026 16-07-2026 20-07-2026 24-11-2026 26-11-2026
INICIO DE LECCIONES 09-03-2026 10-08-2026 04-01-2027
FIN DE LECCIONES 04-07-2026 28-11-2026 27-02-2027
EXÁMENES FINALES 06-07-2026 11-07-2026 30-11-2026 05-12-2026 01-03-2027 06-03-2027
3.2. Oficina de Becas y Atención Socioeconómica (OBAS)
INICIO DE LECCIONES 01-01-2026
"""


class UnitSlugTests(unittest.TestCase):
    def test_slug_estable(self) -> None:
        self.assertEqual(
            unit_slug("Administración de Negocios"), "ADMINISTRACION-DE-NEGOCIOS"
        )
        self.assertEqual(unit_slug("ESTUDIOS GENERALES"), "ESTUDIOS-GENERALES")
        self.assertEqual(
            unit_slug("Formación Docente y Escuela de Psicología"),
            "FORMACION-DOCENTE-Y-ESCUELA-DE-PSICOLOGIA",
        )
        self.assertEqual(unit_slug(""), "SIN-ESCUELA")


class SedesMapTests(unittest.TestCase):
    def test_mapa_sedes_primer_recinto(self) -> None:
        self.assertEqual(
            map_sedes_to_recintos(
                "Rodrigo Facio Sede de Occidente Sede Interun. de Alajuela"
            ),
            ["11", "21", "81"],
        )
        self.assertEqual(map_sedes_to_recintos("Sede del Atlántico"), ["31"])
        self.assertEqual(map_sedes_to_recintos("Recinto de Tacares"), ["22"])
        self.assertEqual(
            map_sedes_to_recintos("Rodrigo Facio\xa0Sede del Caribe"), ["11", "51"]
        )
        self.assertEqual(map_sedes_to_recintos(""), [])


class CalendarioTests(unittest.TestCase):
    def test_eventos_por_termino(self) -> None:
        events = parse_calendario_events([CALENDARIO_SECTION])
        semestre1 = {event["type"]: event for event in events[("SEMESTRE", 1)]}
        semestre2 = {event["type"]: event for event in events[("SEMESTRE", 2)]}
        verano = {event["type"]: event for event in events[("VERANO", 1)]}

        self.assertEqual(semestre1["guia_horarios"]["startsOn"], "2026-02-02")
        self.assertEqual(semestre2["guia_horarios"]["startsOn"], "2026-07-03")
        self.assertEqual(verano["guia_horarios"]["startsOn"], "2026-11-11")

        self.assertEqual(semestre1["prematricula_ordinaria"]["startsOn"], "2026-02-07")
        self.assertEqual(semestre1["prematricula_ordinaria"]["endsOn"], "2026-02-10")
        self.assertEqual(verano["matricula_ordinaria"]["startsOn"], "2026-11-24")
        self.assertEqual(verano["matricula_ordinaria"]["endsOn"], "2026-11-26")

        self.assertEqual(semestre1["inicio_lecciones"]["startsOn"], "2026-03-09")
        self.assertEqual(semestre2["fin_lecciones"]["startsOn"], "2026-11-28")
        self.assertEqual(verano["examenes_finales"]["endsOn"], "2027-03-06")

    def test_seccion_ausente(self) -> None:
        self.assertEqual(parse_calendario_events(["sin seccion"]), {})


if __name__ == "__main__":
    unittest.main()
