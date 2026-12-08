#!/usr/bin/env python3
"""Search TEC Digital schedule guides for a professor across years and sedes.

The offering download in ``src/`` queries ``tec-appsext.itcr.ac.cr`` once per
(school, year). That upstream returns HTTP 500 for historical years, and its
client retries with 5s/15s backoff, so a 10-year search spends minutes sleeping
and still finds nothing.

The historical guide lives in TEC Digital instead:

    POST https://tecdigital.tec.ac.cr/tda-expediente-estudiantil/ajax/tabla_guia_horario
    data: sede=<campus code>&carrera=<school code>&periodo=<year>_<modality>_<number>

It answers for every archived period (2016 onwards), takes no cookies, and has
no rate limiting that requires sleeps. Requests are independent, so the search
runs them in parallel and finishes in seconds instead of minutes.

Example:
    uv run python scripts/find_professor_offerings.py \
        --professor Estrada --school CA --years 2016-2026
"""

from __future__ import annotations

import argparse
import concurrent.futures as futures
import json
import re
import threading
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

GUIDE_URL = (
    "https://tecdigital.tec.ac.cr/tda-expediente-estudiantil/ajax/tabla_guia_horario"
)

MODALITIES: dict[str, int] = {
    "A": 1,
    "N": 1,
    "B": 7,
    "H": 6,
    "C": 3,
    "I": 2,
    "M": 12,
    "S": 2,
    "T": 4,
    "V": 1,
}

MODALITY_LABELS: dict[str, str] = {
    "A": "Anual",
    "N": "Bianual",
    "B": "Bimestre",
    "H": "Formación humanística",
    "C": "Cuatrimestre",
    "I": "Intensivo",
    "M": "Mensual",
    "S": "Semestre",
    "T": "Trimestre",
    "V": "Verano",
}

DEFAULT_SEDES = ("CA", "SJ", "LI", "LM", "AL", "SC")

_thread_local = threading.local()


def get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": "Mozilla/5.0",
                "X-Requested-With": "XMLHttpRequest",
            }
        )
        _thread_local.session = session
    return session


def parse_years(raw: str) -> list[int]:
    years: list[int] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start, end = chunk.split("-", 1)
            years.extend(range(int(start), int(end) + 1))
        else:
            years.append(int(chunk))
    return sorted(set(years))


def parse_periods(raw: str | None) -> list[tuple[str, int]]:
    if not raw:
        return [(code, idx) for code, count in MODALITIES.items() for idx in range(1, count + 1)]
    periods: list[tuple[str, int]] = []
    for chunk in raw.split(","):
        parts = chunk.strip().upper().split("_")
        code = parts[0]
        if code not in MODALITIES:
            raise SystemExit(f"Unknown modality: {code}")
        indexes = [int(parts[1])] if len(parts) > 1 else range(1, MODALITIES[code] + 1)
        periods.extend((code, idx) for idx in indexes)
    return periods


def period_label(period: str) -> str:
    year, modality, number = period.split("_")
    return f"{year} - {MODALITY_LABELS.get(modality, modality)} {number}"


def extract_rows(html: str) -> list[list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", {"id": "tguiaHorario"})
    if not table:
        return []
    rows: list[list[str]] = []
    for row in table.find_all("tr"):
        cells = [cell.get_text(" ", strip=True) for cell in row.find_all("td")]
        if len(cells) >= 11:
            rows.append([re.sub(r"\s+", " ", cell) for cell in cells])
    return rows


def fetch_combo(sede: str, school: str, period: str, retries: int) -> tuple[str, str, list[list[str]]]:
    last_error: Exception | None = None
    for _ in range(retries + 1):
        try:
            response = get_session().post(
                GUIDE_URL,
                data={"sede": sede, "carrera": school, "periodo": period},
                timeout=30,
            )
            response.raise_for_status()
            return sede, period, extract_rows(response.text)
        except requests.RequestException as error:  # transient upstream errors only
            last_error = error
    print(f"warning: {sede} {period} failed: {last_error}")
    return sede, period, []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--professor", required=True, help="Substring of the professor name")
    parser.add_argument("--school", default="CA", help="Escuela/carrera code (default: CA)")
    parser.add_argument(
        "--sedes",
        default=",".join(DEFAULT_SEDES),
        help=f"Comma-separated campus codes (default: {','.join(DEFAULT_SEDES)})",
    )
    parser.add_argument(
        "--years",
        default="2016-2026",
        help="Years as a range or comma list (default: 2016-2026)",
    )
    parser.add_argument(
        "--periods",
        default=None,
        help="Modalities to probe, e.g. 'S,V' or 'S_1,S_2'. Default: all",
    )
    parser.add_argument("--workers", type=int, default=16, help="Parallel requests")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path")
    args = parser.parse_args()

    needle = args.professor.strip().upper()
    sedes = [sede.strip().upper() for sede in args.sedes.split(",") if sede.strip()]
    years = parse_years(args.years)
    periods = parse_periods(args.periods)

    combos = [
        (sede, args.school.upper(), f"{year}_{code}_{idx}")
        for year in years
        for code, idx in periods
        for sede in sedes
    ]

    found: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    with futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        for sede, period, rows in executor.map(
            lambda combo: fetch_combo(*combo, retries=2), combos
        ):
            for row in rows:
                if needle not in row[6].upper():
                    continue
                key = (period, sede, row[0], row[2])
                found[key] = {
                    "periodo": period,
                    "periodo_label": period_label(period),
                    "sede": sede,
                    "codigo": row[0],
                    "materia": row[1],
                    "grupo": row[2],
                    "profesor": row[6],
                    "tipo_grupo": row[9],
                }

    results = sorted(
        found.values(),
        key=lambda item: (item["periodo"], item["sede"], item["codigo"], item["grupo"]),
    )

    print(f"requests={len(combos)} matches={len(results)}")
    if not results:
        return
    print(f"{'periodo':10} {'sede':4} {'codigo':8} {'grupo':6} {'materia':34} tipo")
    for item in results:
        print(
            f"{item['periodo']:10} {item['sede']:4} {item['codigo']:8} "
            f"{item['grupo']:>5}  {item['materia'][:34]:34} {item['tipo_grupo']}"
        )

    if args.output:
        args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print(f"saved {args.output}")


if __name__ == "__main__":
    main()
