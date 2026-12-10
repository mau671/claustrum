"""Guide PDF text parser tests with real excerpts from the GGH guides."""

import unittest

from src.domains.offering.processors import parse_guide_text

# Real lines extracted from guia_horarios_recinto_de_limon_1-2026 (EG0124,
# profesor en bloque PROF. con varios profesores separados por "/").
LIMON_EG0124 = """\
ESTUDIOS GENERALES
Recinto: RECINTO DE LIMON. Área:.. Facultad:.. Escuela:ESTUDIOS GENERALES
Sigla: EG0124 - CURSO INTEGRADO DE HUMANIDADES I
Requisitos:  -
Correquisitos:  -
Tipo curso: Teórico
Créditos: 6
 Grupo: 001. Modalidad:PRESENCIAL Profesor: 
 Día y Hora Aula y Edificio
 L 08:00 a 09:50 0001 RL - REGIONAL DE LIMON
 L 10:00 a 11:50 0001 RL - REGIONAL DE LIMON
 L 13:00 a 14:50 0001 RL - REGIONAL DE LIMON
 L 15:00 a 16:50 0001 RL - REGIONAL DE LIMON
 PROF. MANUEL ROJAS/ANDREA MEJÍA/ERICKA MADRIGAL
 Grupo: 002. Modalidad:PRESENCIAL Profesor: 
 Día y Hora Aula y Edificio
 V 08:00 a 09:50 0002 RL - REGIONAL DE LIMON
 PROF. LUIS ENRIQUE/ERICKA MADRIGAL/NATHALIA CHAVAR
"""

# Real lines from ggh_hist_II2026_rodrigo_facio: escuela envuelta en dos
# líneas, profesor inline y nota "QUEDA MATRICULADO..." que no es horario.
RODRIGO_INLINE = """\
Recinto: CIUDAD UNIVERSITARIA RODRIGO FACIO. Área:.. Facultad:.. Escuela:ESTUDIOS GENERALES: CURSOS LIGADOS A LOS
SEMINARIOS PARTICIPATIVOS
Sigla: EG0330 - APRECIACION DE CINE (OPCION SEMINARIO   PARTICIPATIVO
Requisitos:  -
Correquisitos:  -
Tipo curso: Teórico
Créditos: 2
 Grupo: 001. Modalidad:PRESENCIAL Profesor: CARLOS ROBERTO JAEN CHACON
 Día y Hora Aula y Edificio
 L 13:00 a 16:50 0320 AU - AULAS
 J 13:00 a 16:50 0101 AU - AULAS
 QUEDA MATRICULADO CON EG0127 G. 001
 Grupo: 002. Modalidad:BAJO VIRTUAL CERRADO Profesor: 
 A CONVENIR CON EL PROFESOR
"""


class GuideParserTests(unittest.TestCase):
    def test_ficha_con_profesor_en_bloque(self) -> None:
        fichas = parse_guide_text(LIMON_EG0124)
        self.assertEqual(len(fichas), 1)
        ficha = fichas[0]
        self.assertEqual(ficha["code"], "EG0124")
        self.assertEqual(ficha["escuela"], "ESTUDIOS GENERALES")
        self.assertEqual(ficha["creditos_raw"], "6")
        self.assertEqual(len(ficha["groups"]), 2)

        group_one = ficha["groups"][0]
        self.assertEqual(group_one["grupo_raw"], "001")
        self.assertEqual(group_one["profesor_inline"], "")
        self.assertEqual(
            group_one["profesor_bloque"],
            ["MANUEL ROJAS/ANDREA MEJÍA/ERICKA MADRIGAL"],
        )
        self.assertEqual(len(group_one["meetings_raw"]), 4)
        first_meeting = group_one["meetings_raw"][0]
        self.assertEqual(first_meeting["days"], "L")
        self.assertEqual(first_meeting["startsAt"], "08:00")
        self.assertEqual(first_meeting["endsAt"], "09:50")
        self.assertEqual(first_meeting["classroom_raw"], "0001 RL - REGIONAL DE LIMON")

    def test_profesor_inline_y_escuela_envuelta(self) -> None:
        fichas = parse_guide_text(RODRIGO_INLINE)
        self.assertEqual(len(fichas), 1)
        ficha = fichas[0]
        self.assertEqual(ficha["code"], "EG0330")
        self.assertEqual(
            ficha["escuela"],
            "ESTUDIOS GENERALES: CURSOS LIGADOS A LOS SEMINARIOS PARTICIPATIVOS",
        )
        group_one, group_two = ficha["groups"]
        self.assertEqual(group_one["profesor_inline"], "CARLOS ROBERTO JAEN CHACON")
        self.assertEqual(len(group_one["meetings_raw"]), 2)
        self.assertEqual(group_two["modalidad"], "BAJO VIRTUAL CERRADO")
        self.assertEqual(group_two["meetings_raw"], [])

    def test_pagina_intercalada_no_rompe_ficha(self) -> None:
        text = LIMON_EG0124.replace(" Grupo: 002.", "Página 3\n Grupo: 002.")
        fichas = parse_guide_text(text)
        self.assertEqual(len(fichas[0]["groups"]), 2)


if __name__ == "__main__":
    unittest.main()
