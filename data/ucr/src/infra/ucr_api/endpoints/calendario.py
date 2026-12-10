"""Official UCR academic calendar PDF (ORI).

Measured URL pattern (2026):
``https://ori.ucr.ac.cr/sites/default/files/archivos-2026/calendario_estudiantil_universitario_ucr_2026.pdf``
(requires cryptography for pypdf encrypted-object extraction in some
builds, hence the explicit dependency).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.infra.ucr_api.client import HTTP_TIMEOUT
from src.infra.ucr_api.client import new_session


def calendario_url(year: int) -> str:
    return (
        "https://ori.ucr.ac.cr/sites/default/files/"
        f"archivos-{year}/calendario_estudiantil_universitario_ucr_{year}.pdf"
    )


class CalendarioClient:
    """Client for the ORI calendario estudiantil PDF."""

    def __init__(self) -> None:
        self.session = new_session()

    def close(self) -> None:
        self.session.close()

    def download(self, year: int, dest: Path) -> dict[str, Any]:
        url = calendario_url(year)
        try:
            response = self.session.get(url, timeout=HTTP_TIMEOUT)
        except Exception as exc:  # noqa: BLE001 - calendar is best-effort
            return {"url": url, "is_pdf": False, "error": repr(exc)}
        is_pdf = response.content[:4] == b"%PDF" and response.status_code == 200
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
