"""Stateless download layer for the UNED sources.

Order: instructivo (registry sedes) -> SIGOA full-year enumeration ->
study-plan discovery (HTML/PDF per school) -> Horarios targeted sweep
(needs SIGOA target courses + registry sedes). Everything lands in the
caller's temporary directory; nothing persists between runs.

Horarios configuration via environment (CLI surface stays
``--year/--dry-run/--force/--force-deletes``):

- ``UNED_HORARIOS_MODE``: ``targeted`` (default) | ``sede`` | ``off``.
- ``UNED_HORARIOS_SEDES``: comma-separated sede codes for targeted mode
  (default ``01`` — San José hub; sede-only enumeration is rejected by
  the UI, measured 2026-12-10).
"""

from __future__ import annotations

import os
from pathlib import Path

from src.domains.registry import Registry, load_careers
from src.infra.uned_api.endpoints.horarios import download_horarios
from src.infra.uned_api.endpoints.instructivo import download_instructivo
from src.infra.uned_api.endpoints.planes import download_study_plans
from src.infra.uned_api.endpoints.sigoa import download_sigoa, load_sigoa_rows


def horarios_mode() -> str:
    return os.environ.get("UNED_HORARIOS_MODE", "targeted").strip().lower() or "targeted"


def horarios_sedes() -> list[str]:
    raw = os.environ.get("UNED_HORARIOS_SEDES", "01")
    return [code.strip() for code in raw.split(",") if code.strip()] or ["01"]


def download_registry(raw_dir: Path) -> None:
    download_instructivo(raw_dir)


def download_sigoa_year(raw_dir: Path, year: int) -> None:
    download_sigoa(raw_dir, year)


def download_plans(raw_dir: Path, registry: Registry) -> None:
    download_study_plans(
        raw_dir,
        schools=registry.unit_codes(),
        careers=load_careers(raw_dir),
    )


def download_horarios_sweep(raw_dir: Path, registry: Registry, year: int) -> None:
    download_horarios(
        raw_dir,
        year=year,
        sigoa_rows_by_term=load_sigoa_rows(raw_dir),
        campus_codes=registry.campus_codes(),
        mode=horarios_mode(),
        sedes=horarios_sedes(),
    )
