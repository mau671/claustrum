"""Stateless catalog extraction (courses, plans, unit campuses, coverage)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claustrum_publisher.text import normalize_text

from src.domains.registry import Registry
from src.domains.study_plan.processors import PlanExtraction
from src.domains.study_plan.processors import process_study_plans


@dataclass
class CatalogExtraction:
    courses: list[dict[str, Any]] = field(default_factory=list)
    plans: list[dict[str, Any]] = field(default_factory=list)
    unit_campuses: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    failed_draws: list[dict[str, Any]] = field(default_factory=list)


def process_campus(registry: Registry) -> list[dict[str, Any]]:
    """Return the campus catalogue discovered from the source."""
    return [
        {"code": campus.code, "name": campus.name}
        for campus in sorted(registry.campuses, key=lambda item: item.code)
    ]


def process_academic_unit(
    registry: Registry,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return academic units and their campus relations (matriz)."""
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


def merge_plan_unit_campuses(
    relations: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    unit_names_by_code: dict[str, str],
) -> list[dict[str, Any]]:
    """Union matrix relations with plan-implied ``(unit, campus)`` pairs.

    Every plan ``unit`` must appear in ``unitCampuses`` (the publisher
    creates academic units only from these relations, and the API rejects
    plans/offerings whose unit row does not exist). Names come from the
    registry when known, else the plan's career name, else the code.
    Offering-only ``(unit, campus)`` pairs are NOT added: the offerings
    API resolves campus and unit independently and never checks the
    academic-unit-campus association.
    """
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for relation in relations:
        unit = normalize_text(relation.get("unit", ""))
        campus = normalize_text(relation.get("campus", ""))
        if unit and campus:
            by_key.setdefault(
                (unit, campus),
                {
                    "unit": unit,
                    "unitName": normalize_text(relation.get("unitName", "")) or unit,
                    "campus": campus,
                },
            )
    for plan in plans:
        unit = normalize_text(plan.get("unit", ""))
        if not unit:
            continue
        name = (
            normalize_text(unit_names_by_code.get(unit, ""))
            or normalize_text(plan.get("name", ""))
            or unit
        )
        for campus_raw in plan.get("campuses", []) or []:
            campus = normalize_text(campus_raw)
            if campus:
                by_key.setdefault(
                    (unit, campus),
                    {"unit": unit, "unitName": name, "campus": campus},
                )
    return [by_key[key] for key in sorted(by_key)]


