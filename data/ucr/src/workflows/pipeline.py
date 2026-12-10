"""End-to-end UCR extraction and publishing pipeline."""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claustrum_publisher.client import ApiClient
from claustrum_publisher.publisher import PublishReport
from claustrum_publisher.publisher import Publisher
from claustrum_publisher.snapshot import build_snapshot
from claustrum_publisher.snapshot import write_snapshot
from claustrum_publisher.text import normalize_text
from src.domains.catalog.processors import build_catalog_coverage
from src.domains.catalog.processors import process_academic_period
from src.domains.catalog.processors import process_catalog
from src.domains.offering.processors import process_offerings
from src.domains.registry import Registry
from src.domains.registry import UnitRecord
from src.domains.registry import build_registry
from src.university import UNIVERSITY
from src.workflows.download_workflow import DEFAULT_CONCURRENCY
from src.workflows.download_workflow import download_offerings
from src.workflows.download_workflow import download_plan_fallbacks
from src.workflows.download_workflow import download_registry
from src.workflows.download_workflow import download_study_plans

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "data" / "snapshot.json"
STATE_PATH = Path(__file__).resolve().parents[2] / "data" / "last-published.json"


def _read_state() -> dict[str, Any]:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _report_is_complete(
    report: PublishReport | None, catalog_coverage: dict[str, Any] | None = None
) -> bool:
    if report is not None and not report.is_fully_complete():
        return False
    return not (
        catalog_coverage is not None and not catalog_coverage.get("complete", True)
    )


def state_payload(
    snapshot_sha256: str,
    *,
    complete: bool = True,
    report: PublishReport | None = None,
    catalog_coverage: dict[str, Any] | None = None,
    university: str = UNIVERSITY,
) -> dict[str, Any]:
    """Build the ``last-published.json`` payload (pure, testable)."""
    if report is not None:
        complete = _report_is_complete(report, catalog_coverage)
    payload: dict[str, Any] = {
        "university": university,
        "snapshotSha256": snapshot_sha256,
        "publishedAt": datetime.now(UTC).isoformat(),
        "complete": bool(complete),
    }
    if report is not None:
        payload["catalogComplete"] = bool(report.catalog_complete)
        payload["coverageGaps"] = len(report.coverage_gaps)
        payload["blockedScopes"] = report.blocked_scopes
        payload["failedWrites"] = report.failed_writes
        payload["skippedScopes"] = report.skipped_scopes
    return payload


