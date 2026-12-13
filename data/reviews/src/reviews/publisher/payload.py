"""Payload builders for the reviews publishing API.

The server computes the review ``content_hash``; the publisher never sends
``source``, ``sourceKey`` or ``importKey``. The only identity sent for a
professor is ``professorId`` (resolved by the existing matching pipeline) and,
optionally, ``professorName``.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from reviews.processing.comment_value import classify_comment_value

DEFAULT_TERM: dict[str, Any] | None = None


def iter_ready_reviews(pages: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Yield reviews that are ready and have at least one resolved course code."""
    for page in pages:
        for review in page.get("reviews") or []:
            if not isinstance(review, dict):
                continue
            if review.get("processing_status") != "ready":
                continue
            if not _course_codes(review):
                continue
            if classify_comment_value(review.get("comment")).tier == "no-aporte":
                continue
            yield review


def _course_codes(review: dict[str, Any]) -> list[str]:
    codes: list[str] = []
    for course in review.get("courses") or []:
        if not isinstance(course, dict):
            continue
        code = str(course.get("code") or "").strip()
        if code and code not in codes:
            codes.append(code)
    return codes


def _grade_received(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def build_review_payload(
    professor_id: int,
    review: dict[str, Any],
    *,
    professor_name: str | None = None,
    term: dict[str, Any] | None = DEFAULT_TERM,
) -> dict[str, Any] | None:
    """Build one API payload for a processed review, or ``None`` if unusable."""
    course_codes = _course_codes(review)
    if not course_codes:
        return None
    if classify_comment_value(review.get("comment")).tier == "no-aporte":
        return None

    created_at = review.get("created_at")
    if not created_at:
        return None

    payload: dict[str, Any] = {
        "professorId": int(professor_id),
        "courseCodes": course_codes,
        "term": term,
        "comment": review.get("comment") or "",
        "easeScore": review.get("ease_score"),
        "qualityScore": review.get("quality_score"),
        "clarityScore": review.get("clarity_score"),
        "fairnessScore": review.get("fairness_score"),
        "attendanceRequired": review.get("attendance_required"),
        "gradeReceived": _grade_received(review.get("grade_received")),
        "engagementLevel": review.get("engagement_level"),
        "tags": list(review.get("tags") or []),
        "createdAt": created_at,
    }
    if professor_name:
        payload["professorName"] = professor_name
    return payload


def build_review_payloads(
    professor_id: int,
    reviews: Iterable[dict[str, Any]],
    *,
    professor_name: str | None = None,
    term: dict[str, Any] | None = DEFAULT_TERM,
) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for review in reviews:
        payload = build_review_payload(
            professor_id,
            review,
            professor_name=professor_name,
            term=term,
        )
        if payload is not None:
            payloads.append(payload)
    return payloads
