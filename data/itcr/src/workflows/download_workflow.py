"""Stateless download layer for the ITCR source.

All downloads go to a caller-provided temporary directory. Nothing is merged
with a previous run; ``data/raw`` is not part of this pipeline's state.
"""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.models import ScheduleOutcome
from src.domains.registry import Registry
from src.domains.registry import TermKey
from src.infra.tec_api.endpoints.academic_period import AcademicPeriodClient
from src.infra.tec_api.endpoints.academic_unit import AcademicUnitClient
from src.infra.tec_api.endpoints.campus import CampusClient
from src.infra.tec_api.endpoints.study_plan import StudyPlanClient
from claustrum_publisher.text import normalize_text

DEFAULT_CONCURRENCY = 4
SCHEDULE_ATTEMPTS = 3
SCHEDULE_RETRY_DELAY_SECONDS = 2


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def download_registry(raw_dir: Path, verify_ssl: bool = False) -> None:
    """Download the sources that describe campuses, units and periods."""
    campus_client = CampusClient()
    try:
        campus_client.download_raw(raw_dir)
    finally:
        campus_client.close()

    campus_payload = _read_json(raw_dir / "campus" / "carga_sedes_json.json")
    campus_codes = {
        str(item["key"]).strip()
        for item in campus_payload.get("sedes", [])
        if item.get("key")
    }
    html_path = raw_dir / "campus" / "carga_sedes_tds_lib.html"
    if html_path.exists():
        campus_codes.update(
            re.findall(
                r"<span value='([^']+)'>",
                html_path.read_text(encoding="utf-8"),
            )
        )
    campus_codes = sorted(campus_codes)

    unit_client = AcademicUnitClient(verify_ssl=verify_ssl)
    try:
        unit_client.download_raw(raw_dir, campus_codes)
    finally:
        unit_client.close()

    period_client = AcademicPeriodClient(verify_ssl=verify_ssl)
    try:
        period_client.download_raw(raw_dir)
    finally:
        period_client.close()


def download_study_plans(
    raw_dir: Path,
    registry: Registry,
    concurrency: int = DEFAULT_CONCURRENCY,
    verify_ssl: bool = False,
) -> None:
    """Download every study plan reachable from the registry."""
    combinations = [
        {"campus_code": campus.code, "academic_unit_code": unit_code}
        for campus in registry.campuses
        for unit_code in campus.units
    ]

    counters = {"done": 0}
    total = max(len(combinations), 1)

    def progress(payload: dict[str, Any]) -> None:
        if payload.get("event") == "combination":
            counters["done"] = int(payload.get("processed", counters["done"]))
            if counters["done"] % 20 == 0 or counters["done"] == total:
                print(
                    f"[study_plan] combinations {counters['done']}/{total}",
                    flush=True,
                )

    client = StudyPlanClient(verify_ssl=verify_ssl)
    try:
        client.download_raw(
            raw_dir,
            combinations,
            max_concurrency=max(concurrency, 1),
            progress_callback=progress,
        )
    finally:
        client.close()


def _schedule_combinations_from_offer(
    raw_dir: Path,
    registry: Registry,
    year: int,
    units: list[str],
) -> tuple[set[tuple[str, str, TermKey]], int]:
    """Derive (campus, unit, term) combos from the downloaded course offer."""
    campus_by_name = registry.campus_by_name()
    combos: set[tuple[str, str, TermKey]] = set()
    unmapped = 0

    for unit in units:
        path = raw_dir / "course_offer" / str(year) / f"{unit}.json"
        if not path.exists():
            continue
        rows = _read_json(path)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            campus = campus_by_name.get(normalize_text(row.get("DSC_SEDE")))
            if not campus:
                unmapped += 1
                continue
            modality = normalize_text(row.get("IDE_MODALIDAD"))
            period = str(row.get("IDE_PER_MOD", "")).strip()
            row_year = str(row.get("NUM_ANO", year)).strip()
            if not modality or not period.isdigit() or row_year != str(year):
                continue
            combos.add(
                (
                    campus,
                    unit,
                    TermKey(year=year, modality=modality, period=int(period)),
                )
            )
    return combos, unmapped


def _fallback_combinations(
    registry: Registry,
    year: int,
    failed_units: set[str],
    modalities_by_unit: dict[str, set[str]],
) -> set[tuple[str, str, TermKey]]:
    """Build every plausible combo for units whose course offer failed/empty.

    This is the schedule fallback: an HTTP error from ``course_offer`` is a
    coverage problem, not a reason to skip a school. Periods are never deleted
    when a schedule response is empty; the empty response is recorded instead.
    """
    modalities = {modality.code: modality for modality in registry.modalities}
    units = {unit.code: unit for unit in registry.units}
    combos: set[tuple[str, str, TermKey]] = set()

    for unit_code in sorted(failed_units):
        unit = units.get(unit_code)
        if unit is None:
            continue
        allowed = set(modalities_by_unit.get(unit_code, set()))
        if not allowed:
            allowed = set(modalities)
        allowed.add("V")
        for campus in unit.campuses:
            for modality_code in sorted(allowed):
                modality = modalities.get(modality_code)
                if modality is None:
                    continue
                for period in range(1, modality.periods + 1):
                    combos.add(
                        (
                            campus,
                            unit_code,
                            TermKey(
                                year=year,
                                modality=modality_code,
                                period=period,
                            ),
                        )
                    )
    return combos


