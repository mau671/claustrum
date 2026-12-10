"""Stateless download layer for the UNA sources.

All downloads go to a caller-provided temporary directory. Banner 9
sections are enumerated sequentially (the protocol re-establishes a term
session per subject); Banner 8 details are stateless GETs and use a small
thread pool.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.models import SubjectOutcome
from src.domains.registry import Registry
from src.infra.una_api.endpoints.banner8 import Banner8Client
from src.infra.una_api.endpoints.banner8 import split_course_code
from src.infra.una_api.endpoints.banner9 import SUBJECT_SLEEP_SECONDS
from src.infra.una_api.endpoints.banner9 import Banner9Client
from src.infra.una_api.endpoints.calendar import CalendarClient
from src.infra.una_api.endpoints.dspace import DSpaceClient
from src.infra.una_api.endpoints.wp import WpClient

DEFAULT_CONCURRENCY = 4


def download_registry(raw_dir: Path, year: int) -> None:
    """Download WP catalog, Banner 9 terms and the academic calendar."""
    wp_client = WpClient()
    try:
        wp_client.download_raw(raw_dir)
    finally:
        wp_client.close()

    banner9_client = Banner9Client()
    try:
        banner9_client.download_terms(raw_dir, year)
    finally:
        banner9_client.close()

    calendar_client = CalendarClient()
    try:
        calendar_client.download_raw(raw_dir, year)
    finally:
        calendar_client.close()


def download_study_plans(raw_dir: Path, registry: Registry) -> None:
    """Download every DSpace item linked from the WP posts of this run."""
    handles = sorted(
        {
            handle
            for assoc in registry.post_associations
            for handle in assoc.get("handles", [])
        }
    )
    print(f"[study_plan] downloading {len(handles)} DSpace items", flush=True)
    dspace_client = DSpaceClient()
    try:
        dspace_client.download_raw(raw_dir, handles)
    finally:
        dspace_client.close()


def download_course_enrichment(
    raw_dir: Path,
    codes: list[str],
    term_code: str,
    *,
    workers: int = DEFAULT_CONCURRENCY,
    fallback_term_code: str | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, Any]]:
    """Fetch Banner 8 course details for plan codes plus prereq targets.

    Two passes: plan codes first, then any prerequisite stub codes those
    details reference, so stubs also carry real credits and names.
    """
    client = Banner8Client()
    try:
        details, errors = client.fetch_many_course_details(
            codes, term_code, workers=workers, fallback_term_code=fallback_term_code
        )
        targets = sorted(
            {
                target
                for detail in details.values()
                for target in detail.get("prereq_codes", []) or []
                if target not in details and target not in errors
            }
        )
        if targets:
            more_details, more_errors = client.fetch_many_course_details(
                targets,
                term_code,
                workers=workers,
                fallback_term_code=fallback_term_code,
            )
            details.update(more_details)
            errors.update(more_errors)
    finally:
        client.close()
    banner8_dir = raw_dir / "banner8"
    banner8_dir.mkdir(parents=True, exist_ok=True)
    (banner8_dir / "course_details.json").write_text(
        json.dumps(
            {"term": term_code, "details": details, "errors": errors},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    diagnostics = {
        "term": term_code,
        "requested": len(set(codes)),
        "fetched": len(details),
        "errors": len(errors),
        "error_codes": sorted(errors)[:100],
    }
    return details, errors, diagnostics


def download_offerings(
    raw_dir: Path,
    registry: Registry,
    year: int,
    *,
    term_codes: list[str] | None = None,
    with_banner8_details: bool = True,
    workers: int = DEFAULT_CONCURRENCY,
) -> OfferingDownloadReport:
    """Enumerate Banner 9 sections per term/subject for one year."""
    report = OfferingDownloadReport(year=year)
    if term_codes is None:
        ordered = sorted(
            registry.banner_terms.items(),
            key=lambda item: (item[0].modality, item[0].period),
        )
        term_codes = [code for _key, code in ordered]
    banner9_client = Banner9Client()
    try:
        for term_code in term_codes:
            term_key = next(
                (key for key, code in registry.banner_terms.items() if code == term_code),
                None,
            )
            if term_key is None:
                continue
            subjects = banner9_client.download_subjects(raw_dir, term_code)
            subject_codes = [
                str(item.get("code"))
                for item in subjects
                if isinstance(item, dict) and item.get("code")
            ]
            print(
                f"[offering] term={term_code} subjects={len(subject_codes)}",
                flush=True,
            )
            for index, subject in enumerate(subject_codes):
                try:
                    sections, total = banner9_client.download_sections(
                        raw_dir, term_code, subject
                    )
                    status = "saved" if total else "empty"
                    report.subjects.append(
                        SubjectOutcome(
                            term=term_key,
                            term_code=term_code,
                            subject=subject,
                            status=status,
                            total_count=total,
                            fetched=len(sections),
                        )
                    )
                except Exception as exc:  # noqa: BLE001 - recorded per subject
                    report.subjects.append(
                        SubjectOutcome(
                            term=term_key,
                            term_code=term_code,
                            subject=subject,
                            status="error",
                            error=f"{type(exc).__name__}: {exc}",
                        )
                    )
                    print(
                        f"[offering] term={term_code} subject={subject} "
                        f"FAILED: {type(exc).__name__}: {exc}",
                        flush=True,
                    )
                if index + 1 < len(subject_codes):
                    time.sleep(SUBJECT_SLEEP_SECONDS)
    finally:
        banner9_client.close()

    if with_banner8_details:
        pairs: list[tuple[str, str]] = []
        sections_dir = raw_dir / "banner9" / "sections"
        if sections_dir.exists():
            for path in sorted(sections_dir.glob("*.json")):
                payload = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(payload, dict):
                    continue
                term_code = str(payload.get("term") or "")
                if term_code not in term_codes:
                    continue
                for section in payload.get("sections", []) or []:
                    if isinstance(section, dict):
                        crn = str(section.get("courseReferenceNumber") or "")
                        if crn:
                            pairs.append((term_code, crn))
        print(
            f"[offering] banner8 CRN details for {len(set(pairs))} sections",
            flush=True,
        )
        banner8_client = Banner8Client()
        try:
            capacities, errors = banner8_client.fetch_many_crn_details(
                pairs, workers=workers
            )
        finally:
            banner8_client.close()
        report.crn_capacities = capacities
        report.crn_detail_errors = len(errors)
        banner8_dir = raw_dir / "banner8"
        banner8_dir.mkdir(parents=True, exist_ok=True)
        (banner8_dir / "crn_details.json").write_text(
            json.dumps(
                {
                    "requested": len(set(pairs)),
                    "with_capacity": sum(
                        1 for value in capacities.values() if value is not None
                    ),
                    "errors": errors,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    return report


def download_offering_course_details(
    raw_dir: Path,
    term_code: str,
    *,
    workers: int = DEFAULT_CONCURRENCY,
    known_codes: set[str] | None = None,
    fallback_term_code: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Fetch Banner 8 details for every offered course code.

    One request per distinct (subject, digits) pair — suffix variants such
    as ``EIF100``/``EIF100O`` share the same Banner 8 page, whose faculty
    line the unit resolver uses for offering-only courses. Returns details
    keyed by every offered course code.
    """
    groups: dict[tuple[str, str], list[str]] = {}
    sections_dir = raw_dir / "banner9" / "sections"
    if sections_dir.exists():
        for path in sorted(sections_dir.glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                continue
            for section in payload.get("sections", []) or []:
                if not isinstance(section, dict):
                    continue
                subject = str(section.get("subject") or "")
                number = str(section.get("courseNumber") or "").strip()
                if not subject or not number:
                    continue
                code = f"{subject}{number}"
                try:
                    subj, digits, _suffix = split_course_code(code)
                except ValueError:
                    continue
                groups.setdefault((subj, digits), []).append(code)
    known = known_codes or set()
    if known:
        groups = {
            key: codes
            for key, codes in groups.items()
            if not any(
                code in known or f"{key[0]}{key[1]}" in known for code in codes
            )
        }
    representatives = [sorted(codes)[0] for codes in groups.values()]
    client = Banner8Client()
    try:
        details, errors = client.fetch_many_course_details(
            representatives,
            term_code,
            workers=workers,
            fallback_term_code=fallback_term_code,
        )
    finally:
        client.close()
    broadcast: dict[str, dict[str, Any]] = {}
    for codes in groups.values():
        representative = sorted(codes)[0]
        detail = details.get(representative)
        if detail is None:
            continue
        for code in codes:
            broadcast[code] = detail
    banner8_dir = raw_dir / "banner8"
    banner8_dir.mkdir(parents=True, exist_ok=True)
    (banner8_dir / "offering_course_details.json").write_text(
        json.dumps(
            {
                "term": term_code,
                "requested_groups": len(groups),
                "details": broadcast,
                "errors": errors,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(
        f"[offering] banner8 course details groups={len(groups)} "
        f"codes={len(broadcast)} errors={len(errors)}",
        flush=True,
    )
    return broadcast
