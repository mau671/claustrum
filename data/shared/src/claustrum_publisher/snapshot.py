"""Canonical snapshot construction and hashing (multi-university)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claustrum_publisher.client import normalize_university_slug


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def snapshot_sha256(snapshot: dict[str, Any]) -> str:
    payload = {
        key: value
        for key, value in snapshot.items()
        if key not in {"snapshotSha256", "generatedAt"}
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _field(row: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        if isinstance(row, dict):
            if name in row and row[name] is not None:
                return row[name]
        elif getattr(row, name, None) is not None:
            return getattr(row, name)
    return default


def _normalise_campuses(campuses: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for campus in campuses:
        rows.append(
            {
                "code": _field(campus, "code"),
                "name": _field(campus, "name"),
                "units": list(_field(campus, "units", default=[]) or []),
            }
        )
    return sorted(rows, key=lambda item: str(item["code"]))


def _normalise_modalities(modalities: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for modality in modalities:
        row: dict[str, Any] = {
            "code": _field(modality, "code", "modality", "modalityCode"),
            "periods": _field(
                modality, "periods", "periodsPerYear", "periods_per_year", default=0
            ),
        }
        name = _field(modality, "name", "modalityName")
        if name:
            row["name"] = name
        rows.append(row)
    return sorted(rows, key=lambda item: str(item["code"]))


def _normalise_terms(terms: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for term in terms:
        key = _field(term, "key")
        if key is not None and not isinstance(key, dict):
            rows.append(
                {
                    "year": _field(key, "year"),
                    "modality": _field(key, "modality"),
                    "period": _field(key, "period"),
                    "events": list(_field(term, "events", default=[]) or []),
                }
            )
        elif isinstance(term, dict):
            row = dict(term)
            row.setdefault("events", [])
            rows.append(row)
        else:
            rows.append(
                {
                    "year": _field(term, "year"),
                    "modality": _field(term, "modality"),
                    "period": _field(term, "period"),
                    "events": list(_field(term, "events", default=[]) or []),
                }
            )
    return sorted(
        rows,
        key=lambda item: (item.get("year", 0), item.get("modality", ""), item.get("period", 0)),
    )


def _registry_parts(
    registry: Any,
    campuses: list[Any] | None,
    modalities: list[Any] | None,
    terms: list[Any] | None,
) -> tuple[list[Any], list[Any], list[Any]]:
    if registry is not None:
        campuses = campuses if campuses is not None else _field(registry, "campuses", default=[])
        modalities = (
            modalities
            if modalities is not None
            else _field(registry, "modalities", default=[])
        )
        terms = terms if terms is not None else _field(registry, "terms", default=[])
    return list(campuses or []), list(modalities or []), list(terms or [])


def build_snapshot(
    *,
    university: str,
    registry: Any | None = None,
    campuses: list[Any] | None = None,
    modalities: list[Any] | None = None,
    terms: list[Any] | None = None,
    courses: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    unit_campuses: list[dict[str, Any]],
    offerings: list[dict[str, Any]],
    coverage: list[dict[str, Any]],
    catalog_coverage: dict[str, Any] | None = None,
    offering_diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the canonical snapshot for one university.

    ``registry`` may be a per-university registry object (with ``campuses``,
    ``modalities`` and ``terms`` attributes, as ITCR builds) or a dict with
    those keys; explicit ``campuses``/``modalities``/``terms`` lists take
    precedence. The slug lands in the top-level ``university`` field and is
    therefore covered by ``snapshotSha256``.
    """
    slug = normalize_university_slug(university)
    campus_rows, modality_rows, term_rows = _registry_parts(
        registry, campuses, modalities, terms
    )
    snapshot: dict[str, Any] = {
        "generatedAt": datetime.now(UTC).isoformat(timespec="seconds").replace(
            "+00:00", "Z"
        ),
        "snapshotSha256": "",
        "university": slug,
        "registry": {
            "campuses": _normalise_campuses(campus_rows),
            "modalities": _normalise_modalities(modality_rows),
        },
        "terms": _normalise_terms(term_rows),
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
