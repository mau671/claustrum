"""Shared models for the UNED offering download and extraction phases."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.domains.registry import TermKey


@dataclass(frozen=True)
class HorariosOutcome:
    term: TermKey
    sede_consultada: str
    curso: str
    status: str  # "events" | "empty" | "error"
    events_n: int = 0

    @property
    def complete(self) -> bool:
        """A finished query (events or a verified empty) is complete."""
        return self.status in {"events", "empty"}


@dataclass
class OfferingDownloadReport:
    year: int
    sigoa_status: dict[tuple[str, int], str] = field(default_factory=dict)
    horarios: list[HorariosOutcome] = field(default_factory=list)

    @classmethod
    def from_raw_dir(cls, raw_dir: Path, year: int) -> OfferingDownloadReport:
        report = cls(year=year)
        sigoa_manifest = raw_dir / "sigoa" / "sigoa_manifest.json"
        if sigoa_manifest.exists():
            for entry in json.loads(sigoa_manifest.read_text(encoding="utf-8")):
                key = (entry["modality"], entry["period"])
                report.sigoa_status[key] = (
                    "ok" if entry.get("status") == "ok" else "error"
                )
        horarios_manifest = raw_dir / "horarios" / "horarios_manifest.json"
        if horarios_manifest.exists():
            payload: dict[str, Any] = json.loads(
                horarios_manifest.read_text(encoding="utf-8")
            )
            for entry in payload.get("outcomes", []):
                report.horarios.append(
                    HorariosOutcome(
                        term=TermKey(
                            year=int(entry["year"]),
                            modality=entry["modality"],
                            period=int(entry["period"]),
                        ),
                        sede_consultada=entry.get("sede_consultada", ""),
                        curso=entry.get("curso", ""),
                        status=entry.get("status", "error"),
                        events_n=int(entry.get("events_n", 0) or 0),
                    )
                )
        return report
