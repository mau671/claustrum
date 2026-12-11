"""Diff-and-apply publisher for a canonical per-university snapshot.

All reads and writes go under ``/universities/<slug>``. Guarantees preserved
from the ITCR publisher: incomplete coverage never deletes, the per-scope
delete guardrail (50 absolute / 5% ratio) defers deletes without aborting
other scopes, courses and professors are never auto-deleted, scopes are
isolated by ``(university, campus, unit, term)``, writes are batched, and
poison items are isolated one by one instead of aborting their batch.
"""

from __future__ import annotations

import inspect
import os
from dataclasses import dataclass, field
from typing import Any

from claustrum_publisher.client import ApiClient
from claustrum_publisher.client import ApiError
from claustrum_publisher.client import normalize_university_slug
from claustrum_publisher.diff import CollectionDiff
from claustrum_publisher.diff import active_counts
from claustrum_publisher.diff import campus_key
from claustrum_publisher.diff import collection_diff
from claustrum_publisher.diff import course_key
from claustrum_publisher.diff import coverage_is_complete
from claustrum_publisher.diff import coverage_key
from claustrum_publisher.diff import external_plan_id
from claustrum_publisher.diff import group_key
from claustrum_publisher.diff import is_active
from claustrum_publisher.diff import meeting_payload
from claustrum_publisher.diff import modality_key
from claustrum_publisher.diff import nested_diff
from claustrum_publisher.diff import offering_key
from claustrum_publisher.diff import offering_term_key
from claustrum_publisher.diff import pick
from claustrum_publisher.diff import professor_key
from claustrum_publisher.diff import unit_key
from claustrum_publisher.text import canonical_group_code
from claustrum_publisher.text import normalize_text

MAX_DELETES_ABSOLUTE = 50
MAX_DELETE_RATIO = 0.05
CATALOG_INCLUDE_RELATION_LIMIT = 1000
NESTED_BATCH_SIZE = 20
# Replace-list caps enforced by the API (apps/api/src/domain/Writes.ts and
# handlers). Replace handlers deactivate every row absent from the payload,
# so a replace list must never be split into sequential PUT chunks: each
# chunk would deactivate the previous ones. Oversized replace sets are
# refused before sending (callers record the failure per scope) instead.
REPLACE_CODES_MAX = 200  # CodesPut: unit/plan campus code lists
REPLACE_COLLECTION_MAX = 2000  # LevelCoursesPut / RelationsPut
MEETINGS_BATCH_MAX = 200  # add/replaceGroupMeetings runtime MAX_BATCH_SIZE


def _plain_code(row: dict[str, Any], *names: str) -> str:
    """Unscoped business code from a row (nested replacement sets)."""
    return normalize_text(pick(row, *names))


def _safe_item_label(item: Any) -> Any:
    if item is None or isinstance(item, (str, int, float, bool)):
        return item
    if isinstance(item, dict):
        for key_fn in (offering_key, course_key, campus_key, unit_key, professor_key):
            try:
                value = key_fn(item)
            except Exception:  # noqa: BLE001 - diagnostic labelling only
                continue
            if value:
                return str(value)
        label = {
            k: item[k]
            for k in ("code", "groupNumber", "externalPlanId", "id", "number", "fullName")
            if k in item
        }
        return label or repr(item)[:200]
    if isinstance(item, (list, tuple, set)):
        return [_safe_item_label(entry) for entry in item]
    return repr(item)[:200]


_DIAGNOSTIC_KEYS = (
    "skipped_unknown_course",
    "skipped_invalid_group",
    "skipped_invalid_meeting",
    "skipped_unknown_courses",
    "skipped_invalid_groups",
    "skipped_invalid_meetings",
    "unknown_course",
    "invalid_group",
    "invalid_meeting",
    "unknown_courses",
    "invalid_groups",
    "invalid_meetings",
)


# Scope key: (university, campus, unit, year, modality, period).
ScopeKey = tuple[str, str, str, int, str, int]


def _scope_from_string(text: str, university: str = "") -> ScopeKey | None:
    slug = str(university or "").strip().lower()
    for sep in ("|", "/"):
        if sep in text:
            parts = text.split(sep)
            if len(parts) == 6:
                try:
                    return (
                        parts[0].strip().lower(),
                        parts[1],
                        parts[2],
                        int(parts[3]),
                        parts[4],
                        int(parts[5]),
                    )
                except ValueError:
                    return None
            if len(parts) == 5:
                try:
                    return (
                        slug,
                        parts[0],
                        parts[1],
                        int(parts[2]),
                        parts[3],
                        int(parts[4]),
                    )
                except ValueError:
                    return None
            if len(parts) == 3 and "_" in parts[2]:
                bits = parts[2].split("_")
                if len(bits) == 3:
                    try:
                        return (
                            slug,
                            parts[0],
                            parts[1],
                            int(bits[0]),
                            bits[1],
                            int(bits[2]),
                        )
                    except ValueError:
                        return None
    parts = text.split("_")
    if len(parts) == 6:
        try:
            return (
                parts[0].strip().lower(),
                parts[1],
                parts[2],
                int(parts[3]),
                parts[4],
                int(parts[5]),
            )
        except ValueError:
            return None
    if len(parts) == 5:
        try:
            return (
                slug,
                parts[0],
                parts[1],
                int(parts[2]),
                parts[3],
                int(parts[4]),
            )
        except ValueError:
            return None
    return None


