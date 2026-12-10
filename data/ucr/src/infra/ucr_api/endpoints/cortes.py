"""ORI Cortes historicos: authoritative carrera x recinto matrix.

``frmCortesHistoricosUniversitario.aspx`` defaults (GET) to the requested
year at recinto 11; each other recinto is reached with one postback on
``cboRecinto`` (keeping the ``selected`` cboAnio value). The download link
(``lnkDescargar``) returns the same matrix as PDF and is used only as a
fallback when a recinto's HTML table cannot be parsed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from claustrum_publisher.text import remove_accents

from src.domains.registry import RECINTOS
from src.infra.ucr_api.client import get_page
from src.infra.ucr_api.client import new_session
from src.infra.ucr_api.client import parse_page
from src.infra.ucr_api.client import postback
from src.infra.pdf import extract_page_texts

CORTES_URL = "https://consultasori.ucr.ac.cr/frmCortesHistoricosUniversitario.aspx"
_CODE_RE = re.compile(r"^\s*(\d{6})\b")


def parse_cortes_table(html: str) -> list[list[str]]:
    """Return data rows of the cortes table (header skipped), or []."""
    soup = BeautifulSoup(html, "lxml")
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        rows = [
            [cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])]
            for tr in trs
        ]
        header = [remove_accents(cell).upper() for cell in rows[0]]
        if any("CARRERA" in cell for cell in header) and any(
            "ADMISION" in cell for cell in header
        ):
            return [row for row in rows[1:] if any(row)]
    return []


def _rows_to_records(rows: list[list[str]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in rows:
        cells = (row + [""] * 5)[:5]
        code = cells[0].strip()
        if not re.fullmatch(r"\d{6}", code):
            continue
        records.append({
            "codigo": code,
            "carrera": cells[1],
            "admision": cells[2],
        })
    return records


def _codes_from_pdf_text(texts: list[str]) -> list[str]:
    codes: list[str] = []
    seen: set[str] = set()
    for text in texts:
        for line in text.splitlines():
            match = _CODE_RE.match(line)
            if match and match.group(1) not in seen:
                seen.add(match.group(1))
                codes.append(match.group(1))
    return codes


class CortesClient:
    """Client for the ORI cortes historicos page."""

    def fetch_recinto(self, code: str, year: int, work_dir: Path) -> dict[str, Any]:
        """Fetch one recinto's cortes rows (HTML first, PDF fallback)."""
        session = new_session()
        try:
            html = get_page(session, CORTES_URL)
            page = parse_page(html)
            selected_recinto = (page["selects"].get("cboRecinto") or {}).get("selected")
            selected_anio = (page["selects"].get("cboAnio") or {}).get("selected")
            if selected_recinto != code or selected_anio != str(year):
                response = postback(
                    session,
                    CORTES_URL,
                    html,
                    "cboRecinto",
                    extra={"cboRecinto": code, "cboAnio": str(year)},
                )
                html = response.text
            records = _rows_to_records(parse_cortes_table(html))
            if records:
                return {
                    "codigo": code,
                    "source": "html",
                    "rows": records,
                    "complete": True,
                }
            # HTML fallback: per-recinto PDF via lnkDescargar.
            response = postback(
                session,
                CORTES_URL,
                html,
                "lnkDescargar",
                extra={"cboRecinto": code, "cboAnio": str(year)},
            )
            if response.content[:4] == b"%PDF":
                pdf_path = work_dir / f"cortes_{year}_{code}.pdf"
                pdf_path.write_bytes(response.content)
                codes = _codes_from_pdf_text(extract_page_texts(pdf_path))
                if codes:
                    return {
                        "codigo": code,
                        "source": "pdf",
                        "rows": [{"codigo": c, "carrera": ""} for c in codes],
                        "complete": True,
                    }
            return {
                "codigo": code,
                "source": "error",
                "rows": [],
                "complete": False,
                "error": "cortes_table_not_found",
            }
        except Exception as exc:  # noqa: BLE001 - per-recinto isolation
            return {
                "codigo": code,
                "source": "error",
                "rows": [],
                "complete": False,
                "error": repr(exc),
            }
        finally:
            session.close()

    def fetch_all(self, year: int, work_dir: Path) -> dict[str, Any]:
        per_recinto: dict[str, Any] = {}
        for code, name in RECINTOS:
            entry = self.fetch_recinto(code, year, work_dir)
            entry["nombre"] = name
            per_recinto[code] = entry
        return {"anio": year, "per_recinto": per_recinto}
