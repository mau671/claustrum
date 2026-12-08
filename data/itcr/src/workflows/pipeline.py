"""End-to-end ITCR extraction and publishing pipeline."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from src.domains.catalog.processors import process_academic_period
from src.domains.catalog.processors import process_catalog
from src.domains.offering.processors import process_offerings
from src.domains.registry import build_registry
from src.publisher.client import ApiClient
from src.publisher.publisher import PublishReport
from src.publisher.publisher import Publisher
from src.snapshot import build_snapshot
from src.snapshot import write_snapshot
from src.workflows.download_workflow import DEFAULT_CONCURRENCY
from src.workflows.download_workflow import download_offerings
from src.workflows.download_workflow import download_registry
from src.workflows.download_workflow import download_study_plans

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "data" / "snapshot.json"


def _print_registry(registry) -> None:
    print(
        "[registry] "
        f"campuses={len(registry.campuses)} "
        f"units={len(registry.units)} "
        f"modalities={len(registry.modalities)} "
        f"terms={len(registry.terms)}",
        flush=True,
    )


def _modalities_by_unit(plans: list[dict[str, Any]]) -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = {}
    for plan in plans:
        unit = str(plan["unit"])
        modality = plan.get("modality")
        if modality:
            mapping.setdefault(unit, set()).add(str(modality))
    return mapping


def run(year: int, *, dry_run: bool = False) -> PublishReport:
    """Run registry, catalog, offering extraction and publishing."""
    client = ApiClient()
    publisher = Publisher(client, dry_run=dry_run)
    report = publisher.report
    try:
        with tempfile.TemporaryDirectory(prefix="itcr-") as temp_dir:
            raw_dir = Path(temp_dir)

            print(f"[registry] downloading source for year={year}", flush=True)
            download_registry(raw_dir)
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

            courses, plans, unit_campuses = process_catalog(registry, raw_dir)
            modalities, terms = process_academic_period(registry)
            print(
                f"[catalog] courses={len(courses)} plans={len(plans)} "
                f"unitCampuses={len(unit_campuses)} modalities={len(modalities)} "
                f"terms={len(terms)}",
                flush=True,
            )

            catalog_snapshot = {
                "generatedAt": "",
                "snapshotSha256": "",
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
                },
                "offerings": [],
                "coverage": [],
            }

            print(
                f"[publish:catalog] {'dry-run' if dry_run else 'applying'}",
                flush=True,
            )
            publisher.publish_catalog(catalog_snapshot)

            print(f"[offering] downloading year={year}", flush=True)
            download_report = download_offerings(
                raw_dir,
                registry,
                year,
                modalities_by_unit=_modalities_by_unit(plans),
                concurrency=DEFAULT_CONCURRENCY,
            )
            offerings, coverage, diagnostics = process_offerings(
                raw_dir,
                registry,
                download_report,
                courses,
            )
            print(
                f"[offering] offerings={len(offerings)} coverage={len(coverage)} "
                f"unknownCourses={diagnostics['skipped_unknown_course']} "
                f"invalidGroups={diagnostics['skipped_invalid_group']} "
                f"invalidMeetings={diagnostics['skipped_invalid_meeting']}",
                flush=True,
            )

            snapshot = build_snapshot(
                registry=registry,
                courses=courses,
                plans=plans,
                unit_campuses=unit_campuses,
                offerings=offerings,
                coverage=coverage,
            )
            write_snapshot(SNAPSHOT_PATH, snapshot)
            print(f"[snapshot] {SNAPSHOT_PATH} sha256={snapshot['snapshotSha256']}")
            report.snapshot_sha256 = str(snapshot["snapshotSha256"])
            report.coverage_entries = len(coverage)

            print(
                f"[publish:offering] {'dry-run' if dry_run else 'applying'}",
                flush=True,
            )
            report = publisher.publish_offering(snapshot)
            return report
    finally:
        client.close()
