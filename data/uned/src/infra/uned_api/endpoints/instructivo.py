"""Instructivo de matrícula download (the official sede registry source).

The current instructivo PDF answers plain ``requests`` directly (measured:
200, ~13 MB, 97 pages). Its pp. 26-28 table ``SEDE UNIVERSITARIA | CÓDIGO``
is the campus registry for this pipeline; parsing lives in
``domains/registry.py``.
"""

from __future__ import annotations

from pathlib import Path

from src.infra.uned_api.client import UnedApiClient

INSTRUCTIVO_URL = (
    "https://rg.uned.ac.cr/documentos/instructivo_matricula/instructivo.pdf"
)


def download_instructivo(raw_dir: Path) -> Path:
    """Download the current instructivo PDF into ``raw_dir/instructivo/``."""
    out_dir = raw_dir / "instructivo"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "instructivo.pdf"
    client = UnedApiClient()
    try:
        response = client.get(INSTRUCTIVO_URL, timeout=300)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            msg = (
                f"Instructivo download did not return a PDF "
                f"(content-type={response.headers.get('content-type')!r}, "
                f"{len(response.content)} bytes)"
            )
            raise RuntimeError(msg)
        target.write_bytes(response.content)
        print(
            f"[instructivo] downloaded {len(response.content)} bytes to {target}",
            flush=True,
        )
        return target
    finally:
        client.close()
