"""CEA page and Cortes table parsers (HTML fixtures shaped like the sources)."""

import unittest

from src.infra.ucr_api.endpoints.cea import parse_cea_page
from src.infra.ucr_api.endpoints.cortes import parse_cortes_table

CEA_HTML = """\
<html><body>
<p><strong>Facultad de Artes</strong></p>
<table>
<tr><th>CARRERA</th><th>DESCARGAR</th><th>GRADO</th><th>CÓDIGO</th><th>SEDES</th><th>ESCUELA</th></tr>
<tr><td>Artes Teatrales</td><td><a href="https://cea.ucr.ac.cr/images/planes/Artes/Artes_Dramaticas/110103-1.pdf">Plan 1</a></td><td>Bachillerato y Licenciatura</td><td>110103</td><td>Rodrigo Facio</td><td>Artes Dramáticas</td></tr>
<tr><td>Diseño Gráfico</td><td><a href="https://cea.ucr.ac.cr/images/planes/Artes/Artes_Plasticas/110214-1.pdf?rvn=1">Plan 1</a> <a href="https://cea.ucr.ac.cr/images/planes/ArtesLetras/Artes/DisGraf110214.pdf">alt</a></td><td>Bachillerato y Licenciatura</td><td>110214</td><td>Rodrigo Facio Sede de Occidente</td><td>Artes Plásticas</td></tr>
</table>
<p><strong>Sedes Regionales</strong></p>
<table>
<tr><th>CARRERA</th><th>DESCARGAR</th><th>GRADO</th><th>CÓDIGO</th><th>SEDES</th></tr>
<tr><td>Informática Empresarial</td><td><a href="/images/planes/Sedes_Regionales/600002-1.pdf?rvn=1">Plan 1</a></td><td>Bachillerato</td><td>600002</td><td>Sede de Occidente</td></tr>
</table>
</body></html>
"""

CORTES_HTML = """\
<html><body>
<table>
<tr><td>Carrera</td><td></td><td>Admisión</td><td>Rendimiento Académico</td><td>Excelencia Académica</td></tr>
<tr><td>110103</td><td>BACHILLERATO Y LICENCIATURA EN ARTES TEATRALES</td><td>526,59</td><td>8,56</td><td>0</td></tr>
<tr><td>320259</td><td>BACH. Y LIC. EN LA ENSEÑANZA DE CIENCIAS NATURALES</td><td>492,62</td><td>8,95</td><td>0</td></tr>
<tr><td></td><td></td><td></td><td></td><td></td></tr>
</table>
</body></html>
"""


class CeaParserTests(unittest.TestCase):
    def test_filas_y_encabezados(self) -> None:
        rows = parse_cea_page(CEA_HTML)
        self.assertEqual(len(rows), 3)
        first = rows[0]
        self.assertEqual(first["area"], "Facultad de Artes")
        self.assertEqual(first["codigo"], "110103")
        self.assertEqual(first["escuela"], "Artes Dramáticas")
        self.assertEqual(len(first["pdf_urls"]), 1)

        second = rows[1]
        self.assertEqual(len(second["pdf_urls"]), 2)
        self.assertTrue(second["pdf_urls"][0].endswith("110214-1.pdf?rvn=1"))

        third = rows[2]
        self.assertEqual(third["area"], "Sedes Regionales")
        self.assertEqual(third["escuela"], "")
        self.assertEqual(third["sedes"], "Sede de Occidente")


class CortesParserTests(unittest.TestCase):
    def test_tabla_cortes(self) -> None:
        rows = parse_cortes_table(CORTES_HTML)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], "110103")
        self.assertEqual(rows[1][0], "320259")

    def test_sin_tabla(self) -> None:
        self.assertEqual(parse_cortes_table("<html><body>sin tabla</body></html>"), [])


if __name__ == "__main__":
    unittest.main()
