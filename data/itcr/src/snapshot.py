"""Canonical snapshot construction and hashing."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.domains.registry import Registry


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def snapshot_sha256(snapshot: dict[str, Any]) -> str:
    payload = {
        key: value
        for key, value in snapshot.items()
        if key not in {"snapshotSha256", "generatedAt"}
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def build_snapshot(
    *,
    registry: Registry,
    courses: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    unit_campuses: list[dict[str, Any]],
    offerings: list[dict[str, Any]],
    coverage: list[dict[str, Any]],
    catalog_coverage: dict[str, Any] | None = None,
    offering_diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "generatedAt": datetime.now(UTC).isoformat(timespec="seconds").replace(
            "+00:00", "Z"
        ),
        "snapshotSha256": "",
        "registry": {
            "campuses": [
                {
                    "code": campus.code,
                    "name": campus.name,
                    "units": list(campus.units),
                }
                for campus in sorted(registry.campuses, key=lambda item: item.code)
            ],
            "modalities": [
                {"code": modality.code, "periods": modality.periods}
                for modality in sorted(
                    registry.modalities, key=lambda item: item.code
                )
            ],
        },
        "terms": [
            {
                "year": term.key.year,
                "modality": term.key.modality,
                "period": term.key.period,
                "events": list(term.events),
            }
            for term in sorted(
                registry.terms,
                key=lambda item: (item.key.year, item.key.modality, item.key.period),
            )
        ],
        "catalog": {
            "courses": courses,
            "plans": plans,
            "unitCampuses": unit_campuses,
        },
        "offerings": offerings,
        "coverage": coverage,
    }
    if catalog_coverage is not None:
        snapshot["catalogCoverage"] = catalog_coverage
        snapshot["catalog"]["coverage"] = catalog_coverage
    if offering_diagnostics is not None:
        snapshot["offeringDiagnostics"] = offering_diagnostics
    snapshot["snapshotSha256"] = snapshot_sha256(snapshot)
    return snapshot


def write_snapshot(path: Path, snapshot: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path
