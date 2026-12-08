"""Stateless catalog extraction.

The catalog is derived from the source study-plan responses and the registry of
the current run only. There are no ids, no merges with a previous ``data.json``
and no persistence.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.domains.registry import Registry
from src.domains.study_plan.processors import process_study_plan_complete


def process_campus(registry: Registry) -> list[dict[str, Any]]:
    """Return the campus catalogue discovered from the source."""
    return [
        {"code": campus.code, "name": campus.name}
        for campus in sorted(registry.campuses, key=lambda item: item.code)
    ]


def process_academic_unit(
    registry: Registry,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return academic units and their campus relations."""
    units = [
        {"code": unit.code, "name": unit.name}
        for unit in sorted(registry.units, key=lambda item: item.code)
    ]
    relations = [
        {
            "unit": unit.code,
            "unitName": unit.name,
            "campus": campus,
        }
        for unit in sorted(registry.units, key=lambda item: item.code)
        for campus in sorted(unit.campuses)
    ]
    return units, relations


def process_academic_period(
    registry: Registry,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return modalities and the terms they produce for the requested year."""
    modalities = [
        {
            "code": modality.code,
            "name": modality.name,
            "periods": modality.periods,
        }
        for modality in sorted(registry.modalities, key=lambda item: item.code)
    ]
    terms = [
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
    ]
    return modalities, terms


def process_catalog(
    registry: Registry,
    raw_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(courses, plans, unit_campuses)`` for the canonical snapshot."""
    _, unit_campuses = process_academic_unit(registry)
    courses, plans = process_study_plan_complete(raw_dir, registry)
    return courses, plans, unit_campuses