def download_offerings(
    raw_dir: Path,
    registry: Registry,
    year: int,
    modalities_by_unit: dict[str, set[str]] | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
    verify_ssl: bool = False,
) -> OfferingDownloadReport:
    """Download course offers and guide schedules for one academic year."""
    units = registry.unit_codes()
    report = OfferingDownloadReport(year=year)
    client = AcademicUnitClient(verify_ssl=verify_ssl)

    try:
        print(f"[offering] course_offer year={year} units={len(units)}", flush=True)

        def offer_progress(idx: int, total: int, code: str, status: str) -> None:
            if idx % 10 == 0 or idx == total:
                print(
                    f"\r[offering] course_offer {idx:03d}/{total:03d} "
                    f"{code:<6} {status}",
                    end="",
                    flush=True,
                )

        files, empty_units, error_units = client.download_oferta_cursos(
            raw_dir,
            units,
            str(year),
            progress_callback=offer_progress,
        )
        print()

        for unit in units:
            if unit in files:
                report.course_offer_status[unit] = "saved"
            elif unit in error_units:
                report.course_offer_status[unit] = "error"
            else:
                report.course_offer_status[unit] = "empty"

        combos, unmapped = _schedule_combinations_from_offer(
            raw_dir, registry, year, units
        )
        failed_units = {unit for unit in units if unit not in files}
        combos |= _fallback_combinations(
            registry,
            year,
            failed_units,
            modalities_by_unit or {},
        )

        print(
            f"[offering] course_offer saved={len(files)} "
            f"empty={len(empty_units)} error={len(error_units)} | "
            f"schedule combos={len(combos)} unmapped_sede_rows={unmapped}",
            flush=True,
        )

        schedule_dir = raw_dir / "schedule_guia" / str(year)
        schedule_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(
            combos,
            key=lambda combo: (combo[0], combo[1], combo[2].modality, combo[2].period),
        )
        total = max(len(ordered), 1)
        completed = 0

        def fetch(combo: tuple[str, str, TermKey]) -> ScheduleOutcome:
            campus, unit, term = combo
            last_error: Exception | None = None
            for attempt in range(SCHEDULE_ATTEMPTS):
                time.sleep(client.schedule_request_delay_seconds)
                try:
                    html = client.get_horario_guia(
                        campus, unit, term.external_key
                    )
                    rows = client.parse_horario_html(html)
                    break
                except Exception as exc:  # noqa: BLE001 - retry transport/parse errors
                    last_error = exc
                    if attempt + 1 < SCHEDULE_ATTEMPTS:
                        time.sleep(SCHEDULE_RETRY_DELAY_SECONDS * (attempt + 1))
            else:
                print(
                    f"[offering] schedule {campus}/{unit}/{term.external_key} "
                    f"failed after {SCHEDULE_ATTEMPTS} attempts: "
                    f"{type(last_error).__name__}: {last_error}",
                    flush=True,
                )
                return ScheduleOutcome(
                    term=term, campus=campus, unit=unit, status="error"
                )

            file_path = schedule_dir / f"{campus}_{unit}_{term.external_key}.json"
            file_path.write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            return ScheduleOutcome(
                term=term,
                campus=campus,
                unit=unit,
                status="saved" if rows else "empty",
            )

        with ThreadPoolExecutor(max_workers=max(concurrency, 1)) as executor:
            futures = [executor.submit(fetch, combo) for combo in ordered]
            for future in futures:
                outcome = future.result()
                report.schedules.append(outcome)
                completed += 1
                if completed % 25 == 0 or completed == total:
                    print(
                        f"\r[offering] schedule {completed:04d}/{total:04d} "
                        f"{outcome.campus}/{outcome.unit}/{outcome.term.external_key} "
                        f"{outcome.status}",
                        end="",
                        flush=True,
                    )
        print()

        gaps = [outcome for outcome in report.schedules if not outcome.complete]
        if gaps:
            print(
                f"[offering] WARNING: {len(gaps)} schedule combinations have "
                "incomplete coverage; those scopes will be skipped and "
                "recorded as blocked while complete scopes are published.",
                flush=True,
            )
    finally:
        client.close()

    return report