def _diagnostic_counts(value: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    if isinstance(value, dict):
        for key in _DIAGNOSTIC_KEYS:
            raw = value.get(key)
            if isinstance(raw, (int, float)) and raw:
                counts[key] = int(raw)
        nested = value.get("diagnostics")
        if isinstance(nested, dict):
            for key, count in _diagnostic_counts(nested).items():
                counts[key] = counts.get(key, 0) + count
    return counts


def _collect_diagnostic_scopes_from_entries(
    entries: Any,
    dirty: dict[ScopeKey, dict[str, int]],
    university: str = "",
) -> None:
    if isinstance(entries, dict):
        # Mapping scope-string -> counts, or a single entry, or by_scope/scopes.
        for container_key in ("by_scope", "byScope", "scopes", "entries"):
            if container_key in entries:
                _collect_diagnostic_scopes_from_entries(
                    entries[container_key], dirty, university
                )
                return
        for key, value in entries.items():
            counts = _diagnostic_counts(value)
            if not counts:
                continue
            if isinstance(value, dict) and ("campus" in value or "unit" in value):
                try:
                    scope = coverage_key(value, university or None)
                except Exception:  # noqa: BLE001 - malformed diagnostic entry
                    continue
            else:
                scope = _scope_from_string(str(key), university)
                if scope is None:
                    continue
            existing = dirty.setdefault(scope, {})
            for name, count in counts.items():
                existing[name] = existing.get(name, 0) + count
        return
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            counts = _diagnostic_counts(entry)
            if not counts:
                continue
            try:
                scope = coverage_key(entry, university or None)
            except Exception:  # noqa: BLE001 - malformed diagnostic entry
                continue
            existing = dirty.setdefault(scope, {})
            for name, count in counts.items():
                existing[name] = existing.get(name, 0) + count


def _extract_offering_diagnostics(
    snapshot: dict[str, Any],
    coverage: list[dict[str, Any]],
    university: str = "",
) -> dict[ScopeKey, dict[str, int]]:
    """Return {scope: counts} for scopes with row-level diagnostics."""
    dirty: dict[ScopeKey, dict[str, int]] = {}
    slug = str(university or "").strip().lower()

    def add_from(entries: Any) -> None:
        collected: dict[ScopeKey, dict[str, int]] = {}
        _collect_diagnostic_scopes_from_entries(entries, collected, slug)
        for scope, counts in collected.items():
            existing = dirty.setdefault(scope, {})
            for name, count in counts.items():
                existing[name] = existing.get(name, 0) + count

    for source in (
        snapshot.get("offeringDiagnostics"),
        snapshot.get("offering_diagnostics"),
        snapshot.get("diagnostics"),
    ):
        if source:
            add_from(source)
    for entry in coverage:
        counts = _diagnostic_counts(entry)
        if counts:
            try:
                dirty.setdefault(coverage_key(entry, slug or None), counts)
            except Exception:  # noqa: BLE001
                continue
    global_dirty = False
    for source in (
        snapshot.get("offeringDiagnostics"),
        snapshot.get("offering_diagnostics"),
        snapshot.get("diagnostics"),
    ):
        if isinstance(source, dict) and source.get("global_dirty"):
            global_dirty = True
    if global_dirty:
        for entry in coverage:
            try:
                dirty.setdefault(
                    coverage_key(entry, slug or None), {"global_dirty": 1}
                )
            except Exception:  # noqa: BLE001
                continue
    return dirty


def _scope_of_offering_key(key: tuple[Any, ...]) -> ScopeKey:
    """(university, campus, unit, year, modality, period) from an offering key."""
    if len(key) == 7:
        return (key[0], key[2], key[3], key[4], key[5], key[6])
    if len(key) == 6:
        return ("", key[1], key[2], key[3], key[4], key[5])
    msg = f"Unexpected offering key shape: {key!r}"
    raise ValueError(msg)


def _scope_dict(scope: Any, university: str = "") -> dict[str, Any]:
    """Normalise a scope (tuple/dict/row/entry) to {university, campus, unit, term}."""
    slug = str(university or "").strip().lower()
    if scope is None:
        return {"university": slug} if slug else {}
    if isinstance(scope, dict):
        if "campus" in scope or "unit" in scope:
            term = scope.get("term")
            payload: dict[str, Any] = {}
            scope_slug = scope.get("university") or slug
            if scope_slug:
                payload["university"] = scope_slug
            if scope.get("campus") is not None:
                payload["campus"] = scope.get("campus")
            if scope.get("unit") is not None:
                payload["unit"] = scope.get("unit")
            if isinstance(term, dict):
                payload["term"] = {
                    "year": term.get("year"),
                    "modality": term.get("modality"),
                    "period": term.get("period"),
                }
            elif term is not None:
                payload["term"] = term
            for extra in ("externalPlanId", "resource"):
                if scope.get(extra) is not None:
                    payload[extra] = scope[extra]
            return payload
        payload = dict(scope)
        if slug and "university" not in payload:
            payload["university"] = slug
        return payload
    if isinstance(scope, (list, tuple)):
        items = list(scope)
        if len(items) == 6:
            return {
                "university": items[0],
                "campus": items[1],
                "unit": items[2],
                "term": {"year": items[3], "modality": items[4], "period": items[5]},
            }
        if len(items) == 5:
            payload = {}
            if slug:
                payload["university"] = slug
            payload.update(
                {
                    "campus": items[0],
                    "unit": items[1],
                    "term": {
                        "year": items[2],
                        "modality": items[3],
                        "period": items[4],
                    },
                }
            )
            return payload
        result: dict[str, Any] = {"scope": items}
        if slug:
            result["university"] = slug
        return result
    result = {"scope": scope}
    if slug:
        result["university"] = slug
    return result


@dataclass
class ResourceStats:
    inserted: int = 0
    updated: int = 0
    deleted: int = 0
    restored: int = 0
    unchanged: int = 0


@dataclass
class PublishReport:
    resources: dict[str, ResourceStats] = field(default_factory=dict)
    coverage_gaps: list[dict[str, Any]] = field(default_factory=list)
    blocked_scopes: list[dict[str, Any]] = field(default_factory=list)
    pending_course_removals: list[str] = field(default_factory=list)
    pending_professor_removals: list[str] = field(default_factory=list)
    registry_counts: dict[str, int] = field(default_factory=dict)
    snapshot_sha256: str = ""
    coverage_entries: int = 0
    dry_run: bool = False
    skipped: bool = False
    # Per-scope independence diagnostics (additive; see README).
    failed_writes: list[dict[str, Any]] = field(default_factory=list)
    skipped_scopes: list[dict[str, Any]] = field(default_factory=list)
    incomplete_scopes: list[dict[str, Any]] = field(default_factory=list)
    catalog_coverage: dict[str, Any] = field(default_factory=dict)
    catalog_complete: bool = True
    catalog_gaps: list[dict[str, Any]] = field(default_factory=list)
    offering_diagnostics: dict[str, Any] = field(default_factory=dict)
    university: str = ""

    def stats(self, resource: str) -> ResourceStats:
        return self.resources.setdefault(resource, ResourceStats())

    @property
    def fully_complete(self) -> bool:
        """True only when nothing was skipped, blocked, or failed to write."""
        return bool(
            self.catalog_complete
            and not self.coverage_gaps
            and not self.blocked_scopes
            and not self.failed_writes
            and not self.skipped_scopes
            and not self.incomplete_scopes
            and not self.catalog_gaps
        )

    def is_fully_complete(self) -> bool:
        return self.fully_complete

    # Backwards-friendly alias.
    def is_complete(self) -> bool:
        return self.fully_complete


class PublisherAbort(RuntimeError):
    """Abort publishing when coverage or delete guardrails are violated."""

    def __init__(self, message: str, report: PublishReport) -> None:
        self.report = report
        super().__init__(message)


class CoverageGapError(PublisherAbort):
    """Raised when any coverage entry is incomplete."""


class DeleteGuardrailError(PublisherAbort):
    """Raised when the computed delete diff exceeds the safe threshold."""


class UniversityMismatchError(PublisherAbort):
    """Raised when ``snapshot.university`` differs from the client's slug."""


class Publisher:
    def __init__(
        self,
        client: ApiClient,
        *,
        university: str | None = None,
        dry_run: bool = False,
        force_deletes: bool = False,
        allow_deletes: bool = False,
    ) -> None:
        self.client = client
        # Slug resolution: explicit argument, then the client's university,
        # then CLAUSTRUM_UNIVERSITY. There is no legacy unscoped mode.
        raw_slug = (
            university
            or getattr(client, "university", None)
            or os.environ.get("CLAUSTRUM_UNIVERSITY", "")
        )
        if not str(raw_slug).strip():
            msg = (
                "A university slug is required to publish: pass "
                "university=, configure the ApiClient, or set "
                "CLAUSTRUM_UNIVERSITY"
            )
            raise ValueError(msg)
        self.university = normalize_university_slug(raw_slug)
        self._base_path = f"/universities/{self.university}"
        self.dry_run = dry_run
        # Escape hatch: bypasses the per-scope delete guardrail and the
        # row-diagnostic delete suppression. It never authorizes deletes in
        # an incomplete or unknown coverage scope.
        self.force_deletes = bool(force_deletes or allow_deletes)
        self.allow_deletes = self.force_deletes
        self.report = PublishReport(dry_run=dry_run, university=self.university)
        self._unit_campuses: dict[str, list[dict[str, Any]]] = {}
        self._failed_units: set[str] = set()
        self._failed_course_codes: set[str] = set()
        self._catalog: dict[str, Any] = {}

    @property
    def base_path(self) -> str:
        """Slug-scoped API prefix, e.g. ``/universities/itcr``."""
        return self._base_path

    def _validate_snapshot_university(self, snapshot: dict[str, Any]) -> None:
        raw = snapshot.get("university")
        slug = str(raw).strip().lower() if raw is not None else ""
        if slug != self.university:
            msg = (
                f"Snapshot university {raw!r} does not match the publisher "
                f"university {self.university!r}; refusing to publish"
            )
            raise UniversityMismatchError(msg, self.report)

    # ------------------------------------------------------------------
    # Diagnostics helpers
    # ------------------------------------------------------------------
    def _resource_from_path(self, path: str) -> str:
        relative = str(path).strip("/")
        prefix = f"universities/{self.university}"
        if relative.startswith(f"{prefix}/"):
            relative = relative[len(prefix) + 1 :]
        elif relative.startswith("universities/"):
            parts = relative.split("/")
            relative = "/".join(parts[2:])
        return relative.split("/")[0] if relative else relative

    def _record_failed_write(
        self,
        path: str,
        *,
        resource: str | None = None,
        scope: Any = None,
        item: Any = None,
        error: Any = None,
        status: int | None = None,
        reason: str | None = None,
        method: str | None = None,
    ) -> dict[str, Any]:
        if scope is not None and isinstance(scope, (dict, list, tuple)):
            scope = _scope_dict(scope, self.university)
        entry: dict[str, Any] = {
            "path": path,
            "resource": resource or self._resource_from_path(path),
            "method": method,
            "scope": scope,
            "item": _safe_item_label(item),
            "error": str(error) if error is not None else (reason or ""),
            "status": status,
        }
        if reason:
            entry["reason"] = reason
        if isinstance(error, ApiError):
            entry["status"] = error.status
            entry["error"] = str(error)
        self.report.failed_writes.append(entry)
        return entry

    def _block_scope(
        self,
        scope: Any,
        reason: str,
        *,
        resource: str | None = None,
        **details: Any,
    ) -> dict[str, Any]:
        """Record a blocked scope once per (scope, reason)."""
        payload = _scope_dict(scope, self.university)
        payload.setdefault("university", self.university)

        def entry_scope(entry: dict[str, Any]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key in (
                "university",
                "campus",
                "unit",
                "term",
                "externalPlanId",
                "resource",
                "scope",
            ):
                if entry.get(key) is not None:
                    result[key] = entry[key]
            return result

        for existing in self.report.blocked_scopes:
            if existing.get("reason") == reason and entry_scope(existing) == payload:
                for key, value in details.items():
                    existing.setdefault(key, value)
                return existing
        entry: dict[str, Any] = {**payload, "reason": reason}
        if resource:
            entry["resource"] = resource
        entry.update(details)
        # Catalog-plan blocks carry no campus; keep the entry readable.
        self.report.blocked_scopes.append(entry)
        return entry

    def _call_post_batches(
        self, path: str, items: list[dict[str, Any]], *, batch_size: int
    ) -> Any:
        fn = self.client.post_batches
        try:
            params = inspect.signature(fn).parameters
            accepts = "batch_size" in params or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
        except (TypeError, ValueError):
            accepts = True
        if accepts:
            return fn(path, items, batch_size=batch_size)
        return fn(path, items)  # type: ignore[call-arg]

    def _post_batches_isolated(
        self,
        path: str,
        items: list[dict[str, Any]],
        *,
        batch_size: int = 200,
        resource: str | None = None,
        scope: Any = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """POST a batch; on ApiError retry items individually (poison isolation).

        Returns ``(successful_items, failed_items)``. Flat catalog creates keep
        the default 200 chunk; nested offering/group creates pass 20.
        """
        if not items or self.dry_run:
            return list(items), []
        successes: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        for start in range(0, len(items), batch_size):
            chunk = items[start : start + batch_size]
            try:
                self._call_post_batches(path, chunk, batch_size=batch_size)
                successes.extend(chunk)
            except ApiError:
                for item in chunk:
                    try:
                        self.client.post(path, item)
                        successes.append(item)
                    except Exception as exc:  # noqa: BLE001 - isolate poison item
                        failures.append(item)
                        self._record_failed_write(
                            path, resource=resource, scope=scope, item=item, error=exc
                        )
        return successes, failures

    def _patch_one(self, path: str, payload: Any, *, resource=None, scope=None, item=None) -> bool:
        try:
            self.client.patch(path, payload)
            return True
        except Exception as exc:  # noqa: BLE001 - per-item isolation
            self._record_failed_write(
                path, resource=resource, scope=scope, item=item or payload,
                error=exc, method="PATCH",
            )
            return False

    def _delete_one(self, path: str, payload: Any = None, *, resource=None, scope=None, item=None) -> bool:
        try:
            self.client.delete(path, payload)
            return True
        except Exception as exc:  # noqa: BLE001 - per-item isolation
            self._record_failed_write(
                path, resource=resource, scope=scope, item=item if item is not None else payload,
                error=exc, method="DELETE",
            )
            return False

    # ------------------------------------------------------------------
    # Catalog
    # ------------------------------------------------------------------
    def publish(self, snapshot: dict[str, Any]) -> PublishReport:
        self.publish_catalog(snapshot)
        self.publish_offering(snapshot)
        return self.report

    def publish_catalog(self, snapshot: dict[str, Any]) -> PublishReport:
        self._validate_snapshot_university(snapshot)
        relations = snapshot["catalog"]["unitCampuses"]
        self._catalog = self._parse_catalog_coverage(snapshot)
        self.report.catalog_coverage = self._catalog.get("raw") or {}
        self.report.catalog_complete = bool(self._catalog.get("complete", True))
        self.report.catalog_gaps = list(self._catalog.get("gaps") or [])
        self._failed_units = set()
        self._failed_course_codes = set()
        # Publish order: campuses -> units -> modalities -> terms -> courses
        # -> unitCampuses -> plans/children. Modalities go before terms and
        # plans because both resolve/create against the modality code.
        # Offerings run after the catalog.
        self._publish_campuses(snapshot["registry"]["campuses"])
        self._publish_academic_units(relations)
        self._publish_modalities((snapshot.get("registry") or {}).get("modalities") or [])
        self._publish_terms(snapshot["terms"])
        self._publish_courses(snapshot["catalog"]["courses"])
        self._publish_unit_campuses(relations)
        self._publish_study_plans(snapshot["catalog"]["plans"])
        return self.report

    def publish_offering(self, snapshot: dict[str, Any]) -> PublishReport:
        self._validate_snapshot_university(snapshot)
        coverage = snapshot.get("coverage", [])
        gaps = [entry for entry in coverage if not coverage_is_complete(entry)]
        self.report.coverage_gaps = gaps
        self.report.incomplete_scopes = [
            {**_scope_dict(entry, self.university), "reason": "incomplete_coverage"}
            for entry in gaps
        ]
        # Incomplete scopes are skipped/recorded inside _publish_offerings;
        # they no longer abort unrelated complete scopes.
        diagnostics = _extract_offering_diagnostics(snapshot, coverage, self.university)
        if diagnostics:
            self.report.offering_diagnostics = {
                "|".join(str(part) for part in scope): counts
                for scope, counts in diagnostics.items()
            }
        if not self._catalog and (
            "catalogCoverage" in snapshot
            or "catalogManifest" in snapshot
            or isinstance(snapshot.get("catalog"), dict)
            and ("coverage" in snapshot["catalog"] or "coverageManifest" in snapshot["catalog"])
        ):
            parsed = self._parse_catalog_coverage(snapshot)
            self._catalog = parsed
            self.report.catalog_coverage = parsed.get("raw") or {}
            self.report.catalog_complete = bool(parsed.get("complete", True))
            self.report.catalog_gaps = list(parsed.get("gaps") or [])

        years = sorted(
            {int(term["year"]) for term in snapshot["terms"]}
            | {
                int(offering["term"]["year"])
                for offering in snapshot["offerings"]
            }
        )
        self._publish_offerings(snapshot["offerings"], coverage, years, snapshot)
        return self.report

    # -- catalog coverage manifest -------------------------------------
    @staticmethod
    def _find_catalog_manifest(snapshot: dict[str, Any]) -> dict[str, Any] | None:
        candidates: list[Any] = [
            snapshot.get("catalogCoverage"),
            snapshot.get("catalogManifest"),
            snapshot.get("catalogCoverageManifest"),
            snapshot.get("coverageManifest"),
        ]
        catalog = snapshot.get("catalog")
        if isinstance(catalog, dict):
            candidates += [
                catalog.get("coverage"),
                catalog.get("coverageManifest"),
                catalog.get("catalogCoverage"),
            ]
        for candidate in candidates:
            if isinstance(candidate, dict) and candidate:
                return candidate
            if isinstance(candidate, list) and candidate:
                return {"complete": False, "gaps": candidate}
        return None

    def _parse_catalog_coverage(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        raw = self._find_catalog_manifest(snapshot)
        if raw is None:
            return {"present": False, "complete": True, "raw": {}}
        gaps: list[dict[str, Any]] = []

        def entries(*names: str) -> list[Any]:
            for name in names:
                value = raw.get(name)
                if isinstance(value, list):
                    return value
            return []

        failed_unit_campuses: set[str] = set()
        for entry in entries(
            "failed_unit_listings", "unit_listing_failures", "failed_campuses",
            "unitCampusesFailures",
        ):
            if isinstance(entry, dict):
                code = entry.get("campus") or entry.get("campus_code") or entry.get("code")
                if code:
                    failed_unit_campuses.add(normalize_text(code))
                gaps.append({"kind": "unit_listing", **entry})
            elif entry:
                failed_unit_campuses.add(normalize_text(entry))
                gaps.append({"kind": "unit_listing", "campus": str(entry)})

        failed_listing_combos: set[tuple[str, str]] = set()
        failed_listing_units: set[str] = set()
        for entry in entries(
            "failed_study_plan_listings", "failed_plan_listings",
            "study_plan_listing_failures", "failed_listings",
        ):
            if isinstance(entry, dict):
                campus = normalize_text(entry.get("campus") or entry.get("campus_code"))
                unit = normalize_text(entry.get("unit") or entry.get("academic_unit_code"))
                if campus and unit:
                    failed_listing_combos.add((campus, unit))
                if unit:
                    failed_listing_units.add(unit)
                gaps.append({"kind": "study_plan_listing", **entry})
            elif entry:
                gaps.append({"kind": "study_plan_listing", "value": str(entry)})

        failed_plan_keys: set[tuple[str, str]] = set()
        failed_plan_ids: set[str] = set()

        def _plan_id_str(raw_id: Any) -> str | None:
            if raw_id is None or str(raw_id).strip() == "":
                return None
            return str(raw_id).strip()

        def add_failed_plan(entry: Any) -> None:
            if isinstance(entry, dict):
                unit = normalize_text(entry.get("unit") or entry.get("academic_unit_code"))
                raw_id = pick(
                    entry, "externalPlanId", "external_plan_id", "planId", "id", "key"
                )
                plan_id = _plan_id_str(raw_id)
                if plan_id is not None:
                    failed_plan_ids.add(plan_id)
                    if unit:
                        failed_plan_keys.add((unit, plan_id))
                gaps.append({"kind": "plan_draw", **entry})
            elif entry is not None:
                plan_id = _plan_id_str(entry)
                if plan_id is not None:
                    failed_plan_ids.add(plan_id)
                gaps.append({"kind": "plan_draw", "externalPlanId": _plan_id_str(entry)})

        for entry in entries("failed_plan_draws", "plan_draw_failures", "failed_plans"):
            add_failed_plan(entry)
        for entry in entries("incomplete_plans"):
            add_failed_plan(entry)
        for entry in entries("plan_draws", "plans"):
            if isinstance(entry, dict) and entry.get("complete") is False:
                add_failed_plan(entry)
        for entry in entries("study_plan_listings"):
            if isinstance(entry, dict) and entry.get("complete") is False:
                campus = normalize_text(entry.get("campus") or entry.get("campus_code"))
                unit = normalize_text(entry.get("unit") or entry.get("academic_unit_code"))
                if campus and unit:
                    failed_listing_combos.add((campus, unit))
                if unit:
                    failed_listing_units.add(unit)
                gaps.append({"kind": "study_plan_listing", **entry})
        for entry in entries("unit_listings", "units_by_campus_listings"):
            if isinstance(entry, dict) and entry.get("complete") is False:
                code = entry.get("campus") or entry.get("campus_code") or entry.get("code")
                if code:
                    failed_unit_campuses.add(normalize_text(code))
                gaps.append({"kind": "unit_listing", **entry})

        incomplete_units = {
            normalize_text(unit)
            for unit in entries("incomplete_units", "failed_units")
            if unit
        }
        failed_listing_units.update(incomplete_units)
        for entry in entries("incomplete_campuses"):
            if entry:
                failed_unit_campuses.add(normalize_text(entry))
                gaps.append({"kind": "unit_listing", "campus": str(entry)})
        for entry in entries("gaps", "failures"):
            if not isinstance(entry, dict):
                continue
            kind = normalize_text(entry.get("kind") or entry.get("type") or "")
            if kind:
                gaps.append(entry)
            unit = normalize_text(entry.get("unit") or entry.get("academic_unit_code"))
            campus = normalize_text(entry.get("campus") or entry.get("campus_code"))
            if unit and campus:
                failed_listing_combos.add((campus, unit))
            if unit:
                failed_listing_units.add(unit)
                incomplete_units.add(unit)
            if campus and "unit" in kind:
                failed_unit_campuses.add(campus)
            raw_id = pick(entry, "externalPlanId", "external_plan_id", "planId", "id")
            if raw_id is not None and "plan" in kind:
                plan_id = _plan_id_str(raw_id)
                if plan_id is not None:
                    failed_plan_ids.add(plan_id)
        desired_plan_ids: set[str] = set()
        catalog = snapshot.get("catalog")
        if isinstance(catalog, dict):
            for plan in catalog.get("plans") or []:
                if not isinstance(plan, dict):
                    continue
                raw_id = pick(
                    plan, "externalPlanId", "external_plan_id", "planId", "id", "key"
                )
                plan_id = _plan_id_str(raw_id)
                if plan_id is not None:
                    desired_plan_ids.add(plan_id)

        relevant_gaps = []
        for entry in gaps:
            if entry.get("kind") == "plan_draw":
                raw_id = pick(
                    entry, "externalPlanId", "external_plan_id", "planId", "id", "key"
                )
                plan_id = _plan_id_str(raw_id)
                if plan_id is not None and plan_id not in desired_plan_ids:
                    continue
            relevant_gaps.append(entry)
        relevant_failed_plan_ids = failed_plan_ids & desired_plan_ids
        failed_plan_ids = relevant_failed_plan_ids
        failed_plan_keys = {
            (unit, plan_id)
            for unit, plan_id in failed_plan_keys
            if plan_id in desired_plan_ids
        }
        unit_incomplete = bool(failed_unit_campuses) or (
            raw.get("unit_campuses_complete") is False
        )
        listing_incomplete = bool(failed_listing_combos) or (
            raw.get("study_plan_listings_complete") is False
        )
        generic_incomplete = raw.get("complete") is False and not gaps
        complete = not (
            relevant_gaps
            or unit_incomplete
            or listing_incomplete
            or (generic_incomplete and not relevant_failed_plan_ids)
        )
        return {
            "present": True,
            "raw": raw,
            "complete": bool(complete),
            "gaps": relevant_gaps,
            "failed_unit_listing_campuses": failed_unit_campuses,
            "failed_listing_combos": failed_listing_combos,
            "failed_listing_units": failed_listing_units,
            "failed_plan_keys": failed_plan_keys,
            "failed_plan_ids": failed_plan_ids,
            "incomplete_units": incomplete_units,
            "unit_campuses_complete": raw.get("unit_campuses_complete"),
            "study_plan_listings_complete": raw.get("study_plan_listings_complete"),
            "plan_draws_complete": raw.get("plan_draws_complete"),
        }

    def _unit_campuses_incomplete(self, unit: str) -> bool:
        if not self._catalog.get("present"):
            return False
        if self._catalog.get("failed_unit_listing_campuses"):
            return True
        if self._catalog.get("unit_campuses_complete") is False:
            return True
        return False

    def _plan_campuses_incomplete(self, unit: str, external_id: str) -> bool:
        if not self._catalog.get("present"):
            return False
        if not self._plan_draw_fetched(unit, external_id):
            return True
        combos = self._catalog.get("failed_listing_combos") or set()
        if any(failed_unit == unit for _, failed_unit in combos):
            return True
        if unit in (self._catalog.get("failed_listing_units") or set()):
            return True
        if self._catalog.get("study_plan_listings_complete") is False and (
            combos or self._catalog.get("failed_listing_units")
        ):
            return True
        return False

    def _plan_draw_fetched(self, unit: str, external_id: str) -> bool:
        if not self._catalog.get("present"):
            return True
        if (unit, external_id) in (self._catalog.get("failed_plan_keys") or set()):
            return False
        if external_id in (self._catalog.get("failed_plan_ids") or set()):
            return False
        return True

    def _get_inactive(
        self,
        path: str,
        extra: dict[str, Any] | None = None,
        *,
        allow_missing: bool = False,
    ) -> list[dict[str, Any]]:
        params = {"includeInactive": "true"}
        if extra:
            params.update(extra)
        try:
            return self.client.get_list(path, params)
        except ApiError as exc:
            if allow_missing and exc.status == 404:
                return []
            raise

    def _publish_flat(
        self,
        resource: str,
        path: str,
        desired: list[dict[str, Any]],
        *,
        key_fn,
        fields: dict[str, tuple[str, ...]],
        update_path,
        update_payload,
    ) -> CollectionDiff:
        existing = self._get_inactive(
            path,
            {"all": "true"} if path == f"{self._base_path}/campuses" else None,
        )
        diff = collection_diff(
            desired,
            existing,
            key_fn=key_fn,
            fields=fields,
            allow_delete=False,
        )
        stats = self.report.stats(resource)
        stats.inserted += len(diff.inserted)
        stats.restored += len(diff.restored)
        stats.updated += len(diff.updated)
        stats.unchanged += diff.unchanged

        if not self.dry_run:
            if diff.inserted or diff.restored:
                self._post_batches_isolated(
                    path, diff.inserted + diff.restored, resource=resource
                )
            for item in diff.updated:
                row = item["payload"]
                self._patch_one(
                    update_path(row), update_payload(row),
                    resource=resource, item=row,
                )
        return diff

    def _publish_campuses(self, campuses: list[dict[str, Any]]) -> None:
        # CampusCreate (Writes.ts) is {code, name} only: the snapshot's
        # embedded ``units`` list must never travel in the payload. The
        # unit-campus relation goes through its own replace PUT endpoint.
        desired: list[dict[str, Any]] = []
        for row in campuses:
            code = _plain_code(row, "code", "campus", "campusCode", "campus_code")
            if not code:
                continue
            desired.append(
                {
                    "code": code,
                    "name": normalize_text(pick(row, "name")) or code,
                }
            )
        self._publish_flat(
            "campuses",
            f"{self._base_path}/campuses",
            desired,
            key_fn=lambda row: campus_key(row, self.university),
            fields={"code": ("code",), "name": ("name",)},
            update_path=lambda row: f"{self._base_path}/campuses/{row['code']}",
            update_payload=lambda row: {"name": row["name"]},
        )

    @staticmethod
    def _modality_payload(row: dict[str, Any]) -> dict[str, Any]:
        code = normalize_text(pick(row, "code", "modality", "modalityCode"))
        name = normalize_text(pick(row, "name", "modalityName")) or code
        periods = int(pick(row, "periodsPerYear", "periods_per_year", "periods", default=0) or 0)
        return {"code": code, "name": name, "periodsPerYear": periods}

    @staticmethod
    def _modality_patch(row: dict[str, Any]) -> dict[str, Any]:
        return {"name": row["name"], "periodsPerYear": row["periodsPerYear"]}

    def _publish_modalities(self, modalities: list[dict[str, Any]]) -> None:
        modalities_path = f"{self._base_path}/modalities"
        desired: list[dict[str, Any]] = []
        for row in modalities:
            code = normalize_text(pick(row, "code", "modality", "modalityCode"))
            if not code:
                continue
            raw_periods = pick(
                row, "periodsPerYear", "periods_per_year", "periods"
            )
            try:
                periods = int(raw_periods) if raw_periods is not None else 0
            except (TypeError, ValueError):
                periods = 0
            if periods < 1:
                # ModalityCreate/Patch require periodsPerYear >= 1. Sending
                # 0 would fail the whole batch item-by-item; skip this
                # modality explicitly (counted in failed_writes) and let
                # the rest publish. The run stays incomplete, never silent.
                self._record_failed_write(
                    modalities_path, resource="modalities",
                    scope={"modality": code},
                    item={"code": code, "periodsPerYear": raw_periods},
                    reason=(
                        "invalid_modality_periods: periodsPerYear must be "
                        f">= 1 (got {raw_periods!r}); modality skipped"
                    ),
                    method="POST",
                )
                continue
            desired.append(self._modality_payload(row))
        self._publish_flat(
            "modalities",
            modalities_path,
            desired,
            key_fn=lambda row: modality_key(row, self.university),
            fields={
                "name": ("name", "modalityName"),
                "periodsPerYear": ("periodsPerYear", "periods_per_year", "periods"),
            },
            update_path=lambda row: f"{self._base_path}/modalities/{row['code']}",
            update_payload=self._modality_patch,
        )

    def _publish_academic_units(self, relations: list[dict[str, Any]]) -> None:
        units: dict[str, str] = {}
        for relation in relations:
            code = normalize_text(relation["unit"])
            units[code] = normalize_text(
                relation.get("unitName") or relation.get("unit_name")
            ) or code
        desired = [
            {"code": code, "name": name} for code, name in sorted(units.items())
        ]
        units_path = f"{self._base_path}/academicunits"
        existing = self._get_inactive(units_path, {"include": "campuses"})
        self._unit_campuses = {
            _plain_code(row, "code", "unit", "unitCode", "unit_code"): row.get("campuses") or []
            for row in existing
        }
        diff = collection_diff(
            desired,
            existing,
            key_fn=lambda row: unit_key(row, self.university),
            fields={"code": ("code",), "name": ("name",)},
            allow_delete=False,
        )
        stats = self.report.stats("academicUnits")
        stats.inserted += len(diff.inserted)
        stats.restored += len(diff.restored)
        stats.updated += len(diff.updated)
        stats.unchanged += diff.unchanged
        if not self.dry_run:
            if diff.inserted or diff.restored:
                _, failed = self._post_batches_isolated(
                    units_path,
                    diff.inserted + diff.restored,
                    resource="academicUnits",
                )
                self._failed_units.update(
                    normalize_text(row.get("code", "")) for row in failed
                )
            for item in diff.updated:
                row = item["payload"]
                if not self._patch_one(
                    f"{units_path}/{row['code']}", {"name": row["name"]},
                    resource="academicUnits", item=row,
                ):
                    self._failed_units.add(normalize_text(row["code"]))

    def _publish_courses(self, courses: list[dict[str, Any]]) -> None:
        courses_path = f"{self._base_path}/courses"
        existing = self._get_inactive(courses_path)
        diff = collection_diff(
            courses,
            existing,
            key_fn=lambda row: course_key(row, self.university),
            fields={"code": ("code",), "name": ("name",)},
            allow_delete=False,
        )
        stats = self.report.stats("courses")
        stats.inserted += len(diff.inserted)
        stats.restored += len(diff.restored)
        stats.updated += len(diff.updated)
        stats.unchanged += diff.unchanged
        if not self.dry_run:
            if diff.inserted or diff.restored:
                _, failed = self._post_batches_isolated(
                    courses_path, diff.inserted + diff.restored, resource="courses"
                )
                self._failed_course_codes.update(
                    normalize_text(row.get("code", "")) for row in failed
                )
            if diff.updated:
                payloads = [
                    {
                        "code": item["payload"]["code"],
                        "name": item["payload"]["name"],
                        "defaultCredits": item["payload"]["defaultCredits"],
                        "defaultWeeklyHours": item["payload"]["defaultWeeklyHours"],
                    }
                    for item in diff.updated
                ]
                try:
                    if hasattr(self.client, "patch_batches"):
                        self.client.patch_batches(courses_path, payloads)
                    else:
                        for payload in payloads:
                            self.client.patch(courses_path, payload)
                except ApiError:
                    for payload in payloads:
                        if not self._patch_one(
                            courses_path, payload, resource="courses", item=payload
                        ):
                            self._failed_course_codes.add(
                                normalize_text(payload.get("code", ""))
                            )
                except Exception as exc:  # noqa: BLE001 - isolate course updates
                    self._record_failed_write(
                        courses_path, resource="courses", item=payloads, error=exc,
                        method="PATCH",
                    )
        self.report.pending_course_removals = sorted(
            _plain_code(row, "code", "course", "courseCode", "course_code")
            for row in diff.not_seen
        )

    def _publish_unit_campuses(self, relations: list[dict[str, Any]]) -> None:
        by_unit: dict[str, set[str]] = {}
        for relation in relations:
            by_unit.setdefault(normalize_text(relation["unit"]), set()).add(
                normalize_text(relation["campus"])
            )
        stats = self.report.stats("unitCampuses")
        for unit, desired in sorted(by_unit.items()):
            path = f"{self._base_path}/academicunits/{unit}/campuses"
            scope = {"unit": unit}
            if unit in self._failed_units:
                self._record_failed_write(
                    path, resource="unitCampuses", scope=scope, item=unit,
                    reason="parent_failed: academic unit write failed",
                    method="PUT",
                )
                continue
            try:
                if unit in self._unit_campuses:
                    existing = self._unit_campuses[unit]
                else:
                    existing = self._get_inactive(path, allow_missing=True)
                current = {
                    _plain_code(row, "code", "campus", "campusCode", "campus_code")
                    for row in existing
                    if is_active(row)
                }
                self._replace_codes(
                    stats, path, desired, current,
                    union=self._unit_campuses_incomplete(unit),
                    scope=scope, resource="unitCampuses",
                )
            except Exception as exc:  # noqa: BLE001 - per-unit isolation
                self._record_failed_write(
                    path, resource="unitCampuses", scope=scope, item=unit,
                    error=exc, method="PUT",
                )

    def _catalog_deletes_allowed(
        self,
        path: str,
        removed: int,
        active: int,
        *,
        scope: Any = None,
        resource: str | None = None,
    ) -> bool:
        if removed <= 0 or self.force_deletes:
            return True
        ratio = (removed / active) if active > 0 else 1.0
        if (
            removed > MAX_DELETES_ABSOLUTE
            or (active >= 20 and ratio > MAX_DELETE_RATIO)
            or active == 0
        ):
            self._block_scope(
                scope or {"path": path},
                "catalog_delete_guardrail",
                resource=resource,
                deleteCount=removed,
                activeCount=active,
                limit={"absolute": MAX_DELETES_ABSOLUTE, "ratio": MAX_DELETE_RATIO},
            )
            return False
        return True

    def _replace_codes(
        self,
        stats: ResourceStats,
        path: str,
        desired: set[str],
        current: set[str],
        *,
        union: bool = False,
        scope: Any = None,
        resource: str | None = None,
    ) -> None:
        if not union and not self._catalog_deletes_allowed(
            path,
            len(current - desired),
            len(current),
            scope=scope,
            resource=resource,
        ):
            union = True
        effective = (desired | current) if union else desired
        if len(effective) > REPLACE_CODES_MAX:
            # CodesPut caps at 200 and its handler deactivates codes absent
            # from the payload, so chunked replace PUTs would deactivate
            # previous chunks. Refuse before sending: callers isolate this
            # scope/unit/plan and record the failure; nothing is mutated.
            msg = (
                f"{path} has {len(effective)} codes; the API CodesPut "
                f"accepts at most {REPLACE_CODES_MAX} codes per request"
            )
            raise ValueError(msg)
        added = desired - current
        removed = set() if union else (current - desired)
        stats.inserted += len(added)
        stats.deleted += len(removed)
        stats.unchanged += len(desired & current)
        if (added or removed) and not self.dry_run:
            self.client.put(path, sorted(effective))

    def _publish_study_plans(self, plans: list[dict[str, Any]]) -> None:
        by_unit: dict[str, list[dict[str, Any]]] = {}
        for plan in plans:
            by_unit.setdefault(normalize_text(plan["unit"]), []).append(plan)

        for unit, unit_plans in sorted(by_unit.items()):
            plans_path = f"{self._base_path}/academicunits/{unit}/studyplans"
            scope = {"unit": unit}
            if unit in self._failed_units:
                self._record_failed_write(
                    plans_path, resource="studyPlans", scope=scope, item=unit,
                    reason="parent_failed: academic unit write failed",
                    method="POST",
                )
                continue
            aggregate_relations = sum(
                len(plan.get("relations") or []) for plan in unit_plans
            )
            force_children_fetch = aggregate_relations > CATALOG_INCLUDE_RELATION_LIMIT
            if force_children_fetch:
                try:
                    existing_plans = self._get_inactive(
                        plans_path,
                        allow_missing=True,
                    )
                except Exception as exc:  # noqa: BLE001
                    self._record_failed_write(
                        plans_path, resource="studyPlans", scope=scope, item=unit,
                        error=exc, method="GET",
                    )
                    continue
            else:
                try:
                    existing_plans = self._get_inactive(
                        plans_path,
                        {"include": "children"},
                        allow_missing=True,
                    )
                except ApiError as exc:
                    if exc.status == 503:
                        # Large units can exceed the Worker response budget when
                        # children are aggregated. Retry the plan list alone and
                        # fetch each plan's children through the per-plan
                        # endpoints instead.
                        try:
                            existing_plans = self._get_inactive(
                                plans_path,
                                allow_missing=True,
                            )
                            force_children_fetch = True
                        except Exception as fallback_exc:  # noqa: BLE001
                            self._record_failed_write(
                                plans_path, resource="studyPlans", scope=scope,
                                item=unit, error=fallback_exc, method="GET",
                            )
                            continue
                    else:
                        self._record_failed_write(
                            plans_path, resource="studyPlans", scope=scope,
                            item=unit, error=exc, method="GET",
                        )
                        continue
                except Exception as exc:  # noqa: BLE001 - per-unit isolation
                    self._record_failed_write(
                        plans_path, resource="studyPlans", scope=scope, item=unit,
                        error=exc, method="GET",
                    )
                    continue
            existing_by_id = {
                external_plan_id(row): row for row in existing_plans
            }
            plan_diff = collection_diff(
                unit_plans,
                existing_plans,
                key_fn=lambda row, _unit=unit: (
                    self.university,
                    _unit,
                    external_plan_id(row),
                ),
                fields={
                    "name": ("name",),
                    "modality": ("modality", "modalityCode", "modality_code"),
                    "academicDegree": ("academicDegree", "academic_degree"),
                },
                allow_delete=False,
            )
            stats = self.report.stats("studyPlans")
            stats.inserted += len(plan_diff.inserted)
            stats.restored += len(plan_diff.restored)
            stats.updated += len(plan_diff.updated)
            stats.unchanged += plan_diff.unchanged
            failed_plan_ids: set[str] = set()
            # Modality is required to create a study plan (no server
            # default): rows without one are never sent and are recorded.
            creatable: list[dict[str, Any]] = []
            for row in plan_diff.inserted + plan_diff.restored:
                if not normalize_text(row.get("modality")):
                    plan_id = external_plan_id(row)
                    failed_plan_ids.add(plan_id)
                    self._record_failed_write(
                        plans_path, resource="studyPlans",
                        scope={**scope, "externalPlanId": plan_id}, item=row,
                        reason=(
                            "missing_modality: modality is required to "
                            "create a study plan"
                        ),
                        method="POST",
                    )
                else:
                    creatable.append(row)
            if not self.dry_run:
                if creatable:
                    _, failed = self._post_batches_isolated(
                        plans_path,
                        [self._plan_payload(row) for row in creatable],
                        resource="studyPlans", scope=scope,
                    )
                    failed_plan_ids.update(external_plan_id(row) for row in failed)
                for item in plan_diff.updated:
                    row = item["payload"]
                    plan_id = external_plan_id(row)
                    if not self._patch_one(
                        f"{plans_path}/{plan_id}",
                        self._plan_patch(row),
                        resource="studyPlans", scope=scope, item=row,
                    ):
                        failed_plan_ids.add(plan_id)

            for plan in unit_plans:
                external_id = external_plan_id(plan)
                if external_id in failed_plan_ids:
                    self._record_failed_write(
                        f"{plans_path}/{external_id}",
                        resource="studyPlanChildren",
                        scope={**scope, "externalPlanId": external_id},
                        item=external_id,
                        reason="parent_failed: study plan write failed",
                        method="PUT",
                    )
                    continue
                try:
                    existing_plan = existing_by_id.get(external_id)
                    if force_children_fetch and existing_plan is not None:
                        existing_plan = {}
                    self._publish_plan_children(
                        plan,
                        plans_path,
                        external_id,
                        existing_plan,
                    )
                except Exception as exc:  # noqa: BLE001 - per-plan isolation
                    self._record_failed_write(
                        f"{plans_path}/{external_id}",
                        resource="studyPlanChildren",
                        scope={**scope, "externalPlanId": external_id},
                        item=external_id, error=exc, method="PUT",
                    )

    def _publish_plan_children(
        self,
        plan: dict[str, Any],
        plans_path: str,
        external_id: str,
        existing_plan: dict[str, Any] | None = None,
    ) -> None:
        plan_path = f"{plans_path}/{external_id}"
        nested = existing_plan or {}
        unit = normalize_text(plan.get("unit", ""))
        scope = {"unit": unit, "externalPlanId": external_id}
        draw_fetched = self._plan_draw_fetched(unit, external_id)

        campus_path = f"{plan_path}/campuses"
        try:
            if existing_plan is None:
                existing_campuses = []
            elif "campuses" in nested:
                existing_campuses = nested["campuses"]
            else:
                existing_campuses = self._get_inactive(campus_path, allow_missing=True)
            current_campuses = {
                _plain_code(row, "code", "campus", "campusCode", "campus_code")
                for row in existing_campuses
                if is_active(row)
            }
            self._replace_codes(
                self.report.stats("studyPlanCampuses"),
                campus_path,
                set(plan["campuses"]),
                current_campuses,
                union=self._plan_campuses_incomplete(unit, external_id),
                scope=scope, resource="studyPlanCampuses",
            )
        except Exception as exc:  # noqa: BLE001 - campuses are siblings of levels
            self._record_failed_write(
                campus_path, resource="studyPlanCampuses", scope=scope,
                item=external_id, error=exc, method="PUT",
            )

        if not draw_fetched:
            # Plan content (levels/courses/relations) is only replaced when
            # the plan draw was fetched; campuses above used a union PUT.
            self._block_scope(scope, "plan_draw_not_fetched", resource="studyPlans")
            return

        levels_path = f"{plan_path}/levels"
        if existing_plan is None:
            existing_levels = []
        elif "levels" in nested:
            existing_levels = nested["levels"]
        else:
            existing_levels = self._get_inactive(levels_path, allow_missing=True)
        existing_levels_by_number = {
            int(pick(row, "levelNumber", "level_number", "number")): row
            for row in existing_levels
        }
        level_diff = collection_diff(
            plan["levels"],
            existing_levels,
            key_fn=lambda row: int(
                pick(row, "levelNumber", "level_number", "number")
            ),
            fields={"label": ("levelLabel", "level_label", "label")},
            allow_delete=False,
        )
        level_stats = self.report.stats("studyPlanLevels")
        level_stats.inserted += len(level_diff.inserted)
        level_stats.restored += len(level_diff.restored)
        level_stats.updated += len(level_diff.updated)
        level_stats.unchanged += level_diff.unchanged
        failed_level_numbers: set[int] = set()
        if not self.dry_run:
            if level_diff.inserted or level_diff.restored:
                _, failed = self._post_batches_isolated(
                    levels_path,
                    [
                        {
                            "levelNumber": row["number"],
                            "levelLabel": row["label"],
                        }
                        for row in level_diff.inserted + level_diff.restored
                    ],
                    resource="studyPlanLevels", scope=scope,
                )
                failed_level_numbers.update(int(row["levelNumber"]) for row in failed)
            for item in level_diff.updated:
                row = item["payload"]
                if not self._patch_one(
                    f"{levels_path}/{row['number']}",
                    {"levelLabel": row["label"]},
                    resource="studyPlanLevels", scope=scope, item=row,
                ):
                    failed_level_numbers.add(int(row["number"]))

        for level in plan["levels"]:
            number = int(level["number"])
            courses_path = f"{levels_path}/{number}/courses"
            if number in failed_level_numbers:
                self._record_failed_write(
                    courses_path, resource="studyPlanLevelCourses", scope=scope,
                    item=number, reason="parent_failed: level write failed",
                    method="PUT",
                )
                continue
            level_course_codes = {
                normalize_text(course["code"]) for course in level["courses"]
            }
            if level_course_codes & self._failed_course_codes:
                self._record_failed_write(
                    courses_path, resource="studyPlanLevelCourses", scope=scope,
                    item=sorted(level_course_codes & self._failed_course_codes),
                    reason="parent_failed: course write failed", method="PUT",
                )
                continue
            try:
                nested_level = existing_levels_by_number.get(number)
                if existing_plan is None:
                    existing_courses = []
                elif nested_level is not None and "courses" in nested_level:
                    existing_courses = nested_level["courses"]
                else:
                    existing_courses = self._get_inactive(courses_path, allow_missing=True)
            except Exception as exc:  # noqa: BLE001 - per-level isolation
                self._record_failed_write(
                    courses_path, resource="studyPlanLevelCourses", scope=scope,
                    item=number, error=exc, method="GET",
                )
                continue
            try:
                self._replace_collection(
                self.report.stats("studyPlanLevelCourses"),
                courses_path,
                [
                    {
                        "courseCode": course["code"],
                        "credits": course["credits"],
                        "weeklyHours": course["weeklyHours"],
                        "sortOrder": course["sortOrder"],
                    }
                    for course in level["courses"]
                ],
                existing_courses,
                key_fn=lambda row: normalize_text(
                    pick(row, "courseCode", "course_code", "course", "code")
                ),
                    value_fn=lambda row: (
                        int(pick(row, "credits", default=0)),
                        int(pick(row, "weeklyHours", "weekly_hours", default=0)),
                        int(pick(row, "sortOrder", "sort_order", default=0)),
                    ),
                    scope=scope, resource="studyPlanLevelCourses",
                )
            except Exception as exc:  # noqa: BLE001 - per-level isolation
                self._record_failed_write(
                    courses_path, resource="studyPlanLevelCourses", scope=scope,
                    item=number, error=exc, method="PUT",
                )

        relations_path = f"{plan_path}/relations"
        relation_course_codes = {
            normalize_text(rel["from"]) for rel in plan["relations"]
        } | {normalize_text(rel["to"]) for rel in plan["relations"]}
        if relation_course_codes & self._failed_course_codes:
            self._record_failed_write(
                relations_path, resource="courseRelations", scope=scope,
                item=sorted(relation_course_codes & self._failed_course_codes),
                reason="parent_failed: course write failed", method="PUT",
            )
            return
        try:
            if existing_plan is None:
                existing_relations = []
            elif "relations" in nested:
                existing_relations = nested["relations"]
            else:
                existing_relations = self._get_inactive(relations_path, allow_missing=True)
        except Exception as exc:  # noqa: BLE001 - plan isolation
            self._record_failed_write(
                relations_path, resource="courseRelations", scope=scope,
                item=external_id, error=exc, method="GET",
            )
            return
        try:
            self._replace_collection(
            self.report.stats("courseRelations"),
            relations_path,
            [
                {
                    "fromCourseCode": relation["from"],
                    "toCourseCode": relation["to"],
                    "relationType": relation["type"],
                }
                for relation in plan["relations"]
            ],
            existing_relations,
            key_fn=lambda row: (
                normalize_text(
                    pick(row, "fromCourseCode", "from_course_code", "from")
                ),
                normalize_text(pick(row, "toCourseCode", "to_course_code", "to")),
                normalize_text(
                    pick(row, "relationType", "relation_type", "type")
                ),
            ),
                value_fn=lambda _row: (),
                scope=scope, resource="courseRelations",
            )
        except Exception as exc:  # noqa: BLE001 - plan isolation
            self._record_failed_write(
                relations_path, resource="courseRelations", scope=scope,
                item=external_id, error=exc, method="PUT",
            )

    def _replace_collection(
        self,
        stats: ResourceStats,
        path: str,
        desired: list[dict[str, Any]],
        existing: list[dict[str, Any]],
        *,
        key_fn,
        value_fn,
        scope: Any = None,
        resource: str | None = None,
    ) -> None:
        if len(desired) > REPLACE_COLLECTION_MAX:
            msg = (
                f"{path} has {len(desired)} items; the API replaces nested "
                "collections in a single request with a maximum of "
                f"{REPLACE_COLLECTION_MAX} (LevelCoursesPut/RelationsPut)"
            )
            raise ValueError(msg)
        desired_by_key = {key_fn(row): row for row in desired}
        existing_by_key = {
            key_fn(row): row for row in existing if is_active(row)
        }
        added = set(desired_by_key) - set(existing_by_key)
        removed = set(existing_by_key) - set(desired_by_key)
        changed = {
            key
            for key in set(desired_by_key) & set(existing_by_key)
            if value_fn(desired_by_key[key]) != value_fn(existing_by_key[key])
        }
        delete_allowed = self._catalog_deletes_allowed(
            path,
            len(removed),
            len(existing_by_key),
            scope=scope,
            resource=resource,
        )
        if not delete_allowed:
            removed = set()
            desired = list(desired_by_key.values()) + [
                existing_by_key[key]
                for key in sorted(set(existing_by_key) - set(desired_by_key), key=str)
            ]
        if len(desired) > REPLACE_COLLECTION_MAX:
            # The union fallback above can push the replace payload past
            # the API cap even when the desired list alone fit.
            msg = (
                f"{path} has {len(desired)} items after union fallback; "
                "the API replaces nested collections in a single request "
                f"with a maximum of {REPLACE_COLLECTION_MAX}"
            )
            raise ValueError(msg)
        stats.inserted += len(added)
        stats.deleted += len(removed)
        stats.updated += len(changed)
        stats.unchanged += len(
            set(desired_by_key) & set(existing_by_key) - changed
        )
        if (added or removed or changed) and not self.dry_run:
            self.client.put(path, desired)

    @staticmethod
    def _plan_payload(plan: dict[str, Any]) -> dict[str, Any]:
        # Create payload: externalPlanId is a string and modality is
        # required (the caller refuses to build payloads without one).
        return {
            "externalPlanId": str(plan["externalPlanId"]).strip(),
            "name": plan["name"],
            "modality": plan.get("modality"),
            "academicDegree": plan["academicDegree"],
            "firstLevelNumber": plan["firstLevel"],
        }

    @staticmethod
    def _plan_patch(plan: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "name": plan["name"],
            "academicDegree": plan["academicDegree"],
            "firstLevelNumber": plan["firstLevel"],
        }
        if plan.get("modality"):
            payload["modality"] = plan["modality"]
        return payload

    def _publish_terms(self, terms: list[dict[str, Any]]) -> None:
        terms_path = f"{self._base_path}/terms"
        existing = self._get_inactive(terms_path)
        existing_by_key: dict[tuple[str, int, str, int], bool] = {}
        for row in existing:
            key = (
                self.university,
                int(pick(row, "year")),
                normalize_text(pick(row, "modality", "modalityCode")),
                int(pick(row, "period", "periodNumber")),
            )
            existing_by_key[key] = is_active(row)

        stats = self.report.stats("terms")
        to_create: list[dict[str, Any]] = []
        for term in terms:
            key = (
                self.university,
                int(term["year"]),
                normalize_text(term["modality"]),
                int(term["period"]),
            )
            if key not in existing_by_key:
                stats.inserted += 1
                to_create.append(self._term_payload(term))
            elif not existing_by_key[key]:
                stats.restored += 1
                to_create.append(self._term_payload(term))
            else:
                stats.unchanged += 1
        if to_create and not self.dry_run:
            self._post_batches_isolated(terms_path, to_create, resource="terms")

    @staticmethod
    def _term_payload(term: dict[str, Any]) -> dict[str, Any]:
        return {
            "year": term["year"],
            "modality": term["modality"],
            "period": term["period"],
        }

    def _fetch_professors(self) -> list[dict[str, Any]]:
        """List every catalog professor (incl. inactive), paginated."""
        rows: list[dict[str, Any]] = []
        limit = 500
        for page in range(100):
            batch = self.client.get_list(
                f"{self._base_path}/professors",
                {
                    "includeInactive": "true",
                    "limit": limit,
                    "offset": page * limit,
                },
            )
            rows.extend(batch)
            if len(batch) < limit:
                break
        return rows

    def _publish_professors(
        self,
        offerings: list[dict[str, Any]],
        existing_offerings: list[dict[str, Any]],
        *,
        pending_offerings: list[dict[str, Any]] | None = None,
    ) -> None:
        slug = self.university
        professors_path = f"{self._base_path}/professors"
        desired_names = sorted(
            {
                normalize_text(professor["fullName"])
                for offering in offerings
                for group in offering["groups"]
                for professor in group["professors"]
                if professor.get("fullName")
            }
        )
        desired_keys = {(slug, name) for name in desired_names}
        # Existing professors come from the catalog GET (paginated, incl.
        # inactive), NOT from existing offerings: after an interrupted run
        # professors may exist in the DB while no offering references them
        # yet, and re-POSTing them one by one is the slow path this avoids.
        # If the GET fails, fall back to deriving them from existing
        # offerings and record the degradation in failed_writes (never
        # silent): the run stays incomplete so the next run retries the GET.
        try:
            catalog_professors: list[dict[str, Any]] | None = self._fetch_professors()
        except ApiError as exc:
            self._record_failed_write(
                professors_path, resource="professors", item=None, error=exc,
                reason=(
                    "professor_catalog_fallback: GET professors failed; "
                    "deriving existing professors from existing offerings"
                ),
                method="GET",
            )
            catalog_professors = None
        if catalog_professors is not None:
            known_keys = {
                professor_key(professor, slug)
                for professor in catalog_professors
                if professor_key(professor)
            }
            active_keys = {
                professor_key(professor, slug)
                for professor in catalog_professors
                if professor_key(professor) and is_active(professor)
            }
        else:
            known_keys = {
                professor_key(professor, slug)
                for offering in existing_offerings
                for group in offering.get("groups") or []
                for professor in group.get("professors") or []
                if professor_key(professor)
            }
            active_keys = {
                professor_key(professor, slug)
                for offering in existing_offerings
                if is_active(offering)
                for group in offering.get("groups") or []
                if is_active(group)
                for professor in group.get("professors") or []
                if professor_key(professor)
                and is_active(professor)
                and professor.get("linkActive") is not False
            }
        missing = [name for name in desired_names if (slug, name) not in known_keys]
        restored = [
            name
            for name in desired_names
            if (slug, name) in known_keys and (slug, name) not in active_keys
        ]

        stats = self.report.stats("professors")
        stats.inserted += len(missing)
        stats.restored += len(restored)
        stats.unchanged += len(desired_keys & active_keys)
        pending_source = pending_offerings if pending_offerings is not None else offerings
        pending_keys = {
            (slug, normalize_text(professor["fullName"]))
            for offering in pending_source
            for group in offering.get("groups") or []
            for professor in group.get("professors") or []
            if professor.get("fullName")
        }
        self.report.pending_professor_removals = sorted(
            key[1] for key in active_keys - pending_keys
        )
        to_create = missing + restored
        if not to_create or self.dry_run:
            return

        payload = [{"fullName": name} for name in to_create]
        try:
            self._call_post_batches(professors_path, payload, batch_size=200)
        except ApiError:
            for item in payload:
                try:
                    self.client.post(professors_path, item)
                except ApiError as inner:
                    if inner.status in {400, 409} and "ya existe" in inner.body.lower():
                        continue
                    self._record_failed_write(
                        professors_path, resource="professors", item=item,
                        error=inner, method="POST",
                    )
                except Exception as exc:  # noqa: BLE001 - isolate poison professor
                    self._record_failed_write(
                        professors_path, resource="professors", item=item,
                        error=exc, method="POST",
                    )

    # ------------------------------------------------------------------
    # Offering
    # ------------------------------------------------------------------
    def _fetch_offerings(self, years: list[int]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        limit = 500
        for year in years:
            for page in range(100):
                batch = self.client.get_list(
                    f"{self._base_path}/offerings",
                    {
                        "includeInactive": "true",
                        "include": "groups",
                        "year": year,
                        "limit": limit,
                        "offset": page * limit,
                    },
                )
                rows.extend(batch)
                if len(batch) < limit:
                    break
        return rows

    def _publish_offerings(
        self,
        offerings: list[dict[str, Any]],
        coverage: list[dict[str, Any]],
        years: list[int],
        snapshot: dict[str, Any] | None = None,
    ) -> None:
        coverage_by_scope = {
            coverage_key(entry, self.university): coverage_is_complete(entry)
            for entry in coverage
        }
        gaps = [entry for entry in coverage if not coverage_is_complete(entry)]
        self.report.coverage_gaps = gaps
        if gaps:
            self.report.incomplete_scopes = [
                {**_scope_dict(entry, self.university), "reason": "incomplete_coverage"}
                for entry in gaps
            ]
        dirty_scopes = (
            _extract_offering_diagnostics(snapshot, coverage, self.university)
            if snapshot
            else {}
        )
        if dirty_scopes and not self.report.offering_diagnostics:
            self.report.offering_diagnostics = {
                "|".join(str(part) for part in scope): counts
                for scope, counts in dirty_scopes.items()
            }

        # Partition desired offerings by (university, campus, unit, term)
        # coverage. Explicitly incomplete scopes are skipped entirely.
        # Unknown scopes (no coverage entry) get non-delete writes only.
        # Dirty complete scopes (row diagnostics) also get non-delete
        # writes only.
        active_offerings: list[dict[str, Any]] = []
        skipped_scope_keys: set[ScopeKey] = set()
        for row in offerings:
            scope = offering_term_key(row, self.university)
            if scope in coverage_by_scope and not coverage_by_scope[scope]:
                skipped_scope_keys.add(scope)
                self._block_scope(scope, "incomplete_coverage")
                continue
            active_offerings.append(row)
        for scope in skipped_scope_keys:
            entry = {**_scope_dict(scope, self.university), "reason": "incomplete_coverage"}
            if entry not in self.report.skipped_scopes:
                self.report.skipped_scopes.append(entry)

        existing = self._fetch_offerings(years)
        offering_diff = collection_diff(
            active_offerings,
            existing,
            key_fn=lambda row: offering_key(row, self.university),
            fields={
                "credits": ("credits", "creditsSnapshot", "credits_snapshot"),
                "weeklyHours": (
                    "weeklyHours",
                    "weeklyHoursSnapshot",
                    "weekly_hours_snapshot",
                    "weekly_hours",
                ),
                "courseType": ("courseType", "course_type"),
            },
            allow_delete=True,
        )

        desired_by_key = {
            offering_key(row, self.university): row for row in active_offerings
        }
        existing_by_key = {
            offering_key(row, self.university): row for row in existing
        }

        def scope_of_key(key: tuple[Any, ...]) -> ScopeKey:
            return _scope_of_offering_key(key)

        # Per-scope delete counts: offering deletes + nested deletes.
        deletes_by_scope: dict[ScopeKey, int] = {}
        for row in offering_diff.deleted:
            scope = offering_term_key(row, self.university)
            deletes_by_scope[scope] = deletes_by_scope.get(scope, 0) + 1
        for key, desired in desired_by_key.items():
            current = existing_by_key.get(key)
            if current is None or not is_active(current):
                continue
            plan = nested_diff(desired, current)
            if plan.delete_count:
                scope = scope_of_key(key)
                deletes_by_scope[scope] = deletes_by_scope.get(scope, 0) + plan.delete_count

        active_by_scope: dict[ScopeKey, int] = {}
        for row in existing:
            scope = offering_term_key(row, self.university)
            active_by_scope[scope] = active_by_scope.get(scope, 0) + active_counts([row])

        # Decide delete authorization per scope.
        authorized_scopes: set[ScopeKey] = set()
        touched_scopes = set(deletes_by_scope)
        touched_scopes.update(
            offering_term_key(row, self.university) for row in active_offerings
        )
        touched_scopes.update(
            offering_term_key(row, self.university) for row in existing if is_active(row)
        )
        for scope in sorted(touched_scopes):
            if scope in skipped_scope_keys:
                continue
            if scope not in coverage_by_scope:
                # Unknown scope: never delete; non-delete writes still apply.
                self._block_scope(
                    scope, "unknown_coverage",
                    deleteCount=deletes_by_scope.get(scope, 0),
                )
                continue
            if not coverage_by_scope[scope]:
                self._block_scope(scope, "incomplete_coverage")
                continue
            is_dirty = scope in dirty_scopes
            if is_dirty and not self.force_deletes:
                self._block_scope(
                    scope, "row_diagnostics",
                    deleteCount=deletes_by_scope.get(scope, 0),
                    diagnostics=dirty_scopes.get(scope, {}),
                )
                continue
            delete_count = deletes_by_scope.get(scope, 0)
            active_total = active_by_scope.get(scope, 0)
            ratio = (delete_count / active_total) if active_total else 0.0
            if not self.force_deletes and delete_count and (
                delete_count > MAX_DELETES_ABSOLUTE
                or (active_total >= 20 and ratio > MAX_DELETE_RATIO)
                or active_total == 0
            ):
                self._block_scope(
                    scope, "delete_guardrail",
                    deleteCount=delete_count,
                    activeCount=active_total,
                    limit={"absolute": MAX_DELETES_ABSOLUTE, "ratio": MAX_DELETE_RATIO},
                )
                continue
            authorized_scopes.add(scope)
        # Scopes present only in existing/deleted rows for a dirty scope
        # were handled above via touched_scopes.

        deletable = [
            row for row in offering_diff.deleted
            if offering_term_key(row, self.university) in authorized_scopes
        ]
        for row in offering_diff.deleted:
            scope = offering_term_key(row, self.university)
            if scope not in authorized_scopes and scope not in skipped_scope_keys:
                # _block_scope already recorded dirty/unknown/guardrail;
                # incomplete scopes are recorded as skipped above.
                if scope in coverage_by_scope and not coverage_by_scope[scope]:
                    self._block_scope(scope, "incomplete_coverage")
        if gaps:
            for entry in gaps:
                self._block_scope(
                    coverage_key(entry, self.university), "incomplete_coverage"
                )

        stats = self.report.stats("offerings")
        stats.inserted += len(offering_diff.inserted)
        stats.restored += len(offering_diff.restored)
        stats.updated += len(offering_diff.updated)
        stats.deleted += len(deletable)
        stats.unchanged += offering_diff.unchanged

        self._publish_professors(
            active_offerings, existing, pending_offerings=offerings
        )

        if self.dry_run:
            self._record_nested_stats(
                desired_by_key, existing_by_key,
                authorized_scopes=authorized_scopes,
            )
            return

        current_by_key = dict(existing_by_key)
        failed_offering_keys: set[Any] = set()
        if offering_diff.inserted or offering_diff.restored:
            inserted_payloads = [
                self._offering_payload(row, include_groups=True)
                for row in offering_diff.inserted
            ]
            restored_payloads = []
            for row in offering_diff.restored:
                key = offering_key(row, self.university)
                current = existing_by_key.get(key)
                has_active_groups = bool(
                    current
                    and any(is_active(group) for group in current.get("groups") or [])
                )
                restored_payloads.append(
                    self._offering_payload(
                        row,
                        include_groups=not has_active_groups,
                    )
                )
            payloads = inserted_payloads + restored_payloads
            failed_offering_keys.update(
                self._post_offerings_batch(payloads, current_by_key)
            )
        for item in offering_diff.updated:
            desired_row = item["payload"]
            key = offering_key(desired_row, self.university)
            path = f"{self._base_path}/offerings/{item['id']}"
            if not self._patch_one(
                path, self._offering_update_payload(desired_row),
                resource="offerings", scope=_scope_dict(scope_of_key(key), self.university), item=desired_row,
            ):
                failed_offering_keys.add(key)
        for row in deletable:
            self._delete_one(
                f"{self._base_path}/offerings/{row['id']}", resource="offerings",
                scope=_scope_dict(offering_term_key(row, self.university), self.university), item=row,
            )

        self._apply_offering_children(
            desired_by_key,
            current_by_key,
            authorized_scopes=authorized_scopes,
            failed_offering_keys=failed_offering_keys,
        )

    def _post_offerings_batch(
        self,
        payloads: list[dict[str, Any]],
        current_by_key: dict[Any, dict[str, Any]],
    ) -> set[Any]:
        """POST offering creates with batch isolation + response validation.

        On a batch ApiError the chunk is retried item-by-item. Returned rows
        are validated (dict with ``id``); payloads without a valid row are
        recorded in ``failed_writes`` and their children are skipped by the
        caller. Returns the set of failed offering keys.
        """
        offerings_path = f"{self._base_path}/offerings"
        failed: set[Any] = set()
        payload_by_key: dict[Any, dict[str, Any]] = {}
        for payload in payloads:
            try:
                payload_by_key[offering_key(payload, self.university)] = payload
            except Exception:  # noqa: BLE001 - malformed payload
                self._record_failed_write(
                    offerings_path, resource="offerings", item=payload,
                    reason="invalid_response: malformed offering payload",
                    method="POST",
                )
        if not payload_by_key:
            return failed

        fresh_keys: set[Any] = set()

        def ingest(rows: Any) -> None:
            if isinstance(rows, dict):
                rows = [rows]
            if not isinstance(rows, list):
                for payload in payload_by_key.values():
                    failed.add(offering_key(payload, self.university))
                    self._record_failed_write(
                        offerings_path, resource="offerings", item=payload,
                        reason="invalid_response: unexpected batch response",
                        method="POST",
                    )
                return
            for row in rows:
                if not isinstance(row, dict) or row.get("id") is None:
                    self._record_failed_write(
                        offerings_path, resource="offerings", item=row,
                        reason="invalid_response: offering row without id",
                        method="POST",
                    )
                    continue
                try:
                    key = offering_key(row, self.university)
                    current_by_key[key] = row
                    fresh_keys.add(key)
                except Exception as exc:  # noqa: BLE001
                    self._record_failed_write(
                        offerings_path, resource="offerings", item=row,
                        error=exc, method="POST",
                    )

        payload_items = list(payload_by_key.items())
        for start in range(0, len(payload_items), NESTED_BATCH_SIZE):
            chunk = payload_items[start : start + NESTED_BATCH_SIZE]
            chunk_payloads = [payload for _key, payload in chunk]
            try:
                responses = self._call_post_batches(
                    offerings_path,
                    chunk_payloads,
                    batch_size=NESTED_BATCH_SIZE,
                )
            except Exception:  # noqa: BLE001 - isolate this chunk only
                for key, payload in chunk:
                    try:
                        response = self.client.post(offerings_path, payload)
                    except Exception as exc:  # noqa: BLE001 - poison isolation
                        failed.add(key)
                        self._record_failed_write(
                            offerings_path, resource="offerings", item=payload,
                            error=exc, method="POST",
                        )
                        continue
                    ingest(response)
                continue
            if isinstance(responses, list) and len(responses) == 1:
                ingest(responses[0])
            else:
                ingest(responses)

        for key, payload in payload_by_key.items():
            if key not in fresh_keys:
                failed.add(key)
                self._record_failed_write(
                    offerings_path, resource="offerings", item=payload,
                    reason=(
                        f"invalid_response: POST {offerings_path} returned no valid "
                        f"row for {key}"
                    ),
                    method="POST",
                )
        return failed

    @staticmethod
    def _scope_payload(
        row: dict[str, Any], reason: str | None = None
    ) -> dict[str, Any]:
        if isinstance(row, (list, tuple)) and len(row) in (5, 6):
            payload = _scope_dict(row)
        else:
            scope = offering_term_key(row)  # type: ignore[arg-type]
            if len(scope) == 6:
                payload = {
                    "university": scope[0],
                    "campus": scope[1],
                    "unit": scope[2],
                    "term": {
                        "year": scope[3],
                        "modality": scope[4],
                        "period": scope[5],
                    },
                }
            else:
                payload = {
                    "campus": scope[0],
                    "unit": scope[1],
                    "term": {
                        "year": scope[2],
                        "modality": scope[3],
                        "period": scope[4],
                    },
                }
        if reason:
            payload["reason"] = reason
        return payload

    def _record_nested_stats(
        self,
        desired_by_key: dict[tuple[Any, ...], dict[str, Any]],
        existing_by_key: dict[tuple[Any, ...], dict[str, Any]],
        *,
        authorized_scopes: set[Any] | None = None,
    ) -> None:
        for key, desired in desired_by_key.items():
            current = existing_by_key.get(key)
            if current is None or not is_active(current):
                groups = self.report.stats("offeringGroups")
                professors = self.report.stats("offeringGroupProfessors")
                meetings = self.report.stats("offeringMeetings")
                groups.inserted += len(desired["groups"])
                professors.inserted += sum(
                    len(group["professors"]) for group in desired["groups"]
                )
                meetings.inserted += sum(
                    len(group["meetings"]) for group in desired["groups"]
                )
                continue
            scope = _scope_of_offering_key(key)
            suppress = authorized_scopes is not None and scope not in authorized_scopes
            self._record_nested_plan(
                nested_diff(desired, current), suppress_deletes=suppress
            )

    def _record_nested_plan(self, plan, *, suppress_deletes: bool = False) -> None:
        groups = self.report.stats("offeringGroups")
        groups.inserted += len(plan.group_inserts)
        groups.restored += len(plan.group_restores)
        groups.updated += len(plan.group_updates)
        if not suppress_deletes:
            groups.deleted += len(plan.group_deletes)
        professors = self.report.stats("offeringGroupProfessors")
        professors.inserted += sum(len(items) for items in plan.professor_adds.values())
        if not suppress_deletes:
            professors.deleted += sum(
                len(items) for items in plan.professor_removes.values()
            )
        meetings = self.report.stats("offeringMeetings")
        meetings.inserted += sum(len(items) for items in plan.meeting_adds.values())
        meetings.updated += sum(
            len(items) for items in plan.meeting_updates.values()
        )
        if not suppress_deletes:
            meetings.deleted += sum(
                len(items) for items in plan.meeting_removes.values()
            )

    def _apply_offering_children(
        self,
        desired_by_key: dict[tuple[Any, ...], dict[str, Any]],
        current_by_key: dict[tuple[Any, ...], dict[str, Any]],
        *,
        authorized_scopes: set[Any] | None = None,
        failed_offering_keys: set[Any] | None = None,
    ) -> None:
        failed_offering_keys = failed_offering_keys or set()
        for key, desired in desired_by_key.items():
            scope = _scope_of_offering_key(key)
            scope_payload = _scope_dict(scope, self.university)
            deletes_authorized = (
                authorized_scopes is None or scope in authorized_scopes
            )
            current = current_by_key.get(key)
            if (
                key in failed_offering_keys
                or current is None
                or not is_active(current)
                or current.get("id") is None
            ):
                if desired.get("groups"):
                    self._record_failed_write(
                        f"{self._base_path}/offerings/{key}/groups",
                        resource="offeringGroups", scope=scope_payload,
                        item=str(key),
                        reason="parent_failed: offering not active/available",
                        method="POST",
                    )
                continue
            offering_id = current.get("id")
            plan = nested_diff(desired, current)
            self._record_nested_plan(plan, suppress_deletes=not deletes_authorized)
            groups_path = f"{self._base_path}/offerings/{offering_id}/groups"
            desired_groups = {
                group_key(group): group for group in desired["groups"]
            }

            created_codes: set[Any] = set()
            failed_group_codes: set[Any] = set()
            creates: list[dict[str, Any]] = []
            create_codes: list[Any] = []
            for group_payload in plan.group_inserts + plan.group_restores:
                code = group_payload["groupNumber"]
                group = desired_groups.get(code, {})
                creates.append(
                    {
                        "groupNumber": canonical_group_code(code),
                        "groupType": group_payload["type"],
                        "capacity": group_payload["capacity"],
                        "professors": [
                            {"fullName": professor["fullName"]}
                            for professor in group.get("professors", [])
                        ],
                        "meetings": [
                            meeting_payload(meeting)
                            for meeting in group.get("meetings", [])
                        ],
                    }
                )
                create_codes.append(code)
            if creates:
                _, failed_creates = self._post_batches_isolated(
                    groups_path, creates, batch_size=NESTED_BATCH_SIZE,
                    resource="offeringGroups", scope=scope_payload,
                )
                failed_payload_numbers = {
                    canonical_group_code(row.get("groupNumber"))
                    for row in failed_creates
                }
                for code in create_codes:
                    if canonical_group_code(code) in failed_payload_numbers:
                        failed_group_codes.add(code)
                    else:
                        created_codes.add(code)

            for update in plan.group_updates:
                code = update["groupNumber"]
                if not self._patch_one(
                    f"{groups_path}/{code}",
                    {
                        "groupType": update["payload"]["type"],
                        "capacity": update["payload"]["capacity"],
                    },
                    resource="offeringGroups", scope=scope_payload, item=code,
                ):
                    failed_group_codes.add(code)
            if deletes_authorized:
                for delete in plan.group_deletes:
                    code = delete["groupNumber"]
                    self._delete_one(
                        f"{groups_path}/{code}", resource="offeringGroups",
                        scope=scope_payload, item=code,
                    )

            for code, items in plan.professor_adds.items():
                if items and code not in created_codes and code not in failed_group_codes:
                    self._post_batches_isolated(
                        f"{groups_path}/{code}/professors", items,
                        batch_size=NESTED_BATCH_SIZE,
                        resource="offeringGroupProfessors", scope=scope_payload,
                    )
            if deletes_authorized:
                for code, items in plan.professor_removes.items():
                    if not (items and code not in created_codes and code not in failed_group_codes):
                        continue
                    path = f"{groups_path}/{code}/professors"
                    try:
                        self.client.delete_batches(path, items)
                    except Exception:
                        for item in items:
                            if not self._delete_one(
                                path, item,
                                resource="offeringGroupProfessors",
                                scope=scope_payload, item=item,
                            ):
                                pass

            meeting_codes = sorted(
                set(plan.meeting_adds)
                | set(plan.meeting_updates)
                | set(plan.meeting_removes),
                key=lambda value: str(value),
            )
            for code in meeting_codes:
                if code in created_codes or code in failed_group_codes:
                    continue
                meetings_path = f"{groups_path}/{code}/meetings"
                group = desired_groups.get(code, {})
                if deletes_authorized:
                    if (
                        plan.meeting_adds.get(code)
                        or plan.meeting_updates.get(code)
                        or plan.meeting_removes.get(code)
                    ):
                        desired_meetings = [
                            meeting_payload(meeting)
                            for meeting in group.get("meetings", [])
                        ]
                        if len(desired_meetings) <= MEETINGS_BATCH_MAX:
                            try:
                                self.client.put(meetings_path, desired_meetings)
                            except Exception as exc:  # noqa: BLE001 - per-group isolation
                                self._record_failed_write(
                                    meetings_path, resource="offeringMeetings",
                                    scope=scope_payload, item=code, error=exc,
                                    method="PUT",
                                )
                        else:
                            # The meetings handler caps each request at
                            # MEETINGS_BATCH_MAX, and a chunked replace-PUT
                            # would deactivate previous chunks. Converge
                            # additively instead (net replace semantics):
                            # upsert every desired meeting in <=200 POST
                            # chunks, then explicitly delete the removals
                            # (delete_batches also chunks at <=200).
                            self._post_batches_isolated(
                                meetings_path, desired_meetings,
                                batch_size=MEETINGS_BATCH_MAX,
                                resource="offeringMeetings", scope=scope_payload,
                            )
                            removes = plan.meeting_removes.get(code) or []
                            if removes:
                                try:
                                    self.client.delete_batches(meetings_path, removes)
                                except Exception:  # noqa: BLE001 - per-item isolation
                                    for item in removes:
                                        self._delete_one(
                                            meetings_path, item,
                                            resource="offeringMeetings",
                                            scope=scope_payload, item=item,
                                        )
                else:
                    # Deletes not authorized: add-only POST, never replace-PUT.
                    to_post: list[dict[str, Any]] = []
                    seen: set[tuple[int, str, str]] = set()
                    for meeting in (
                        list(plan.meeting_adds.get(code, []))
                        + list(plan.meeting_updates.get(code, []))
                    ):
                        marker = (
                            int(meeting.get("weekday", 0)),
                            str(meeting.get("startsAt", "")),
                            str(meeting.get("endsAt", "")),
                        )
                        if marker in seen:
                            continue
                        seen.add(marker)
                        to_post.append(meeting)
                    if to_post:
                        self._post_batches_isolated(
                            meetings_path, to_post,
                            batch_size=NESTED_BATCH_SIZE,
                            resource="offeringMeetings", scope=scope_payload,
                        )

    @staticmethod
    def _offering_payload(
        row: dict[str, Any],
        *,
        include_groups: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "course": row["course"],
            "campus": row["campus"],
            "unit": row["unit"],
            "year": row["term"]["year"],
            "modality": row["term"]["modality"],
            "period": row["term"]["period"],
            "credits": row["credits"],
            "weeklyHours": row["weeklyHours"],
            "courseType": row["courseType"],
        }
        if include_groups:
            payload["groups"] = [
                {
                    "groupNumber": group_key(group),
                    "groupType": group["type"],
                    "capacity": group.get("capacity", 0),
                    "professors": [
                        {"fullName": professor["fullName"]}
                        for professor in group.get("professors", [])
                    ],
                    "meetings": [
                        meeting_payload(meeting)
                        for meeting in group.get("meetings", [])
                    ],
                }
                for group in row.get("groups", [])
            ]
        return payload

    @staticmethod
    def _offering_update_payload(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "credits": row["credits"],
            "weeklyHours": row["weeklyHours"],
            "courseType": row["courseType"],
        }
