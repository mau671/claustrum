"""End-to-end UTN extraction and publishing pipeline."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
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
from src.domains.catalog.processors import process_catalog_full
from src.domains.catalog.processors import validate_snapshot_taxonomy
from src.domains.offering.processors import process_offerings
from src.domains.registry import build_registry
from src.university import UNIVERSITY
from src.workflows.download_workflow import download_offerings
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
    if catalog_coverage is not None and not catalog_coverage.get("complete", True):
        return False
    return True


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
    """Merge DB-existing courses under catalog courses (ITCR rule)."""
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
            "defaultCredits": row.get(
                "defaultCredits", row.get("default_credits", row.get("credits", 0))
            )
            or 0,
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


def generate_snapshot(
    year: int,
    raw_dir: Path,
    *,
    existing_fetcher: Callable[[], list[dict[str, Any]]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Download and build the canonical snapshot without publishing.

    Returns ``(snapshot, catalog_coverage, meta)``. No API client is built
    here, so this also serves offline snapshot generation; ``run`` builds
    the client first (clean env failure) and passes ``existing_fetcher``.
    """
    print(f"[registry] downloading UTN sources for year={year}", flush=True)
    download_registry(raw_dir)
    download_study_plans(raw_dir)
    registry = build_registry(raw_dir, year)
    print(
        "[registry] "
        f"campuses={len(registry.campuses)} units={len(registry.units)} "
        f"modalities={len(registry.modalities)} terms={len(registry.terms)}",
        flush=True,
    )

    catalog = process_catalog_full(registry, raw_dir)
    catalog_coverage = build_catalog_coverage(raw_dir, registry, catalog)
    modalities, terms = process_academic_period(registry)
    print(
        f"[catalog] courses={len(catalog.courses)} plans={len(catalog.plans)} "
        f"unitCampuses={len(catalog.unit_campuses)} modalities={len(modalities)} "
        f"terms={len(terms)} complete={catalog_coverage.get('complete')}",
        flush=True,
    )

    print(f"[offering] downloading schedule guide year={year}", flush=True)
    guia_report = download_offerings(raw_dir, year)
    if not guia_report.matches_requested:
        print(
            "[offering] WARNING: guide period does not match the requested "
            f"year (guia_year={guia_report.guia_year} "
            f"guia_period={guia_report.guia_period} requested={year}); no "
            "groups from another year will be published.",
            flush=True,
        )

    existing_rows: list[dict[str, Any]] = []
    if existing_fetcher is not None:
        try:
            existing_rows = existing_fetcher()
        except Exception as exc:  # noqa: BLE001 - fall back to catalog only
            print(
                f"[offering] WARNING: could not fetch existing courses "
                f"({exc}); offerings for DB-only courses may be dropped.",
                flush=True,
            )
            existing_rows = []
    offering_courses = _merge_existing_courses(catalog.courses, existing_rows)
    offerings, coverage, diagnostics = process_offerings(
        raw_dir, registry, guia_report, offering_courses, catalog.plans
    )
    groups_total = sum(len(offering["groups"]) for offering in offerings)
    print(
        f"[offering] offerings={len(offerings)} groups={groups_total} "
        f"coverage={len(coverage)} "
        f"unknownCourses={diagnostics.get('skipped_unknown_course')} "
        f"invalidGroups={diagnostics.get('skipped_invalid_group')} "
        f"invalidMeetings={diagnostics.get('skipped_invalid_meeting')} "
        f"guiaOnlyCourses={len(diagnostics.get('guia_only_courses') or [])}",
        flush=True,
    )

    # The snapshot catalog carries every course its offerings reference:
    # plan courses first (catalog precedence in _merge_existing_courses),
    # then DB-existing courses already known to the API (upserted back
    # idempotently), then guide-only courses. Without DB courses the
    # snapshot would reference courses it does not declare.
    final_courses = {
        normalize_text(course["code"]): course
        for course in offering_courses
        if isinstance(course, dict) and course.get("code")
    }
    for course in diagnostics.get("guia_only_courses") or []:
        if isinstance(course, dict):
            code = normalize_text(course.get("code", ""))
            if code and code not in final_courses:
                final_courses[code] = course
    courses = [final_courses[code] for code in sorted(final_courses)]

    snapshot = build_snapshot(
        university=UNIVERSITY,
        registry=registry,
        courses=courses,
        plans=catalog.plans,
        unit_campuses=catalog.unit_campuses,
        offerings=offerings,
        coverage=coverage,
        catalog_coverage=catalog_coverage,
        offering_diagnostics=diagnostics,
    )
    taxonomy = validate_snapshot_taxonomy(snapshot)
    print(
        "[snapshot] taxonomy validation ok "
        f"registeredUnits={taxonomy['registered_units']} "
        f"planUnits={taxonomy['plan_units']} "
        f"offeringUnits={taxonomy['offering_units']} "
        f"courses={taxonomy['courses']}",
        flush=True,
    )
    meta: dict[str, Any] = {
        "registry_counts": {
            "campuses": len(registry.campuses),
            "units": len(registry.units),
            "modalities": len(registry.modalities),
            "terms": len(registry.terms),
        },
        "modality_records": modalities,
        "terms": terms,
        "unit_campuses": catalog.unit_campuses,
        "catalog_courses": catalog.courses,
        "guia_report": guia_report,
        "diagnostics": diagnostics,
    }
    return snapshot, catalog_coverage, meta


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
        with tempfile.TemporaryDirectory(prefix="utn-") as temp_dir:
            raw_dir = Path(temp_dir)
            snapshot, catalog_coverage, meta = generate_snapshot(
                year,
                raw_dir,
                existing_fetcher=lambda: client.get_list(
                    client.scoped_path("courses"), {"includeInactive": "true"}
                ),
            )
            report.registry_counts = dict(meta["registry_counts"])
            report.catalog_coverage = catalog_coverage
            report.catalog_complete = bool(catalog_coverage.get("complete", True))

            catalog_snapshot = {
                "generatedAt": "",
                "snapshotSha256": "",
                "university": UNIVERSITY,
                "registry": {
                    "campuses": [
                        {
                            "code": item["code"],
                            "name": item["name"],
                            "units": item["units"],
                        }
                        for item in snapshot["registry"]["campuses"]
                    ],
                    "modalities": snapshot["registry"]["modalities"],
                },
                "terms": snapshot["terms"],
                "catalog": {
                    "courses": snapshot["catalog"]["courses"],
                    "plans": snapshot["catalog"]["plans"],
                    "unitCampuses": snapshot["catalog"]["unitCampuses"],
                    "coverage": catalog_coverage,
                },
                "catalogCoverage": catalog_coverage,
                "offerings": [],
                "coverage": [],
            }

            write_snapshot(SNAPSHOT_PATH, snapshot)
            print(f"[snapshot] {SNAPSHOT_PATH} sha256={snapshot['snapshotSha256']}")
            report.snapshot_sha256 = str(snapshot["snapshotSha256"])
            report.coverage_entries = len(snapshot["coverage"])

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