def validate_snapshot_taxonomy(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Fail loudly when plans/offerings reference unregistered units/courses.

    Registered units are the union of the snapshot registry campus unit
    lists and the ``catalog.unitCampuses`` relation codes (the only
    channel through which the publisher creates academic units). Every
    ``plan.unit`` and ``offering.unit`` must be registered, and every
    ``offering.course`` must exist in ``catalog.courses``.
    """
    registry_units = {
        normalize_text(unit)
        for campus in (snapshot.get("registry") or {}).get("campuses", []) or []
        if isinstance(campus, dict)
        for unit in (campus.get("units") or [])
        if normalize_text(unit)
    }
    catalog = snapshot.get("catalog") or {}
    relations = catalog.get("unitCampuses", []) or []
    relation_units = {
        normalize_text(relation.get("unit", ""))
        for relation in relations
        if isinstance(relation, dict) and normalize_text(relation.get("unit", ""))
    }
    registered = registry_units | relation_units
    course_codes = {
        normalize_text(course.get("code", ""))
        for course in catalog.get("courses", []) or []
        if isinstance(course, dict) and normalize_text(course.get("code", ""))
    }
    missing_plan_units = sorted(
        {
            normalize_text(plan.get("unit", ""))
            for plan in catalog.get("plans", []) or []
            if isinstance(plan, dict) and normalize_text(plan.get("unit", ""))
        }
        - registered
    )
    offerings = snapshot.get("offerings", []) or []
    missing_offering_units = sorted(
        {
            normalize_text(offering.get("unit", ""))
            for offering in offerings
            if isinstance(offering, dict) and normalize_text(offering.get("unit", ""))
        }
        - registered
    )
    missing_courses = sorted(
        {
            normalize_text(offering.get("course", ""))
            for offering in offerings
            if isinstance(offering, dict)
            and normalize_text(offering.get("course", ""))
        }
        - course_codes
    )
    if missing_plan_units or missing_offering_units or missing_courses:
        msg = (
            "Snapshot taxonomy validation failed: "
            f"plans reference unregistered units {missing_plan_units[:20]}; "
            f"offerings reference unregistered units {missing_offering_units[:20]}; "
            f"offerings reference courses missing from catalog {missing_courses[:20]}"
        )
        raise ValueError(msg)
    return {
        "registered_units": len(registered),
        "plan_units": len(
            {
                normalize_text(plan.get("unit", ""))
                for plan in catalog.get("plans", []) or []
                if isinstance(plan, dict)
            }
        ),
        "offering_units": len(
            {
                normalize_text(offering.get("unit", ""))
                for offering in offerings
                if isinstance(offering, dict)
            }
        ),
        "courses": len(course_codes),
    }


def process_catalog_full(registry: Registry, raw_dir: Path) -> CatalogExtraction:
    """Full catalog extraction with diagnostics and failed draws."""
    _, unit_campuses = process_academic_unit(registry)
    extraction = process_study_plans(raw_dir, registry)
    unit_campuses = merge_plan_unit_campuses(
        unit_campuses,
        extraction.plans,
        {unit.code: unit.name for unit in registry.units},
    )
    return CatalogExtraction(
        courses=extraction.courses,
        plans=extraction.plans,
        unit_campuses=unit_campuses,
        diagnostics=dict(extraction.diagnostics),
        failed_draws=list(extraction.failed_draws),
    )


def process_catalog(
    registry: Registry,
    raw_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(courses, plans, unit_campuses)`` for the canonical snapshot."""
    full = process_catalog_full(registry, raw_dir)
    return full.courses, full.plans, full.unit_campuses


def _load_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def build_catalog_coverage(
    raw_dir: Path,
    registry: Registry,
    extraction: CatalogExtraction | PlanExtraction | None = None,
) -> dict[str, Any]:
    """Build the catalog coverage manifest (same keys as the ITCR manifest).

    UTN listings are the degree fichas: a ficha without matriz campuses is a
    failed unit listing and a ficha without plan PDFs (or with a fetch
    error) is a failed study-plan listing. Failed plan draws come from the
    plan extraction. When ``extraction`` is omitted the plan draws are
    re-derived is avoided: callers pass the catalog extraction so PDFs are
    parsed once.
    """
    if extraction is None:
        full = process_catalog_full(registry, raw_dir)
        extraction = full
    failed_draws = list(extraction.failed_draws)
    diagnostics = dict(getattr(extraction, "diagnostics", {}) or {})

    fichas_payload = _load_json_file(raw_dir / "carreras" / "fichas.json")
    fichas = fichas_payload if isinstance(fichas_payload, list) else []

    failed_unit_listings: list[dict[str, Any]] = []
    failed_study_listings: list[dict[str, Any]] = []
    incomplete_units: set[str] = set()
    incomplete_campuses: set[str] = set()
    for ficha in fichas:
        if not isinstance(ficha, dict):
            continue
        ficha_url = str(ficha.get("url", ""))
        unit = normalize_text(registry.ficha_units.get(ficha_url, ""))
        campus_codes = [
            normalize_text(code) for code in (ficha.get("campus_codes") or [])
        ]
        campus_codes = [code for code in campus_codes if code]
        if ficha.get("error") or not campus_codes:
            failed_unit_listings.append(
                {
                    "campus": campus_codes[0] if campus_codes else "",
                    "ficha": ficha_url,
                    "error": ficha.get("error") or "missing_campus_matrix",
                    "complete": False,
                }
            )
            incomplete_campuses.update(campus_codes)
            if unit:
                incomplete_units.add(unit)
        plan_urls = ficha.get("plan_urls") or []
        if ficha.get("error") or not plan_urls:
            failed_study_listings.append(
                {
                    "campus": campus_codes[0] if campus_codes else "",
                    "unit": unit,
                    "ficha": ficha_url,
                    "error": ficha.get("error") or "no_plan_pdfs_linked",
                    "complete": False,
                }
            )
            if unit:
                incomplete_units.add(unit)

    failed_plan_draws: list[dict[str, Any]] = []
    seen_draws: set[tuple[str, Any]] = set()
    for entry in failed_draws:
        unit = normalize_text(entry.get("unit", ""))
        external_id = entry.get("externalPlanId")
        external_id = str(external_id).strip() if external_id is not None else None
        key = (unit, external_id)
        if key in seen_draws and external_id is not None:
            continue
        seen_draws.add(key)
        failed_plan_draws.append(
            {
                "campus": "",
                "unit": unit,
                "externalPlanId": external_id,
                "error": entry.get("error") or "plan_draw_not_fetched",
                "complete": False,
            }
        )
        if unit:
            incomplete_units.add(unit)

    complete = not (failed_unit_listings or failed_study_listings or failed_plan_draws)
    return {
        "complete": complete,
        "unit_campuses_complete": not failed_unit_listings,
        "study_plan_listings_complete": not failed_study_listings,
        "plan_draws_complete": not failed_plan_draws,
        "failed_unit_listings": failed_unit_listings,
        "failed_study_plan_listings": failed_study_listings,
        "failed_plan_draws": failed_plan_draws,
        "incomplete_units": sorted(incomplete_units),
        "incomplete_campuses": sorted(incomplete_campuses),
        "fichas_total": len(fichas),
        "plan_diagnostics": diagnostics,
        "units_named_by_code": sorted(
            unit.code for unit in registry.units if unit.name == unit.code
        ),
    }
