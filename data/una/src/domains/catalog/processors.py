"""Stateless catalog extraction (WP registry, DSpace plans, coverage).

The catalog is derived from this run's downloads only. UNA adaptation of the
ITCR processors: ``process_catalog`` also returns the DSpace parse
diagnostics so the coverage manifest can record no-code rows and failed
plan draws.
"""

from __future__ import annotations

import json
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
    """Return modalities and the Banner terms they produce for the year."""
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
    registry: Registry, raw_dir: Path
) -> tuple[
    list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]
]:
    """Return ``(courses, plans, unit_campuses, parse_diagnostics)``."""
    _, unit_campuses = process_academic_unit(registry)
    courses, plans, diagnostics = process_study_plan_complete(raw_dir, registry)
    return courses, plans, unit_campuses, diagnostics


def _load_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def build_catalog_coverage(
    raw_dir: Path,
    registry: Registry,
    *,
    parse_diagnostics: dict[str, Any] | None = None,
    enrichment_diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the canonical catalog coverage manifest for this run.

    Mirrors the ITCR manifest keys the shared publisher understands
    (``failed_unit_listings``, ``failed_study_plan_listings``,
    ``failed_plan_draws``) and adds UNA-only diagnostics under
    ``una_diagnostics`` (no-code DSpace rows, Banner 8 fetch errors and
    disjunction-semantics loss).
    """
    failed_unit_listings: list[dict[str, Any]] = []
    wp_meta = _load_json_file(raw_dir / "wp" / "meta.json")
    wp_ok = isinstance(wp_meta, dict) and int(wp_meta.get("posts") or 0) > 0
    if not wp_ok:
        failed_unit_listings.append(
            {
                "campus": "",
                "error": "wp_posts_not_fetched",
                "complete": False,
            }
        )
    if registry.wp_diagnostics.get("posts_without_unit"):
        failed_unit_listings.append(
            {
                "campus": "",
                "error": "posts_without_academic_unit",
                "complete": False,
            }
        )

    parse_diagnostics = parse_diagnostics or {}
    failed_study_listings: list[dict[str, Any]] = []
    for failure in parse_diagnostics.get("failed_handles", []) or []:
        handle = str(failure.get("handle") or "")
        associations = registry.associations_for_handle(handle)
        first = associations[0] if associations else {}
        failed_study_listings.append(
            {
                "campus": (first.get("campus_codes") or [""])[0],
                "unit": first.get("unit_code") or "",
                "externalHandle": handle,
                "error": failure.get("error") or "dspace_item_not_fetched",
                "complete": False,
            }
        )
    failed_plan_draws = [
        dict(entry)
        for entry in parse_diagnostics.get("failed_plan_draws", []) or []
        if isinstance(entry, dict)
    ]

    incomplete_units = sorted(
        {
            str(entry.get("unit"))
            for entry in failed_study_listings + failed_plan_draws
            if entry.get("unit")
        }
    )
    complete = not (
        failed_unit_listings or failed_study_listings or failed_plan_draws
    )
    una_diagnostics: dict[str, Any] = {
        "wp": dict(registry.wp_diagnostics),
        "dspace_items": int(parse_diagnostics.get("items") or 0),
        "dspace_pdfs_saved": int(parse_diagnostics.get("pdfs_saved") or 0),
        "plans_without_unit": int(parse_diagnostics.get("plans_without_unit") or 0),
        "dspace_parse": dict(parse_diagnostics.get("parse_totals") or {}),
    }
    if enrichment_diagnostics:
        una_diagnostics["banner8_course_detail"] = dict(enrichment_diagnostics)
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
            {
                str(entry.get("campus"))
                for entry in failed_unit_listings + failed_study_listings
                if entry.get("campus")
            }
        ),
        "una_diagnostics": una_diagnostics,
    }
