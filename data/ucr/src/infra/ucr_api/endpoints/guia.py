"""GGH guias historicas (guiahorarios.ucr.ac.cr/ggh/).

Navigation, as measured: GET -> postback ``lnkConsultaGuiasHistoricas`` ->
postback ``cboGuiaHistorica`` with value ``1_1`` (SEMESTRAL - ORDINARIA).
The resulting page lists one ``__doPostBack`` link per
(recinto, ciclo, tipo); ciclo 3 of the year is listed under tipo ``1_1``
as ``"(Semestral-Ordinaria)"`` and maps to the VERANO term. Each download
needs a fresh session (ViewState-bound).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from claustrum_publisher.text import remove_accents

from src.domains.registry import RECINTOS
from src.infra.ucr_api.client import get_page
from src.infra.ucr_api.client import new_session
from src.infra.ucr_api.client import parse_page
from src.infra.ucr_api.client import postback

GGH_URL = "https://guiahorarios.ucr.ac.cr/ggh/"
GUIA_TIPO_SEMESTRAL_ORDINARIA = "1_1"

_LINK_RE = re.compile(
    r"^Guía Horarios\s+(.+?)\s+(\d)-(\d{4})\s+\(Semestral-Ordinaria\)",
    re.IGNORECASE,
)
_POSTBACK_RE = re.compile(r"__doPostBack\('([^']+)'")

_NAME_TO_CODE = {
    remove_accents(name).upper(): code for code, name in RECINTOS
}


def _recinto_code_from_link_text(text: str) -> str | None:
    normalized = remove_accents(text).upper()
    for name, code in _NAME_TO_CODE.items():
        if name in normalized:
            return code
    return None


def parse_guia_links(links: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract downloadable (recinto, ciclo, year, eventtarget) entries."""
    entries: list[dict[str, Any]] = []
    for link in links:
        match = _LINK_RE.match(link.get("text", ""))
        if not match:
            continue
        code = _recinto_code_from_link_text(match.group(1))
        if code is None:
            continue
        postback_match = _POSTBACK_RE.search(link.get("href") or "")
        if not postback_match:
            continue
        entries.append(
            {
                "recinto": code,
                "ciclo": int(match.group(2)),
                "year": int(match.group(3)),
                "eventtarget": postback_match.group(1),
                "link_text": link.get("text", ""),
            }
        )
    return entries


def _navigate_to_links(session: Any) -> tuple[str, list[dict[str, Any]]]:
    html = get_page(session, GGH_URL)
    response = postback(session, GGH_URL, html, "lnkConsultaGuiasHistoricas")
    html = response.text
    response = postback(
        session,
        GGH_URL,
        html,
        "cboGuiaHistorica",
        extra={"cboGuiaHistorica": GUIA_TIPO_SEMESTRAL_ORDINARIA},
    )
    html = response.text
    return html, parse_guia_links(parse_page(html)["links"])


class GuiaHistoricaClient:
    """Client for the GGH guias historicas (sessions are per-call)."""

    def close(self) -> None:
        """No persistent session is kept (fresh session per operation)."""

    def probe_index(self) -> dict[str, Any]:
        """List every downloadable (recinto, ciclo) pair, grouped by year."""
        session = new_session()
        try:
            _html, entries = _navigate_to_links(session)
        finally:
            session.close()
        ciclos_por_anio: dict[str, list[int]] = {}
        for entry in entries:
            bucket = ciclos_por_anio.setdefault(str(entry["year"]), [])
            if entry["ciclo"] not in bucket:
                bucket.append(entry["ciclo"])
        return {
            "entries": entries,
            "ciclos_por_anio": {
                year: sorted(ciclos)
                for year, ciclos in sorted(ciclos_por_anio.items())
            },
        }

    def download_guide(
        self, recinto: str, ciclo: int, year: int, dest: Path
    ) -> dict[str, Any]:
        """Download one guide PDF in a fresh session (never raises)."""
        record: dict[str, Any] = {
            "recinto": recinto,
            "ciclo": ciclo,
            "year": year,
            "is_pdf": False,
        }
        session = new_session()
        try:
            html, entries = _navigate_to_links(session)
            entry = next(
                (
                    item
                    for item in entries
                    if item["recinto"] == recinto
                    and item["ciclo"] == ciclo
                    and item["year"] == year
                ),
                None,
            )
            if entry is None:
                record["error"] = "link_not_found"
                return record
            response = postback(session, GGH_URL, html, entry["eventtarget"])
            record["status"] = response.status_code
            record["bytes"] = len(response.content)
            if response.content[:4] == b"%PDF":
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(response.content)
                record["is_pdf"] = True
                record["path"] = str(dest)
            else:
                record["error"] = "not_a_pdf"
            return record
        except Exception as exc:  # noqa: BLE001 - per-guide isolation
            record["error"] = repr(exc)
            return record
        finally:
            session.close()
