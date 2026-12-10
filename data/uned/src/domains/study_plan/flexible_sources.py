"""Declarative flexible-plan source (route ``flexible-plan``).

Career 00008 «Estudios Universitarios» (ECSH) has no fixed curriculum by
design: the official career page (accessed via indexed official content
dic-2026; direct fetch is Radware-blocked) states verbatim:

- «El o la estudiante realizará una selección de asignaturas procedentes
  de la oferta académica regular que posee la Universidad. Quedan
  excluidas las asignaturas de cupo restringido.»
- «Sólo se pueden matricular y considerar asignaturas pertenecientes a
  los niveles de Diplomado y Bachillerato.»
- «El y la estudiante debe aprobar un total de 120 créditos de las
  asignaturas pertenecientes a aquellos programas académicos de su
  interés, exceptuando los que sean de cupo restringido.»
- «Adicionalmente, debe aprobar 18 créditos correspondientes al
  Programa de Humanidades.»
- «deberán matricular un promedio de 30 créditos en cada una de las
  Escuelas» y «descontar de los 30 créditos que le corresponde
  matricular en esa Escuela [ECSH] los 18 créditos pertenecientes al
  Programa de Humanidades» (los 18 están dentro de los 120).
- Convalidación máxima: 50 % del bachillerato (60 créditos).

Humanidades (official Programa de Humanidades page): 18 créditos = 6
materias, una por área modular — Ciclo I (12 cr): Autorregulación y
Aprendizaje (05442 fija), Lengua y Literatura, Filosofía y Pensamiento
Científico, Historia; Ciclo II (6 cr): Estudios Culturales e
Investigación Social y Ambiente. The page lists 16 concrete courses
(3 cr each) across the six areas; reproduced in ``OFFICIAL_TEXT_00008``.

Modeling (contract-faithful): Humanidades options are published as level
courses grouped by cycle (choose-one-per-area semantics live in the
level labels); the remaining 102 credits are an intentionally empty
elective level (``flexible_elective_block`` diagnostic). No course is
invented for the free-choice component: its absence of a fixed grid IS
the official plan.
"""

from __future__ import annotations

import re
from typing import Any

from claustrum_publisher.text import normalize_academic_degree, normalize_text

OFFICIAL_URL = "https://uned.ac.cr/ecsh/estudios-universitarios"
HUMANIDADES_URL = "https://uned.ac.cr/ecsh/programa-de-humanidades"

# Verbatim official excerpts (career page updated 22/07/2026; Humanidades
# program page). Access dic-2026: direct fetch Radware-blocked; text via
# the officially indexed page content.
OFFICIAL_TEXT_00008 = """\
Plan de estudios
El o la estudiante realizará una selección de asignaturas procedentes de la oferta académica regular que posee la Universidad. Quedan excluidas las asignaturas de cupo restringido. Es indispensable que exista una proporcionalidad entre las asignaturas aprobadas de las cuatro escuelas de la UNED: Administración, Educación, Ciencias Sociales y Humanidades y Ciencias Exactas y Naturales.
Sólo se pueden matricular y considerar asignaturas pertenecientes a los niveles de Diplomado y Bachillerato.
Requisitos de graduación
El y la estudiante debe aprobar un total de 120 créditos de las asignaturas pertenecientes a aquellos programas académicos de su interés, exceptuando los que sean de cupo restringido. Adicionalmente, debe aprobar 18 créditos correspondientes al Programa de Humanidades.
Los estudiantes que deseen graduarse en este Bachillerato deberán matricular un promedio de 30 créditos en cada una de las Escuelas que forman parte de la Universidad, a saber: Administración, Educación, Ciencias Exactas y Naturales y Ciencias Sociales y Humanidades.
El y la estudiante deberá descontar de los 30 créditos que le corresponde matricular en esa Escuela los 18 créditos pertenecientes al Programa de Humanidades.
La suma de créditos convalidados no podrá exceder el 50% del total de créditos del Bachillerato en Estudios Universitarios, que para estos efectos será de un máximo de 60 créditos.
Programa de Humanidades
El y la estudiante que se incorpore al Bachillerato deben aprobar un total de 18 créditos pertenecientes al Programa de Humanidades, es decir, 6 materias.
Módulo: Filosofía y Pensamiento Científico
**Ética y Política** Código: 05441
**Perspectivas Filosóficas de la Ciencia** Código: 05440
Módulo: Historia
**Historia de Costa Rica** Código: 00069
**Historia de la Cultura** Código: 00023
**Historia Latinoamericana en Perspectiva Centroamericana** Código: 05427
Módulo: Lengua y Literatura
**Literatura Costarricense e Identidad Nacional** Código: 00060
**Lenguaje y Realidad Social** Código: 00061
**Novela Hispanoamericana del Siglo XX** Código: 05413
Módulo: Autorregulación y Aprendizaje
**Procesos y Estrategias para el Aprendizaje a Distancia** Código: 05442
Módulo: Estudios Culturales
**Género y multiculturalismo en el arte contemporáneo** Código: 05437
**Género y derechos humanos** Código: 05436
**Arte y realidad latinoamericana** Código: 05438
**Arte y cultura popular costarricense** Código: 05439
Módulo: Investigación Social y Ambiente
**Globalización y Ambiente** Código: 00076
**Introducción a la metodología de la investigación** Código: 05435
**Perspectivas Sociológicas de la Realidad Costarricense** Código: 05414
"""

