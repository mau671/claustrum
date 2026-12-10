"""End-to-end UNED extraction and publishing pipeline."""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claustrum_publisher.client import ApiClient
from claustrum_publisher.publisher import Publisher, PublishReport
from claustrum_publisher.snapshot import build_snapshot, write_snapshot
from claustrum_publisher.text import normalize_text

from src.domains.catalog.processors import (
    build_catalog_coverage,
    process_academic_period,
    process_catalog,
)
from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.processors import process_offerings
from src.domains.registry import build_registry
from src.university import UNIVERSITY
from src.workflows.download_workflow import (
    download_horarios_sweep,
    download_plans,
    download_registry,
    download_sigoa_year,
)

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "data" / "snapshot.json"
STATE_PATH = Path(__file__).resolve().parents[2] / "data" / "last-published.json"
TEMP_PREFIX = "uned-"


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
    """Merge DB-existing courses under catalog courses for offering extraction."""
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


def _print_registry(registry: Any) -> None:
    print(
        "[registry] "
        f"campuses={len(registry.campuses)} "
        f"units={len(registry.units)} "
        f"modalities={len(registry.modalities)} "
        f"terms={len(registry.terms)}",
        flush=True,
    )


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
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as temp_dir:
            raw_dir = Path(temp_dir)

            print(f"[registry] downloading instructivo for year={year}", flush=True)
            download_registry(raw_dir)
            registry = build_registry(raw_dir, year)
            _print_registry(registry)
            report.registry_counts = {
                "campuses": len(registry.campuses),
                "units": len(registry.units),
                "modalities": len(registry.modalities),
                "terms": len(registry.terms),
            }

            print(f"[sigoa] enumerating year={year}", flush=True)
            download_sigoa_year(raw_dir, year)

            print("[catalog] downloading study plans", flush=True)
            download_plans(raw_dir, registry)

            courses, plans, unit_campuses, catalog_diagnostics = process_catalog(
                registry, raw_dir
            )
            plan_diagnostics = catalog_diagnostics.get("plan_diagnostics") or {}
            catalog_coverage = build_catalog_coverage(
                raw_dir, registry, plan_diagnostics=plan_diagnostics
            )
            report.catalog_coverage = catalog_coverage
            report.catalog_complete = bool(catalog_coverage.get("complete", True))
            modalities, terms = process_academic_period(registry)
            print(
                f"[catalog] courses={len(courses)} plans={len(plans)} "
                f"unitCampuses={len(unit_campuses)} modalities={len(modalities)} "
                f"terms={len(terms)} "
                f"wildcardRows={plan_diagnostics.get('wildcard_rows', 0)} "
                f"nonCourseRequirements={plan_diagnostics.get('requirements_non_course', 0)}",
                flush=True,
            )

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

            print(f"[offering] horarios sweep year={year}", flush=True)
            download_horarios_sweep(raw_dir, registry, year)
            download_report = OfferingDownloadReport.from_raw_dir(raw_dir, year)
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
            offerings, coverage, diagnostics = process_offerings(
                raw_dir,
                registry,
                download_report,
                offering_courses,
                plans=plans,
            )
            print(
                f"[offering] offerings={len(offerings)} coverage={len(coverage)} "
                f"sigoaRows={diagnostics.get('sigoa_rows', 0)} "
                f"unknownUnit={diagnostics.get('skipped_unknown_unit', 0)} "
                f"horariosEvents={diagnostics.get('horarios_events', 0)} "
                f"horariosGroups={diagnostics.get('horarios_groups', 0)}",
                flush=True,
            )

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
