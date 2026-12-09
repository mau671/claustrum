"""Publish normalized reviews to ``POST /api/v1/reviews``."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Any

from reviews.paths import PROFESSORS_OUTPUT

from .client import (
    BATCH_SIZE,
    ProfessorAmbiguousApiError,
    ReviewsApiClient,
    ReviewsApiError,
    chunked,
)

_CREATED_KEYS = ("created", "createdReviews", "created_reviews", "inserted", "insertedReviews")
_RESTORED_KEYS = ("restored", "restoredReviews", "restored_reviews")
_SKIPPED_KEYS = ("skipped", "skippedReviews", "skipped_reviews", "unchanged", "duplicates")
_CREATED_ACTIONS = {"created", "inserted", "restored", "approved", "ok", "success", "active"}
_SKIPPED_ACTIONS = {"skipped", "unchanged", "duplicate", "ignored", "existing"}
_FAILED_ACTIONS = {"failed", "error", "rejected", "invalid"}


@dataclass
class PublishResult:
    published_reviews: int = 0
    created: int = 0
    skipped: int = 0
    failed: int = 0
    restored: int = 0
    batches: int = 0
    dry_run: bool = False
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "published_reviews": self.published_reviews,
            "created": self.created,
            "skipped": self.skipped,
            "failed": self.failed,
            "restored": self.restored,
            "batches": self.batches,
            "dry_run": self.dry_run,
        }


def load_professor_names() -> dict[int, str]:
    """Map professor ids to the matched DB full name, when available."""
    if not PROFESSORS_OUTPUT.exists():
        return {}
    try:
        rows = json.loads(PROFESSORS_OUTPUT.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(rows, list):
        return {}

    names: dict[int, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        professor_id = row.get("professor_id")
        full_name = row.get("db_full_name")
        if professor_id is None or not full_name:
            continue
        try:
            names[int(professor_id)] = str(full_name)
        except (TypeError, ValueError):
            continue
    return names


def _as_count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, (list, tuple, dict)):
        return len(value)
    return None


def _first_count(payload: dict[str, Any], keys: tuple[str, ...]) -> int | None:
    for key in keys:
        if key in payload:
            count = _as_count(payload[key])
            if count is not None:
                return count
    return None


def _item_action(item: Any) -> str | None:
    if not isinstance(item, dict):
        return None
    review = item.get("review")
    if isinstance(review, dict):
        if review.get("created") is True:
            return "created"
        if review.get("restored") is True:
            return "restored"
        if review.get("created") is False:
            return "skipped"
    action = str(item.get("status") or item.get("action") or item.get("result") or "").lower()
    return action or None


def _counts_from_items(items: list[Any]) -> tuple[int, int, int, int] | None:
    if not items:
        return None
    actions = [_item_action(item) for item in items]
    if not any(actions):
        return len(items), 0, 0, 0
    created = sum(1 for action in actions if action in _CREATED_ACTIONS - {"restored"})
    restored = sum(1 for action in actions if action == "restored")
    skipped = sum(1 for action in actions if action in _SKIPPED_ACTIONS)
    failed = sum(1 for action in actions if action in _FAILED_ACTIONS)
    known = created + restored + skipped + failed
    if known < len(items):
        created += len(items) - known
    return created, restored, skipped, failed


def extract_batch_counts(response: Any, batch_size: int) -> tuple[int, int, int, int]:
    """Return ``(created, restored, skipped, failed)`` for one accepted batch."""
    if isinstance(response, list):
        counts = _counts_from_items(response)
        if counts is not None:
            return counts
        return 0, 0, 0, 0

    if not isinstance(response, dict):
        return batch_size, 0, 0, 0

    for container_key in ("data", "result", "summary"):
        container = response.get(container_key)
        if isinstance(container, dict):
            nested = extract_batch_counts(container, batch_size)
            if nested != (0, 0, 0, 0):
                return nested

    created = _first_count(response, _CREATED_KEYS)
    restored = _first_count(response, _RESTORED_KEYS)
    skipped = _first_count(response, _SKIPPED_KEYS)

    if created is not None or restored is not None or skipped is not None:
        created_count = created or 0
        restored_count = restored or 0
        skipped_count = skipped or 0
        processed = created_count + restored_count + skipped_count
        if processed < batch_size:
            skipped_count += batch_size - processed
        return created_count, restored_count, skipped_count, 0

    total = _first_count(response, ("count", "total", "processed"))
    if total is not None:
        return total, 0, max(batch_size - total, 0), 0

    return batch_size, 0, 0, 0


def _candidate_name(candidate: dict[str, Any]) -> str:
    return str(
        candidate.get("fullName")
        or candidate.get("full_name")
        or candidate.get("name")
        or ""
    )


def _report_ambiguous(error: ProfessorAmbiguousApiError) -> None:
    print(
        "ProfessorAmbiguousError: the API could not resolve a professor by name.",
        file=sys.stderr,
    )
    if error.candidates:
        print("Candidates:", file=sys.stderr)
        for candidate in error.candidates:
            candidate_id = candidate.get("id", "?")
            print(f"  - id={candidate_id} fullName={_candidate_name(candidate)}", file=sys.stderr)
    else:
        print(error.body, file=sys.stderr)
    print(
        "Resolve the professor conflict and rerun with an explicit professorId. "
        "The run was aborted and the batch was not retried.",
        file=sys.stderr,
    )


def publish_reviews(
    payloads: list[dict[str, Any]],
    *,
    dry_run: bool = False,
    client: ReviewsApiClient | None = None,
) -> PublishResult:
    result = PublishResult(published_reviews=len(payloads), dry_run=dry_run)
    batches = list(chunked(payloads, BATCH_SIZE))
    result.batches = len(batches)

    if dry_run:
        print(f"Dry run: {len(payloads):,} review(s) in {len(batches):,} batch(es); no POST issued.")
        return result

    if not payloads:
        return result

    owns_client = client is None
    api = client or ReviewsApiClient()

    def send(batch: list[dict[str, Any]], label: str) -> None:
        try:
            response = api.post_batch(batch)
        except ProfessorAmbiguousApiError as error:
            _report_ambiguous(error)
            raise
        except ReviewsApiError as error:
            if len(batch) == 1:
                result.failed += 1
                message = f"batch {label} failed: {error}"
                result.errors.append(message)
                print(f"Review batch failed: {message}", file=sys.stderr)
                return
            mid = len(batch) // 2
            send(batch[:mid], f"{label}a")
            send(batch[mid:], f"{label}b")
            return

        created, restored, skipped, failed = extract_batch_counts(response, len(batch))
        # Reactivations are reported as created: the requested counters are
        # created/skipped/failed and restored rows are successful writes.
        result.created += created + restored
        result.restored += restored
        result.skipped += skipped
        result.failed += failed

    try:
        for index, batch in enumerate(batches, start=1):
            send(batch, f"{index}/{len(batches)}")
    finally:
        if owns_client:
            api.close()

    return result