_CICLO_I_AREAS = {
    "AUTORREGULACION Y APRENDIZAJE",
    "LENGUA Y LITERATURA",
    "FILOSOFIA Y PENSAMIENTO CIENTIFICO",
    "HISTORIA",
}
_CICLO_II_AREAS = {
    "ESTUDIOS CULTURALES",
    "INVESTIGACION SOCIAL Y AMBIENTE",
}

_COURSE_LINE_RE = re.compile(r"\*\*(.+?)\*\*\s*Código:\s*(\d{5})")


def _fold_area(text: str) -> str:
    import unicodedata

    normalized = unicodedata.normalize("NFD", text.upper())
    return "".join(
        ch for ch in normalized if unicodedata.category(ch) != "Mn"
    ).strip()


def parse_flexible_plan_text(text: str) -> dict[str, Any]:
    """Parse the official flexible-plan text into a structured spec."""
    def _search_int(pattern: str) -> int:
        match = re.search(pattern, text)
        return int(match.group(1)) if match else 0

    total_credits = _search_int(r"total de (\d+) créditos de las asignaturas")
    humanidades_credits = _search_int(
        r"(\d+) créditos correspondientes al Programa de Humanidades"
    )
    per_school_credits = _search_int(
        r"promedio de (\d+) créditos en cada una de las Escuelas"
    )
    courses: list[dict[str, Any]] = []
    current_area = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("Módulo:"):
            current_area = _fold_area(stripped.split(":", 1)[1])
            continue
        match = _COURSE_LINE_RE.search(line)
        if not match:
            continue
        if current_area in _CICLO_I_AREAS:
            ciclo = 1
        elif current_area in _CICLO_II_AREAS:
            ciclo = 2
        else:
            continue
        courses.append(
            {
                "code": match.group(2),
                "name": match.group(1).strip(),
                "credits": 3,
                "ciclo": ciclo,
                "area": current_area,
            }
        )
    return {
        "total_credits": total_credits,
        "humanidades_credits": humanidades_credits,
        "per_school_credits": per_school_credits,
        "courses": courses,
    }


FLEXIBLE_PLAN_CODES: set[str] = {"00008"}


def build_flexible_plan_00008(
    registry: Any,
    courses: dict[str, dict[str, Any]],
    diagnostics: dict[str, Any],
) -> dict[str, Any]:
    """Build the canonical 00008 plan from the official flexible text."""
    spec = parse_flexible_plan_text(OFFICIAL_TEXT_00008)
    levels: list[dict[str, Any]] = []
    for ciclo, label in (
        (1, "Humanidades Ciclo I (12 créditos, 1 asignatura por área)"),
        (2, "Humanidades Ciclo II (6 créditos, 1 asignatura por área)"),
    ):
        level_courses: list[dict[str, Any]] = []
        ciclo_courses = [c for c in spec["courses"] if c["ciclo"] == ciclo]
        for sort_order, course in enumerate(ciclo_courses):
            code = course["code"]
            existing = courses.get(code)
            if existing is None:
                courses[code] = {
                    "code": code,
                    "name": normalize_text(course["name"]) or code,
                    "defaultCredits": int(course["credits"]),
                    "defaultWeeklyHours": 0,
                }
            elif existing.get("name") in (None, "", code):
                existing["name"] = normalize_text(course["name"]) or code
                if not existing.get("defaultCredits"):
                    existing["defaultCredits"] = int(course["credits"])
            level_courses.append(
                {
                    "code": code,
                    "credits": int(course["credits"]),
                    "weeklyHours": 0,
                    "sortOrder": sort_order * 10,
                }
            )
        levels.append(
            {
                "number": len(levels) + 1,
                "label": normalize_text(label),
                "courses": level_courses,
            }
        )
    elective_credits = int(spec["total_credits"]) - int(
        spec["humanidades_credits"]
    )
    levels.append(
        {
            "number": len(levels) + 1,
            "label": normalize_text(
                f"Libre elección ({elective_credits} créditos de la oferta"
                " regular sin cupo restringido; ~30 por escuela)"
            ),
            "courses": [],
        }
    )
    diagnostics["flexible_elective_block"] = (
        int(diagnostics.get("flexible_elective_block", 0) or 0) + 1
    )
    return {
        "unit": "ECSH",
        "externalPlanId": "00008",
        "name": normalize_text("Bachillerato en Estudios Universitarios"),
        "modality": "C",
        "academicDegree": normalize_academic_degree("Bachillerato"),
        "firstLevel": 1,
        "campuses": sorted(registry.campus_codes()),
        "levels": levels,
        "relations": [],
        "sourceRoute": "flexible-plan",
        "sourceUrl": OFFICIAL_URL,
    }
