"""SIGOA course-offer client (ASP.NET WebForms, plain requests).

Measured flow (spike step1): one GET (~20 s) yields the hidden form fields;
each period is then enumerated with a single POST whose ``txtAsignatura``
query is empty (the empty search lists the whole period: 2026 cuatrimestres
727/739/788 rows, semestres 145/153). The ``__VIEWSTATE`` of each response
feeds the next POST in the same session, so a full year costs 1 GET + 5 POSTs.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from src.infra.uned_api.client import UnedApiClient, pace

SIGOA_URL = "https://produccion.uned.ac.cr/sigoa/consultaweb3.aspx"

# ddlPeriodo code -> (modality code, period number). Same numeric coding the
# Horarios PAC selector uses ("2026|5" = tercer cuatrimestre).
DDL_PERIODOS: dict[str, tuple[str, int]] = {
    "3": ("C", 1),
    "4": ("C", 2),
    "5": ("C", 3),
    "1": ("S", 1),
    "2": ("S", 2),
}

_ROW_RE = re.compile(
    r"Codigo:\s*(\S+)\s+Asignatura:\s*(.+?)\.\s+Se ofrece:\s*(.+)"
)


def hidden_fields(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "lxml")
    fields: dict[str, str] = {}
    for inp in soup.find_all("input", type="hidden"):
        name = inp.get("name")
        if name:
            fields[name] = inp.get("value") or ""
    return fields


def parse_sigoa_rows(html: str) -> tuple[list[dict[str, str]], int]:
    """Parse one SIGOA enumeration response into ``(rows, unparsed)``.

    Rows live in the second table, one cell per asignatura:
    ``Codigo: 03303 Asignatura: <nombre>. Se ofrece: <periodo literal>``.
    """
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict[str, str]] = []
    unparsed = 0
    tables = soup.find_all("table")
    candidates: list[Any] = []
    if len(tables) >= 2:
        candidates = tables[1].find_all("tr")
    if not candidates:
        candidates = soup.find_all("tr")
    for tr in candidates:
        text = tr.get_text(" ", strip=True)
        if not text:
            continue
        match = _ROW_RE.match(text)
        if match:
            rows.append(
                {
                    "codigo": match.group(1).strip(),
                    "nombre": match.group(2).strip(),
                    "se_ofrece": match.group(3).strip(),
                }
            )
        elif "Codigo:" in text:
            unparsed += 1
    if not rows and "Codigo:" in soup.get_text(" "):
        # Fallback: global regex over the flattened document text.
        flat = re.sub(r"\s+", " ", soup.get_text(" "))
        for match in _ROW_RE.finditer(flat):
            rows.append(
                {
                    "codigo": match.group(1).strip(),
                    "nombre": match.group(2).strip(),
                    "se_ofrece": match.group(3).strip(),
                }
            )
    return rows, unparsed


def download_sigoa(raw_dir: Path, year: int) -> list[dict[str, Any]]:
    """Enumerate every period of ``year``; returns the per-period manifest."""
    out_dir = raw_dir / "sigoa"
    out_dir.mkdir(parents=True, exist_ok=True)
    client = UnedApiClient()
    manifest: list[dict[str, Any]] = []
    try:
        started = time.time()
        response = client.get(SIGOA_URL, timeout=180)
        response.raise_for_status()
        fields = hidden_fields(response.text)
        print(
            f"[sigoa] GET form ok in {time.time() - started:.1f}s "
            f"({len(response.content)} bytes)",
            flush=True,
        )
        for ddl_code in ("3", "4", "5", "1", "2"):
            modality, period = DDL_PERIODOS[ddl_code]
            entry: dict[str, Any] = {
                "year": year,
                "ddl_periodo": ddl_code,
                "modality": modality,
                "period": period,
                "status": "error",
                "rows": 0,
                "unparsed": 0,
                "file": "",
                "error": "",
            }
            payload = dict(fields)
            payload["__EVENTTARGET"] = ""
            payload["__EVENTARGUMENT"] = ""
            payload["ddlAño"] = str(year)
            payload["ddlPeriodo"] = ddl_code
            payload["txtAsignatura"] = ""
            payload["Button1"] = "Buscar"
            pace(1.5)
            try:
                result = client.post(
                    SIGOA_URL, data=payload, headers={"Referer": SIGOA_URL}
                )
                result.raise_for_status()
                rows, unparsed = parse_sigoa_rows(result.text)
                filename = f"sigoa_{year}_{modality}_{period}.html"
                (out_dir / filename).write_text(result.text, encoding="utf-8")
                entry.update(
                    {"status": "ok", "rows": len(rows), "unparsed": unparsed, "file": filename}
                )
                print(
                    f"[sigoa] {year} {modality}{period}: rows={len(rows)} "
                    f"unparsed={unparsed}",
                    flush=True,
                )
                refreshed = hidden_fields(result.text)
                if refreshed.get("__VIEWSTATE"):
                    fields = refreshed
            except Exception as exc:  # noqa: BLE001 - recorded per period
                entry["error"] = str(exc)[:300]
                print(f"[sigoa] {year} {modality}{period}: ERROR {exc}", flush=True)
            manifest.append(entry)
            (out_dir / "sigoa_manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        return manifest
    finally:
        client.close()


def load_sigoa_rows(raw_dir: Path) -> dict[tuple[str, int], list[dict[str, str]]]:
    """Return ``{(modality, period): rows}`` from a completed SIGOA download."""
    manifest_path = raw_dir / "sigoa" / "sigoa_manifest.json"
    result: dict[tuple[str, int], list[dict[str, str]]] = {}
    if not manifest_path.exists():
        return result
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in manifest:
        if entry.get("status") != "ok" or not entry.get("file"):
            continue
        html = (raw_dir / "sigoa" / entry["file"]).read_text(encoding="utf-8")
        rows, _unparsed = parse_sigoa_rows(html)
        result[(entry["modality"], entry["period"])] = rows
    return result
