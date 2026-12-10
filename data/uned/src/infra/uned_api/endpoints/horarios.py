"""Horarios tutorías/labs client (Blazor Server over SignalR, browser only).

Measured facts (spike step2 + 2026-12-10 probe): the consultation is a
Blazor circuit event; there is no public JSON endpoint. The initial HTML
(453 KB) already embeds the PAC selector and both datalists (62 centros,
6 490 asignaturas), so options/labels are parsed with plain requests and
only the query itself needs Firefox headless.

Enumeration probe (executed 2026-12-10, periodo ``2026|5``, sede
``01 - SAN JOSE``, empty asignatura): the page answers «Debe seleccionar o
indicar una asignatura para la búsqueda.» — enumerating by (periodo, sede)
without asignatura is NOT possible. The supported sweep is therefore the
targeted mode: asignaturas offered in the vigente PAC whose SIGOA name
contains LABORATORIO/TALLER/PRÁCTICA, queried at the configured sedes
(default San José, the presencial hub; override with
``UNED_HORARIOS_SEDES``). ``mode="sede"`` remains available if UNED ever
enables sede-only enumeration, and ``mode="off"`` skips Horarios entirely.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Self

from bs4 import BeautifulSoup

from src.infra.uned_api.browser import (
    BrowserCrash,
    goto_with_retries,
    launch_firefox,
    new_page,
    stop_browser,
)
from src.infra.uned_api.client import UnedApiClient, pace
from src.infra.uned_api.endpoints.sigoa import DDL_PERIODOS

HORARIOS_URL = "https://produccion.uned.ac.cr/horarios/"
QUERY_POLL_ATTEMPTS = 12
QUERY_POLL_SECONDS = 3

# PAC selector value ("2026|5") -> (modality, period), same numeric coding
# as SIGOA's ddlPeriodo.
PAC_CODE_TO_TERM: dict[str, tuple[str, int]] = dict(DDL_PERIODOS)


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def parse_index_options(html: str) -> dict[str, Any]:
    """Parse PAC options + centro/asignatura datalists from the index HTML.

    Returns ``{periods: [{value, label}], centros: [{code, label}],
    asignaturas: {code: label}}``. Datalist labels are kept verbatim:
    the browser fill must reproduce them exactly.
    """
    soup = BeautifulSoup(html, "lxml")
    periods: list[dict[str, str]] = []
    select = soup.select_one("#periodo")
    if select is not None:
        for option in select.find_all("option"):
            value = option.get("value") or ""
            if value:
                periods.append(
                    {"value": value, "label": option.get_text(" ", strip=True)}
                )
    centros: list[dict[str, str]] = []
    datalist = soup.select_one("#centrosUniversitarios")
    if datalist is not None:
        for option in datalist.find_all("option"):
            label = (option.get("value") or "").strip()
            match = re.match(r"^(\d+)\s*-\s*(.*)$", label)
            if match:
                centros.append({"code": match.group(1), "label": label})
    asignaturas: dict[str, str] = {}
    datalist = soup.select_one("#asignaturasDisponibles")
    if datalist is not None:
        for option in datalist.find_all("option"):
            label = (option.get("value") or "").strip()
            match = re.match(r"^(\d+)\s*-\s*(.*)$", label)
            if match:
                asignaturas[match.group(1)] = label
    return {"periods": periods, "centros": centros, "asignaturas": asignaturas}


def pac_value_to_term(value: str) -> tuple[int, str, int] | None:
    """``"2026|5"`` -> ``(2026, "C", 3)``; ``None`` when unparseable."""
    match = re.match(r"^(\d{4})\|(\d+)$", value or "")
    if not match:
        return None
    term = PAC_CODE_TO_TERM.get(match.group(2))
    if term is None:
        return None
    return int(match.group(1)), term[0], term[1]


def is_target_course(name: str) -> bool:
    """Targeted-mode filter: presencial component hinted by the SIGOA name."""
    return bool(
        re.search(r"LABORATORIO|TALLER|PRACTICA", _strip_accents(name).upper())
    )


def parse_horario_section(section_html: str) -> dict[str, Any]:
    """Parse one ``.horarios-resultados`` section into header + event cards.

    Each ``.horario-card`` yields tipo (TUTORÍA|LABORATORIO), código, grupo,
    sede consultada/impartida, profesor/técnico, día, horario y el
    calendario de semanas (kept raw; the publisher meeting contract has no
    week-calendar field).
    """
    soup = BeautifulSoup(section_html, "lxml")
    section = soup.select_one(".horarios-resultados") or soup
    text = section.get_text(" ", strip=True)
    events: list[dict[str, Any]] = []
    for card in section.select(".horario-card"):
        tipo_el = card.select_one(".horario-tipo")
        tipo = tipo_el.get_text(" ", strip=True) if tipo_el else ""
        codigo_el = card.select_one(".horario-codigo")
        codigo_match = re.search(
            r"(\d{5})", codigo_el.get_text(" ", strip=True) if codigo_el else ""
        )
        grupo_el = card.select_one(".horario-grupo strong")
        grupo_raw = grupo_el.get_text(" ", strip=True) if grupo_el else ""
        datos: dict[str, str] = {}
        for dato in card.select(".horario-dato"):
            label_el = dato.select_one(".horario-dato-label")
            value_el = dato.select_one("strong")
            if label_el is None or value_el is None:
                continue
            label = label_el.get_text(" ", strip=True)
            datos[label] = value_el.get_text(" ", strip=True)
        h2 = card.select_one("h2")
        calendario: list[dict[str, str]] = []
        for item in card.select(".calendario-item"):
            fechas = item.select_one(".calendario-fechas")
            descripcion = item.select_one(".calendario-descripcion")
            calendario.append(
                {
                    "fechas": fechas.get_text(" ", strip=True) if fechas else "",
                    "descripcion": (
                        descripcion.get_text(" ", strip=True) if descripcion else ""
                    ),
                }
            )
        events.append(
            {
                "tipo": tipo,
                "nombre": h2.get_text(" ", strip=True) if h2 else "",
                "codigo": codigo_match.group(1) if codigo_match else "",
                "grupo_raw": grupo_raw,
                "sede_consultada": datos.get("Sede Universitaria consultada", ""),
                "sede_impartida": datos.get(
                    "Sede Universitaria donde se imparte", ""
                ),
                "responsable": datos.get("Profesor(a)", "")
                or datos.get("Técnico(a)", ""),
                "responsable_tipo": "Profesor(a)" if "Profesor(a)" in datos else "Técnico(a)",
                "dia": datos.get("Día", ""),
                "horario": datos.get("Horario", ""),
                "calendario": calendario,
            }
        )
    return {"text": text[:400], "events": events}


class HorariosSession:
    """One Firefox session reused across queries (spike pw2 logic).

    Anti-stale guard: ``Limpiar`` before every query, baseline section
    HTML + count of ``_blazor`` POSTs taken pre-click, then poll every 3 s
    until the result text changes (or a timeout records an empty outcome).
    A browser crash restarts the driver exactly once and retries the query.
    """

    def __init__(self) -> None:
        self._playwright: Any = None
        self._browser: Any = None
        self._page: Any = None
        self._blazor_posts = 0

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def start(self) -> None:
        self._playwright, self._browser = launch_firefox()
        self._page = new_page(self._browser)

        def _on_response(response: Any) -> None:
            if "_blazor" in response.url and response.request.method == "POST":
                self._blazor_posts += 1

        self._page.on("response", _on_response)
        if not goto_with_retries(self._page, HORARIOS_URL):
            msg = "Horarios page failed to load after retries"
            raise BrowserCrash(msg)
        self._page.wait_for_timeout(12000)

    def close(self) -> None:
        if self._playwright is not None:
            stop_browser(self._playwright, self._browser)
        self._playwright = None
        self._browser = None
        self._page = None

    def _section_state(self) -> dict[str, Any]:
        return self._page.evaluate(
            """() => {
              const sec = document.querySelector('.horarios-resultados');
              return {
                html: sec ? sec.innerHTML : '',
                text: sec ? sec.innerText : '',
              };
            }"""
        )

    def query(self, periodo: str, centro: str, asignatura: str) -> dict[str, Any]:
        """Run one consultation; returns ``{html, text, elapsed_s}``."""
        page = self._page
        try:
            page.get_by_role("button", name="Limpiar").click(timeout=10000)
            page.wait_for_timeout(1500)
        except Exception:  # noqa: BLE001, S110 - Limpiar is best-effort (spike)
            pass
        page.select_option("#periodo", periodo, timeout=30000)
        page.fill("#centro", centro, timeout=30000)
        page.fill("#asignatura", asignatura, timeout=30000)
        page.wait_for_timeout(600)
        base = self._section_state()
        base_posts = self._blazor_posts
        started = time.time()
        page.get_by_role("button", name="Consultar").click(timeout=30000)
        state = base
        for _ in range(QUERY_POLL_ATTEMPTS):
            page.wait_for_timeout(QUERY_POLL_SECONDS * 1000)
            state = self._section_state()
            changed = state["html"] != base["html"]
            if state["text"].strip() and (
                changed or self._blazor_posts >= base_posts + 2
            ):
                break
        return {
            "html": state["html"],
            "text": state["text"],
            "elapsed_s": round(time.time() - started, 1),
        }

    def query_with_restart(
        self, periodo: str, centro: str, asignatura: str
    ) -> dict[str, Any]:
        """Query, restarting the driver once on crash (task requirement)."""
        try:
            return self.query(periodo, centro, asignatura)
        except Exception as first_exc:  # noqa: BLE001 - crash path
            print(
                f"[horarios] driver crash ({str(first_exc)[:120]}); "
                "restarting once",
                flush=True,
            )
            self.close()
            self.start()
            try:
                return self.query(periodo, centro, asignatura)
            except Exception as second_exc:
                msg = f"Horarios query failed after restart: {second_exc}"
                raise BrowserCrash(msg) from second_exc


def fetch_index_options() -> dict[str, Any]:
    """GET the Horarios index with requests (datalists come embedded)."""
    client = UnedApiClient()
    try:
        response = client.get(HORARIOS_URL, timeout=180)
        response.raise_for_status()
        return parse_index_options(response.text)
    finally:
        client.close()


def download_horarios(
    raw_dir: Path,
    *,
    year: int,
    sigoa_rows_by_term: dict[tuple[str, int], list[dict[str, str]]],
    campus_codes: list[str],
    mode: str = "targeted",
    sedes: list[str] | None = None,
    limit_queries: int | None = None,
) -> dict[str, Any]:
    """Run the Horarios sweep and persist outcomes + event-bearing HTML.

    ``mode="targeted"`` queries SIGOA target courses (LABORATORIO / TALLER /
    PRÁCTICA in the name) at ``sedes`` (default: San José ``01``);
    ``mode="sede"`` queries (PAC, sede, empty asignatura) — proven to be
    rejected by the UI, kept only for completeness; ``mode="off"`` skips.
    Only PACs of ``year`` are queried. Returns the outcomes manifest.
    """
    out_dir = raw_dir / "horarios"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "mode": mode,
        "year": year,
        "outcomes": [],
        "diagnostics": {
            "queries": 0,
            "events": 0,
            "empty": 0,
            "errors": 0,
            "skipped_no_datalist_label": 0,
            "target_courses_by_term": {},
        },
    }
    if mode == "off":
        (out_dir / "horarios_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return manifest

    options = fetch_index_options()
    centro_labels = {c["code"]: c["label"] for c in options["centros"]}
    asignatura_labels = options["asignaturas"]
    pacs = []
    for period_option in options["periods"]:
        term = pac_value_to_term(period_option["value"])
        if term is None or term[0] != year:
            continue
        pacs.append((period_option["value"], term))
    diag = manifest["diagnostics"]

    queries: list[tuple[str, tuple[int, str, int], str, str, str]] = []
    if mode == "sede":
        for pac_value, term in pacs:
            for code in campus_codes:
                label = centro_labels.get(code)
                if label:
                    queries.append((pac_value, term, code, label, ""))
    else:  # targeted
        sede_codes = sedes or ["01"]
        for pac_value, term in pacs:
            rows = sigoa_rows_by_term.get((term[1], term[2]), [])
            targets = [r for r in rows if is_target_course(r["nombre"])]
            diag["target_courses_by_term"][f"{term[1]}{term[2]}"] = len(targets)
            for row in targets:
                label = asignatura_labels.get(row["codigo"])
                if label is None:
                    diag["skipped_no_datalist_label"] += 1
                    continue
                for code in sede_codes:
                    centro_label = centro_labels.get(code)
                    if centro_label:
                        queries.append(
                            (pac_value, term, code, centro_label, label)
                        )
    if limit_queries is not None:
        queries = queries[:limit_queries]
    print(
        f"[horarios] mode={mode} pacs={len(pacs)} queries={len(queries)}",
        flush=True,
    )
    if not queries:
        (out_dir / "horarios_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return manifest

    def _record(outcome: dict[str, Any]) -> None:
        manifest["outcomes"].append(outcome)
        (out_dir / "horarios_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    with HorariosSession() as session:
        for index, (pac_value, term, sede_code, centro_label, asignatura) in enumerate(
            queries
        ):
            course_code = asignatura.split(" - ")[0].strip() if asignatura else ""
            outcome: dict[str, Any] = {
                "pac": pac_value,
                "year": term[0],
                "modality": term[1],
                "period": term[2],
                "sede_consultada": sede_code,
                "curso": course_code,
                "status": "error",
                "events_n": 0,
                "file": "",
                "error": "",
                "elapsed_s": 0.0,
            }
            diag["queries"] += 1
            try:
                result = session.query_with_restart(
                    pac_value, centro_label, asignatura
                )
                outcome["elapsed_s"] = result["elapsed_s"]
                parsed = parse_horario_section(
                    f'<div class="horarios-resultados">{result["html"]}</div>'
                )
                outcome["events_n"] = len(parsed["events"])
                outcome["header"] = parsed["text"]
                if parsed["events"]:
                    outcome["status"] = "events"
                    diag["events"] += len(parsed["events"])
                    filename = (
                        f"horarios_{term[0]}_{term[1]}{term[2]}_"
                        f"{sede_code}_{course_code or 'sede'}.html"
                    )
                    (out_dir / filename).write_text(
                        result["html"], encoding="utf-8"
                    )
                    outcome["file"] = filename
                else:
                    outcome["status"] = "empty"
                    diag["empty"] += 1
            except Exception as exc:  # noqa: BLE001 - sweep continues
                diag["errors"] += 1
                outcome["error"] = str(exc)[:300]
            _record(outcome)
            if (index + 1) % 20 == 0:
                print(
                    f"[horarios] {index + 1}/{len(queries)} queries, "
                    f"events={diag['events']} empty={diag['empty']} "
                    f"errors={diag['errors']}",
                    flush=True,
                )
            pace(0.5)
    print(
        f"[horarios] done queries={diag['queries']} events={diag['events']} "
        f"empty={diag['empty']} errors={diag['errors']}",
        flush=True,
    )
    return manifest
