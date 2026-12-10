"""CEA study-plan table (cea.ucr.ac.cr/es/estructuras-curriculares).

The page lists one table per faculty/area with columns
CARRERA | DESCARGAR (label) | GRADO | CODIGO | SEDES | ESCUELA (the
Sedes Regionales table has no ESCUELA column). Every PDF link in a row is
one study plan file, usually ``/images/planes/<Area>/<Escuela>/<codigo>-<plan>.pdf``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from src.infra.ucr_api.client import HTTP_TIMEOUT
from src.infra.ucr_api.client import new_session

CEA_URL = "https://cea.ucr.ac.cr/es/estructuras-curriculares"

_HEADER_KEYS = {
    "CARRERA": "carrera",
    "DESCARGAR": "plan_label",
    "GRADO": "grado",
    "CODIGO": "codigo",
    "CÓDIGO": "codigo",
    "SEDES": "sedes",
    "ESCUELA": "escuela",
    "FACULTAD": "escuela",
}


def _area_heading(table: Any) -> str:
    element = table.previous_element
    while element is not None:
        if getattr(element, "name", None) in ("strong", "h1", "h2", "h3", "h4"):
            text = element.get_text(" ", strip=True)
            if text and len(text) < 120:
                return text
        element = getattr(element, "previous_element", None)
    return ""


def parse_cea_page(html: str) -> list[dict[str, Any]]:
    """Parse every CEA table row into {area, carrera, plan_label, grado,
    codigo, sedes, escuela, pdf_urls} (cells mapped by header name)."""
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [
            cell.get_text(" ", strip=True).replace("\xa0", " ")
            for cell in trs[0].find_all(["th", "td"])
        ]
        keys = [_HEADER_KEYS.get(cell.upper().strip(), "") for cell in header]
        if "codigo" not in keys or "carrera" not in keys:
            continue
        area = _area_heading(table)
        for tr in trs[1:]:
            cells = [
                cell.get_text(" ", strip=True).replace("\xa0", " ")
                for cell in tr.find_all(["td", "th"])
            ]
            if len(cells) < 2 or all(not cell for cell in cells):
                continue
            record: dict[str, Any] = {
                "area": area,
                "carrera": "",
                "plan_label": "",
                "grado": "",
                "codigo": "",
                "sedes": "",
                "escuela": "",
                "pdf_urls": [],
                "header": header,
            }
            for idx, key in enumerate(keys):
                if key and idx < len(cells):
                    record[key] = cells[idx]
            hrefs: list[str] = []
            for cell in tr.find_all(["td", "th"]):
                for link in cell.find_all("a", href=True):
                    hrefs.append(urljoin(CEA_URL, link["href"]))
            record["pdf_urls"] = [h for h in hrefs if ".pdf" in h.lower()]
            rows.append(record)
    return rows


class CeaClient:
    """Client for the CEA estructuras-curriculares page."""

    def __init__(self) -> None:
        self.session = new_session()

    def close(self) -> None:
        self.session.close()

    def fetch_rows(self) -> list[dict[str, Any]]:
        response = self.session.get(CEA_URL, timeout=HTTP_TIMEOUT)
        response.raise_for_status()
        return parse_cea_page(response.text)

    def download_plan_pdf(self, url: str, dest: Path) -> dict[str, Any]:
        """Download one plan PDF; returns a status record (never raises)."""
        try:
            response = self.session.get(url, timeout=HTTP_TIMEOUT)
        except Exception as exc:  # noqa: BLE001 - per-plan isolation
            return {"url": url, "status": None, "is_pdf": False, "error": repr(exc)}
        is_pdf = response.content[:4] == b"%PDF"
        record: dict[str, Any] = {
            "url": url,
            "status": response.status_code,
            "bytes": len(response.content),
            "is_pdf": is_pdf,
        }
        if is_pdf:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(response.content)
            record["path"] = str(dest)
        return record
