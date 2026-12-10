"""API client for academic unit, course-offer and schedule-guide data."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests

from src.infra.tec_api.client import APIClient
from claustrum_publisher.text import normalize_group_code

__all__ = ["AcademicUnitClient", "normalize_group_code"]


class AcademicUnitClient(APIClient):
    """Client for academic unit/career endpoints."""

    course_offer_request_delay_seconds = 1.5
    course_offer_retry_delays_seconds = (5.0, 15.0)
    schedule_request_delay_seconds = 0.5

    def __init__(self, verify_ssl: bool = True) -> None:
        super().__init__()
        self._alteonp_cookie: str = ""
        self._altesp_cookie: str = ""
        self._verify_ssl = verify_ssl

    def _get_cookies(self) -> tuple[str, str]:
        """Get AlteonP and AltesP cookies from the guid page."""
        if self._alteonp_cookie:
            return self._alteonp_cookie, self._altesp_cookie

        try:
            self.session.get(
                "https://tec-appsext.itcr.ac.cr/guiahorarios/escuela.aspx",
                verify=False,  # SSL issues only on this endpoint
                timeout=30,
            )
            for cookie in self.session.cookies:
                if cookie.name == "AlteonP":
                    self._alteonp_cookie = cookie.value
                elif cookie.name == "AltesP":
                    self._altesp_cookie = cookie.value
        except requests.RequestException:
            pass

        return self._alteonp_cookie, self._altesp_cookie

    def get_carreras_json(self, campus_code: str) -> Any:
        """GET carga_carreras_json - returns the careers for one campus."""
        endpoint = "tds-curriculum-exp/ajax/carga_carreras_json"
        params = {"id_sede": campus_code}
        response = self.session.get(
            f"{self.base_url}/{endpoint}", params=params, verify=True, timeout=60
        )
        response.raise_for_status()
        return response.json()

    def get_carreras_html(self, campus_code: str) -> dict[str, str]:
        """POST carga_carreras_tds_lib - returns HTML with career data."""
        endpoint = "tda-expediente-estudiantil/ajax/combos/carga_carreras_tds_lib"
        data = {"id_sede": campus_code, "accion": "cargar"}
        response = self.session.post(
            f"{self.base_url}/{endpoint}", data=data, verify=True, timeout=60
        )
        response.raise_for_status()

        pattern = r"<span value='([^']+)'>([^<]+)</span>"
        matches = re.findall(pattern, response.text)
        return {code: name.upper().strip() for code, name in matches}

    def get_oferta_cursos(self, school_code: str, year: str) -> Any:
        """POST getdatosEscuelaAno - course offer data for a school and year."""
        endpoint = (
            "https://tec-appsext.itcr.ac.cr/guiahorarios/escuela.aspx/"
            "getdatosEscuelaAno"
        )
        payload = {"escuela": school_code, "ano": year}

        for attempt_idx, delay_seconds in enumerate(
            (*self.course_offer_retry_delays_seconds, 0.0), 1
        ):
            self._get_cookies()
            headers = {
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Accept-Language": "en-US,en;q=0.8",
                "Connection": "keep-alive",
                "Content-Type": "application/json; charset=utf-8",
                "Origin": "https://tec-appsext.itcr.ac.cr",
                "Referer": "https://tec-appsext.itcr.ac.cr/guiahorarios/escuela.aspx",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "Sec-GPC": "1",
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
                ),
                "X-Requested-With": "XMLHttpRequest",
            }

            try:
                response = self.session.post(
                    endpoint,
                    headers=headers,
                    json=payload,
                    verify=False,
                    timeout=60,
                )
                response.raise_for_status()
                return response.json()
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else 0
                should_retry = status_code >= 500 and delay_seconds > 0
                if not should_retry:
                    print(
                        f"Error fetching course offer for {school_code} "
                        f"year {year}: {exc}",
                        flush=True,
                    )
                    return None
                self._reset_guiahorarios_cookies()
                print(
                    f"Retrying course offer for {school_code} year {year} after "
                    f"HTTP {status_code} (attempt {attempt_idx})",
                    flush=True,
                )
                time.sleep(delay_seconds)
            except requests.RequestException as exc:
                if delay_seconds <= 0:
                    print(
                        f"Error fetching course offer for {school_code} "
                        f"year {year}: {exc}",
                        flush=True,
                    )
                    return None
                self._reset_guiahorarios_cookies()
                print(
                    f"Retrying course offer for {school_code} year {year} after "
                    f"request error (attempt {attempt_idx})",
                    flush=True,
                )
                time.sleep(delay_seconds)

        return None

    def _reset_guiahorarios_cookies(self) -> None:
        self._alteonp_cookie = ""
        self._altesp_cookie = ""
        self.session.cookies.clear()

    def download_oferta_cursos(
        self,
        output_dir: Path,
        school_codes: list[str],
        year: str,
        progress_callback: Callable[[int, int, str, str], None] | None = None,
    ) -> tuple[dict[str, Path], set[str], set[str]]:
        """Download the course offer of every school for a year.

        Successful responses are written to ``course_offer/{year}/{school}.json``.
        Empty and failed responses are returned to the caller so coverage can be
        recorded; existing files are never removed here.
        """
        target_dir = output_dir / "course_offer" / year
        target_dir.mkdir(parents=True, exist_ok=True)

        files: dict[str, Path] = {}
        empty_school_codes: set[str] = set()
        error_school_codes: set[str] = set()

        total = len(school_codes)
        for idx, code in enumerate(school_codes, 1):
            offer = self.get_oferta_cursos(code, year)
            status = "empty"
            if offer is None:
                status = "error"
                error_school_codes.add(code)
            elif self._has_course_offer_data(offer):
                data = self._parse_oferta_cursos(offer)
                if data:
                    file_path = target_dir / f"{code}.json"
                    file_path.write_text(
                        json.dumps(data, indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                    files[code] = file_path
                    status = "saved"
                else:
                    empty_school_codes.add(code)
            else:
                empty_school_codes.add(code)
            if progress_callback is not None:
                progress_callback(idx, total, code, status)
            time.sleep(self.course_offer_request_delay_seconds)

        return files, empty_school_codes, error_school_codes

    @staticmethod
    def _parse_oferta_cursos(response: Any) -> Any:
        if not response or not isinstance(response, dict):
            return None
        data_str = response.get("d")
        if not data_str or not isinstance(data_str, str):
            return None
        try:
            return json.loads(data_str)
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _has_course_offer_data(response: Any) -> bool:
        if not response or not isinstance(response, dict):
            return False
        data = response.get("d")
        return data is not None and data not in {"", "NO DATOS"}

    def get_horario_guia(self, sede: str, carrera: str, periodo: str) -> str:
        """POST tabla_guia_horario and return the HTML schedule table.

        Uses a module-level ``requests.post`` instead of the shared session so
        the caller can fetch combinations concurrently without sharing mutable
        cookie state. Network errors propagate: an HTTP error is not the same
        as an empty schedule and must be recorded as incomplete coverage.
        """
        endpoint = (
            "https://tecdigital.tec.ac.cr/tda-expediente-estudiantil/ajax/"
            "tabla_guia_horario"
        )
        response = requests.post(
            endpoint,
            data={"sede": sede, "carrera": carrera, "periodo": periodo},
            verify=True,
            timeout=60,
        )
        response.raise_for_status()
        return response.text

    def download_raw(
        self, output_dir: Path, campus_codes: list[str]
    ) -> dict[str, Path]:
        """Download raw academic unit data for the provided campus codes."""
        target_dir = output_dir / "academic_unit"
        target_dir.mkdir(parents=True, exist_ok=True)

        combined: dict[str, Any] = {}
        for campus_code in campus_codes:
            try:
                data = self.get_carreras_json(campus_code)
            except requests.RequestException as exc:
                print(
                    f"Error downloading academic units for campus "
                    f"{campus_code}: {exc}"
                )
                continue
            if isinstance(data, dict):
                combined[campus_code] = data

        output_path = target_dir / "carga_carreras_json.json"
        output_path.write_text(
            json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return {"json": output_path}

    def parse_horario_html(self, html: str) -> list[dict[str, Any]]:
        """Parse the guide HTML table into structured schedule rows."""
        from bs4 import BeautifulSoup

        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table", {"id": "tguiaHorario"})
        if not table:
            return []

        result: list[dict[str, Any]] = []
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 11:
                continue

            codigo = cells[0].get_text(strip=True)
            materia = cells[1].get_text(strip=True)
            grupo = normalize_group_code(cells[2].get_text(strip=True))
            creditos = cells[3].get_text(strip=True)
            raw_horario = cells[4].get_text(strip=True)
            aula = cells[5].get_text(strip=True)
            profesor = cells[6].get_text(strip=True)
            capacidad = cells[7].get_text(strip=True)
            tipo_materia = cells[8].get_text(strip=True).upper()
            tipo_grupo = cells[9].get_text(strip=True).upper()

            result.extend(
                self._parse_horario_entry(
                    codigo=codigo,
                    materia=materia,
                    grupo=grupo,
                    creditos=creditos,
                    raw_horario=raw_horario,
                    aula=aula,
                    profesor=profesor,
                    capacidad=capacidad,
                    tipo_materia=tipo_materia,
                    tipo_grupo=tipo_grupo,
                )
            )
        return result

    @staticmethod
    def _parse_required_int(value: str, field_name: str, context: str) -> int:
        text = value.strip()
        if not text or not text.isdigit():
            msg = (
                f"Invalid numeric value for {field_name}: {value!r} "
                f"(context: {context})"
            )
            raise ValueError(msg)
        return int(text)

    def _parse_horario_entry(
        self,
        codigo: str,
        materia: str,
        grupo: int | str,
        creditos: str,
        raw_horario: str,
        aula: str,
        profesor: str,
        capacidad: str,
        tipo_materia: str,
        tipo_grupo: str,
    ) -> list[dict[str, Any]]:
        pattern = r"([A-Za-zÁÉÍÓÚáéíóúñ]+)\s*-\s*(\d{1,2}:\d{1,2}:\d{1,2}:\d{1,2})"
        matches = re.findall(pattern, raw_horario)
        if not matches:
            return []

        context = f"course={codigo}, group={grupo}, schedule={raw_horario}"
        credits_value = self._parse_required_int(creditos, "CAN_CREDITOS", context)
        capacity_value = self._parse_required_int(capacidad, "CAPACIDAD", context)

        entries: list[dict[str, Any]] = []
        for dia, time_range in matches:
            parts = time_range.split(":")
            if len(parts) != 4:
                continue
            entries.append(
                {
                    "IDE_MATERIA": codigo,
                    "DSC_MATERIA": materia,
                    "IDE_GRUPO": grupo,
                    "CAN_CREDITOS": credits_value,
                    "CAPACIDAD": capacity_value,
                    "NOM_DIA": dia.upper(),
                    "HINICIO": f"{int(parts[0]):02d}:{int(parts[1]):02d}",
                    "HFIN": f"{int(parts[2]):02d}:{int(parts[3]):02d}",
                    "AULA": aula,
                    "NOM_PROFESOR": profesor,
                    "TIPO_MATERIA": tipo_materia,
                    "TIPO_GRUPO": tipo_grupo,
                }
            )
        return entries