def _write_state(
    snapshot_sha256: str,
    complete: bool | None = None,
    *,
    report: PublishReport | None = None,
    catalog_coverage: dict[str, Any] | None = None,
) -> None:
    if complete is None:
        complete = _report_is_complete(report, catalog_coverage)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(
            state_payload(
                snapshot_sha256,
                complete=complete,
                report=report,
                catalog_coverage=catalog_coverage,
            ),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _should_skip(
    previous: dict[str, Any],
    snapshot_sha256: str,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> bool:
    """Skip only after a fully complete publish of the same snapshot."""
    if dry_run or force or not snapshot_sha256:
        return False
    if previous.get("snapshotSha256") != snapshot_sha256:
        return False
    return previous.get("complete") is not False


def _merge_existing_courses(
    catalog_courses: list[dict[str, Any]],
    existing_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge DB-existing courses under catalog courses for offering extraction.

    Catalog courses take precedence. DB-only courses (e.g. from a plan whose
    draw failed today) keep their offerings from being dropped as unknown.
    The merged list is used only for offering processing, never written back
    into the snapshot catalog.
    """
    merged: dict[str, dict[str, Any]] = {}
    for row in existing_rows:
        if not isinstance(row, dict):
            continue
        code = normalize_text(
            row.get("code") or row.get("courseCode") or row.get("course")
        )
        if not code:
            continue
        merged[code] = {
            "code": code,
            "name": normalize_text(row.get("name")) or code,
            "defaultCredits": row.get("defaultCredits", row.get("default_credits", row.get("credits", 0))) or 0,
            "defaultWeeklyHours": row.get(
                "defaultWeeklyHours",
                row.get("default_weekly_hours", row.get("weeklyHours", 0)),
            )
            or 0,
        }
    for course in catalog_courses:
        code = normalize_text(course.get("code", ""))
        if code:
            merged[code] = course
    return [merged[code] for code in sorted(merged)]


def _print_registry(registry: Registry) -> None:
    print(
        "[registry] "
        f"campuses={len(registry.campuses)} "
        f"units={len(registry.units)} "
        f"modalities={len(registry.modalities)} "
        f"terms={len(registry.terms)}",
        flush=True,
    )


def _merge_guide_units(
    registry: Registry,
    unit_campuses: list[dict[str, Any]],
    offerings: list[dict[str, Any]],
    guide_units: dict[str, str],
) -> list[dict[str, Any]]:
    """Add guide-header units to the registry and unit-campus relations."""
    known_units = {unit.code: unit for unit in registry.units}
    relations = {(row["unit"], row["campus"]): dict(row) for row in unit_campuses}

    def ensure_unit(code: str, name: str) -> None:
        if code not in known_units:
            record = UnitRecord(code=code, name=name or code)
            registry.units.append(record)
            known_units[code] = record

    for offering in offerings:
        unit = str(offering["unit"])
        campus = str(offering["campus"])
        name = guide_units.get(unit) or (
            known_units[unit].name if unit in known_units else unit
        )
        ensure_unit(unit, name)
        if (unit, campus) not in relations:
            relations[(unit, campus)] = {
                "unit": unit,
                "unitName": known_units[unit].name,
                "campus": campus,
            }
    registry.units.sort(key=lambda unit: unit.code)

    campuses_by_code = {campus.code: campus for campus in registry.campuses}
    for campus in registry.campuses:
        campus.units = sorted(
            {
                unit
                for (unit, relation_campus) in relations
                if relation_campus == campus.code
            }
        )
    _ = campuses_by_code
    return [relations[key] for key in sorted(relations)]


def run(
    year: int,
    *,
    dry_run: bool = False,
    force: bool = False,
    force_deletes: bool = False,
    allow_deletes: bool = False,
) -> PublishReport:
    """Run registry, catalog, offering extraction and publishing."""
    client = ApiClient(university=UNIVERSITY)
    publisher = Publisher(
        client,
        university=UNIVERSITY,
        dry_run=dry_run,
        force_deletes=force_deletes,
        allow_deletes=allow_deletes,
    )
    report = publisher.report
    try:
        with tempfile.TemporaryDirectory(prefix="ucr-") as temp_dir:
            raw_dir = Path(temp_dir)

            print(f"[registry] downloading source for year={year}", flush=True)
            download_registry(raw_dir, year)
            registry = build_registry(raw_dir, year)
            _print_registry(registry)
            report.registry_counts = {
                "campuses": len(registry.campuses),
                "units": len(registry.units),
                "modalities": len(registry.modalities),
                "terms": len(registry.terms),
            }

            print("[catalog] downloading study plans", flush=True)
            download_study_plans(
                raw_dir,
                registry,
                concurrency=DEFAULT_CONCURRENCY,
            )
            # External alternatives (VD resolutions) are fetched up front;
            # the catalog processor only uses them when the CEA draw
            # (text + OCR ladder) stayed incomplete for that plan.
            alt_manifest = download_plan_fallbacks(
                raw_dir, concurrency=DEFAULT_CONCURRENCY
            )

            courses, plans, unit_campuses, draw_outcomes, catalog_diagnostics = (
                process_catalog(registry, raw_dir, alt_manifest)
            )
            modalities, terms = process_academic_period(registry)
            print(
                f"[catalog] courses={len(courses)} plans={len(plans)} "
                f"unitCampuses={len(unit_campuses)} modalities={len(modalities)} "
                f"terms={len(terms)} diagnostics={catalog_diagnostics}",
                flush=True,
            )

            print(f"[offering] downloading year={year}", flush=True)
            download_report = download_offerings(
                raw_dir,
                registry,
                year,
                concurrency=DEFAULT_CONCURRENCY,
            )
            try:
                existing_course_rows = client.get_list(
                    client.scoped_path("courses"), {"includeInactive": "true"}
                )
            except Exception as exc:  # noqa: BLE001 - fall back to catalog only
                print(
                    f"[offering] WARNING: could not fetch existing courses "
                    f"({exc}); offerings for DB-only courses may be dropped "
                    "and their scopes marked dirty.",
                    flush=True,
                )
                existing_course_rows = []
            offering_courses = _merge_existing_courses(courses, existing_course_rows)
            offerings, coverage, diagnostics, guide_courses = process_offerings(
                raw_dir,
                registry,
                download_report,
                offering_courses,
            )
            print(
                f"[offering] offerings={len(offerings)} coverage={len(coverage)} "
                f"fichas={diagnostics.get('fichas')} grupos={diagnostics.get('grupos')} "
                f"guideOnlyCourses={diagnostics.get('guide_only_courses')} "
                f"invalidGroups={diagnostics['skipped_invalid_group']} "
                f"invalidMeetings={diagnostics['skipped_invalid_meeting']}",
                flush=True,
            )

            # Guide-only courses are real offered courses: they join the
            # snapshot catalog (plan courses keep precedence on conflicts).
            catalog_codes = {str(course["code"]) for course in courses}
            for guide_course in guide_courses:
                if str(guide_course["code"]) not in catalog_codes:
                    courses.append(guide_course)
            courses.sort(key=lambda course: str(course["code"]))

            guide_units = diagnostics.pop("guide_units", {}) or {}
            unit_campuses = _merge_guide_units(
                registry, unit_campuses, offerings, guide_units
            )
            report.registry_counts = {
                "campuses": len(registry.campuses),
                "units": len(registry.units),
                "modalities": len(registry.modalities),
                "terms": len(registry.terms),
            }

            catalog_coverage = build_catalog_coverage(
                raw_dir,
                registry,
                draw_outcomes,
                unit_campuses=unit_campuses,
                diagnostics=catalog_diagnostics,
            )
            report.catalog_coverage = catalog_coverage
            report.catalog_complete = bool(catalog_coverage.get("complete", True))

            catalog_snapshot = {
                "generatedAt": "",
                "snapshotSha256": "",
                "university": UNIVERSITY,
                "registry": {
                    "campuses": [
                        {
                            "code": campus.code,
                            "name": campus.name,
                            "units": list(campus.units),
                        }
                        for campus in registry.campuses
                    ],
                    "modalities": [
                        {"code": modality.code, "periods": modality.periods}
                        for modality in registry.modalities
                    ],
                },
                "terms": terms,
                "catalog": {
                    "courses": courses,
                    "plans": plans,
                    "unitCampuses": unit_campuses,
                    "coverage": catalog_coverage,
                },
                "catalogCoverage": catalog_coverage,
                "offerings": [],
                "coverage": [],
            }

            snapshot = build_snapshot(
                university=UNIVERSITY,
                registry=registry,
                courses=courses,
                plans=plans,
                unit_campuses=unit_campuses,
                offerings=offerings,
                coverage=coverage,
                catalog_coverage=catalog_coverage,
                offering_diagnostics=diagnostics,
            )
            write_snapshot(SNAPSHOT_PATH, snapshot)
            print(f"[snapshot] {SNAPSHOT_PATH} sha256={snapshot['snapshotSha256']}")
            report.snapshot_sha256 = str(snapshot["snapshotSha256"])
            report.coverage_entries = len(coverage)

            previous = _read_state()
            if _should_skip(
                previous,
                report.snapshot_sha256,
                dry_run=dry_run,
                force=force,
            ):
                print("[publish] snapshot unchanged; skipping", flush=True)
                report.skipped = True
                return report

            print(
                f"[publish:catalog] {'dry-run' if dry_run else 'applying'}",
                flush=True,
            )
            publisher.publish_catalog(catalog_snapshot)

            print(
                f"[publish:offering] {'dry-run' if dry_run else 'applying'}",
                flush=True,
            )
            report = publisher.publish_offering(snapshot)
            if not dry_run:
                complete = _report_is_complete(report, catalog_coverage)
                _write_state(
                    report.snapshot_sha256,
                    complete=complete,
                    report=report,
                    catalog_coverage=catalog_coverage,
                )
                if not complete:
                    print(
                        "[publish] WARNING: partial publish (coverage gaps, "
                        "blocked scopes, failed writes, or incomplete "
                        "catalog); writes stand and the next run will retry. "
                        "State recorded with complete=false.",
                        flush=True,
                    )
            return report
    finally:
        client.close()
