"""Stateless catalog extraction.

The catalog is derived from the source study-plan responses and the registry of
the current run only. There are no ids, no merges with a previous ``data.json``
and no persistence.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.domains.registry import Registry
from src.domains.study_plan.processors import process_study_plan_complete
from claustrum_publisher.text import normalize_text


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


def _load_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def build_catalog_coverage(raw_dir: Path, registry: Registry) -> dict[str, Any]:
    """Build the catalog coverage manifest from this run's raw downloads.

    The manifest records, per listing/draw, whether the source response was
    fetched. The publisher uses it to gate destructive replace-PUTs:
    ``unitCampuses``/``studyPlanCampuses`` fall back to additive union PUTs
    when their listing is incomplete, and plan content is only replaced when
    its draw was fetched.
    """
    failed_unit_listings: list[dict[str, Any]] = []
    units_payload = _load_json_file(
        raw_dir / "academic_unit" / "carga_carreras_json.json"
    )
    if not isinstance(units_payload, dict):
        units_payload = {}
    for campus in registry.campuses:
        response = units_payload.get(campus.code)
        if not isinstance(response, dict) or not isinstance(
            response.get("carreras"), list
        ):
            failed_unit_listings.append(
                {
                    "campus": campus.code,
                    "error": (
                        response.get("error")
                        if isinstance(response, dict)
                        else "missing_or_invalid_listing"
                    ),
                    "complete": False,
                }
            )

    planes_payload = _load_json_file(
        raw_dir / "study_plan" / "carga_planes_json.json"
    )
    if not isinstance(planes_payload, dict):
        planes_payload = {}
    failed_study_listings: list[dict[str, Any]] = []
    seen_combos: set[tuple[str, str]] = set()
    for response in planes_payload.values():
        if not isinstance(response, dict):
            continue
        campus = normalize_text(response.get("campus_code"))
        unit = normalize_text(response.get("academic_unit_code"))
        if campus and unit:
            seen_combos.add((campus, unit))
        if campus and unit and (
            response.get("error") or response.get("data") is None
        ):
            failed_study_listings.append(
                {
                    "campus": campus,
                    "unit": unit,
                    "error": response.get("error") or "missing_listing",
                    "complete": False,
                }
            )
    for campus in registry.campuses:
        for unit_code in campus.units:
            if (campus.code, unit_code) not in seen_combos:
                failed_study_listings.append(
                    {
                        "campus": campus.code,
                        "unit": unit_code,
                        "error": "listing_not_attempted_or_missing",
                        "complete": False,
                    }
                )

    draw_payload = _load_json_file(
        raw_dir / "study_plan" / "json_draw_angular.json"
    )
    if not isinstance(draw_payload, dict):
        draw_payload = {}
    failed_plan_draws: list[dict[str, Any]] = []
    for combo in draw_payload.values():
        if not isinstance(combo, dict):
            continue
        campus = normalize_text(combo.get("campus_code"))
        unit = normalize_text(combo.get("academic_unit_code"))
        for raw_plan in combo.get("plans", []) or []:
            if not isinstance(raw_plan, dict):
                continue
            if raw_plan.get("complete_data"):
                continue
            raw_external_id = raw_plan.get("external_plan_id")
            failed_plan_draws.append(
                {
                    "campus": campus,
                    "unit": unit,
                    "externalPlanId": (
                        str(raw_external_id).strip()
                        if raw_external_id is not None
                        else None
                    ),
                    "error": raw_plan.get("error") or "plan_draw_not_fetched",
                    "complete": False,
                }
            )
    # Deduplicate failed draws seen via several campus combos.
    deduped_draws: dict[tuple[str, Any], dict[str, Any]] = {}
    for entry in failed_plan_draws:
        key = (entry["unit"], entry["externalPlanId"])
        deduped_draws.setdefault(key, entry)
    failed_plan_draws = [deduped_draws[key] for key in sorted(deduped_draws, key=str)]

    incomplete_units = sorted(
        {entry["unit"] for entry in failed_study_listings if entry.get("unit")}
        | {entry["unit"] for entry in failed_plan_draws if entry.get("unit")}
    )
    complete = not (failed_unit_listings or failed_study_listings or failed_plan_draws)
    return {
        "complete": complete,
        "unit_campuses_complete": not failed_unit_listings,
        "study_plan_listings_complete": not failed_study_listings,
        "plan_draws_complete": not failed_plan_draws,
        "failed_unit_listings": failed_unit_listings,
        "failed_study_plan_listings": failed_study_listings,
        "failed_plan_draws": failed_plan_draws,
        "incomplete_units": incomplete_units,
        "incomplete_campuses": sorted(
            {entry["campus"] for entry in failed_unit_listings if entry.get("campus")}
        ),
    }


def process_catalog_with_coverage(
    registry: Registry,
    raw_dir: Path,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
]:
    """Return ``(courses, plans, unit_campuses, catalog_coverage)``."""
    courses, plans, unit_campuses = process_catalog(registry, raw_dir)
    return courses, plans, unit_campuses, build_catalog_coverage(raw_dir, registry)
