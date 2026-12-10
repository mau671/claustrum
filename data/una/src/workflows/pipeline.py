"""End-to-end UNA extraction and publishing pipeline."""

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
from src.domains.catalog.processors import build_catalog_coverage
from src.domains.catalog.processors import process_academic_period
from src.domains.catalog.processors import process_catalog
from src.domains.offering.processors import process_offerings
from src.domains.registry import build_registry
from src.domains.study_plan.processors import add_stub_courses
from src.domains.study_plan.processors import apply_course_enrichment
from src.university import UNIVERSITY
from src.workflows.download_workflow import DEFAULT_CONCURRENCY
from src.workflows.download_workflow import download_course_enrichment
from src.workflows.download_workflow import download_offering_course_details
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


def _print_registry(registry: Any) -> None:
    print(
        "[registry] "
        f"campuses={len(registry.campuses)} "
        f"units={len(registry.units)} "
        f"modalities={len(registry.modalities)} "
        f"terms={len(registry.terms)}",
        flush=True,
    )


def _merge_unit_campuses(
    relations: list[dict[str, Any]], derived: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for relation in [*relations, *derived]:
        key = (str(relation["unit"]), str(relation["campus"]))
        by_key.setdefault(key, dict(relation))
    return [by_key[key] for key in sorted(by_key)]


def run(
    year: int,
    *,
    dry_run: bool = False,
    force: bool = False,
    force_deletes: bool = False,
    allow_deletes: bool = False,
    with_banner8_details: bool = True,
    snapshot_only: bool = False,
    term_codes: list[str] | None = None,
) -> PublishReport:
    """Run registry, catalog, offering extraction and publishing."""
    client: ApiClient | None = None
    publisher: Publisher | None = None
    report = PublishReport(dry_run=True, university=UNIVERSITY)
    if not snapshot_only:
        # Created first, as in ITCR: without API_BASE_URL/API key the run
        # fails cleanly before any download or write.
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
        with tempfile.TemporaryDirectory(prefix="una-") as temp_dir:
            raw_dir = Path(temp_dir)

            print(f"[registry] downloading source for year={year}", flush=True)
            download_registry(raw_dir, year)
            registry = build_registry(raw_dir, year, term_codes=term_codes)
            _print_registry(registry)
            report.registry_counts = {
                "campuses": len(registry.campuses),
                "units": len(registry.units),
                "modalities": len(registry.modalities),
                "terms": len(registry.terms),
            }
            print(
                f"[registry] wp_posts={registry.wp_diagnostics.get('posts', 0)} "
                f"enrichment_term={registry.enrichment_term_code}",
                flush=True,
            )

            print("[catalog] downloading study plans", flush=True)
            download_study_plans(raw_dir, registry)
            courses, plans, unit_campuses, parse_diagnostics = process_catalog(
                registry, raw_dir
            )
            print(
                f"[catalog] pre-enrichment courses={len(courses)} plans={len(plans)} "
                f"unitCampuses={len(unit_campuses)}",
                flush=True,
            )

            print(
                f"[catalog] banner8 course details term={registry.enrichment_term_code}",
                flush=True,
            )
            fallback_term_code = (
                f"{year}20"
                if registry.enrichment_term_code != f"{year}20"
                else f"{year}10"
            )
            details, detail_errors, fetch_diagnostics = (
                download_course_enrichment(
                    raw_dir,
                    [str(course["code"]) for course in courses],
                    registry.enrichment_term_code,
                    workers=DEFAULT_CONCURRENCY,
                    fallback_term_code=fallback_term_code,
                )
            )
            courses = add_stub_courses(courses, details)
            apply_diagnostics = apply_course_enrichment(
                courses, plans, details, detail_errors
            )
            enrichment_diagnostics = {**fetch_diagnostics, **apply_diagnostics}
            catalog_coverage = build_catalog_coverage(
                raw_dir,
                registry,
                parse_diagnostics=parse_diagnostics,
                enrichment_diagnostics=enrichment_diagnostics,
            )
            report.catalog_coverage = catalog_coverage
            report.catalog_complete = bool(catalog_coverage.get("complete", True))
            modalities, terms = process_academic_period(registry)
            print(
                f"[catalog] courses={len(courses)} plans={len(plans)} "
                f"relations={sum(len(p['relations']) for p in plans)} "
                f"modalities={len(modalities)} terms={len(terms)} "
                f"catalogComplete={report.catalog_complete}",
                flush=True,
            )

            print(f"[offering] downloading year={year}", flush=True)
            download_report = download_offerings(
                raw_dir,
                registry,
                year,
                term_codes=[
                    code
                    for _key, code in sorted(
                        registry.banner_terms.items(),
                        key=lambda item: (
                            item[0].year,
                            item[0].modality,
                            item[0].period,
                        ),
                    )
                ]
                or term_codes,
                with_banner8_details=with_banner8_details,
                workers=DEFAULT_CONCURRENCY,
            )
            for term_code in sorted(
                {outcome.term_code for outcome in download_report.subjects}
            ):
                print(
                    f"[offering] term={term_code} "
                    f"sections={download_report.sections_for_term(term_code)}",
                    flush=True,
                )
            offering_details = download_offering_course_details(
                raw_dir,
                registry.enrichment_term_code,
                workers=DEFAULT_CONCURRENCY,
                known_codes=set(details),
                fallback_term_code=fallback_term_code,
            )
            faculty_by_course: dict[str, str] = {}
            for source_details in (details, offering_details):
                for code, detail in source_details.items():
                    faculty = str(detail.get("faculty") or "")
                    if faculty:
                        faculty_by_course[code] = faculty
            print(
                f"[offering] courses with banner8 faculty={len(faculty_by_course)}",
                flush=True,
            )
            offerings, coverage, diagnostics, extra_courses, derived_rels = (
                process_offerings(
                    raw_dir,
                    registry,
                    download_report,
                    courses,
                    plans,
                    crn_capacities=download_report.crn_capacities,
                    course_faculties=faculty_by_course,
                )
            )
            known_codes = {str(course["code"]) for course in courses}
            courses = sorted(
                [
                    *courses,
                    *(c for c in extra_courses if c["code"] not in known_codes),
                ],
                key=lambda course: str(course["code"]),
            )
            unit_campuses = _merge_unit_campuses(unit_campuses, derived_rels)
            failed_subjects = diagnostics.get("failed_subjects", [])
            print(
                f"[offering] offerings={len(offerings)} coverage={len(coverage)} "
                f"extraCourses={len(extra_courses)} "
                f"failedSubjects={len(failed_subjects)} "
                f"crnCapacityErrors={download_report.crn_detail_errors} "
                f"invalidGroups={diagnostics['skipped_invalid_group']} "
                f"invalidMeetings={diagnostics['skipped_invalid_meeting']} "
                f"unmappedCampus={diagnostics['skipped_unmapped_campus']} "
                f"unitSources={diagnostics.get('unit_resolution', {}).get('by_source', {})}",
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
            report.coverage_gaps = [
                entry for entry in coverage if not entry.get("complete", False)
            ]
            report.offering_diagnostics = diagnostics

            if snapshot_only:
                report.skipped = True
                print(
                    f"[snapshot-only] courses={len(courses)} plans={len(plans)} "
                    f"offerings={len(offerings)} coverage={len(coverage)} "
                    f"catalogComplete={report.catalog_complete} "
                    f"incompleteScopes={len(report.coverage_gaps)} "
                    f"failedSubjects={len(failed_subjects)}",
                    flush=True,
                )
                return report

            assert publisher is not None  # noqa: S101 - publish mode guard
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
        if client is not None:
            client.close()
