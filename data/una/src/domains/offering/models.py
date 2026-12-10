"""Shared models for the offering download and extraction phases."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domains.registry import TermKey

SubjectStatus = str  # "saved" | "empty" | "error"
MismatchStatus = "subject_mismatch"


@dataclass(frozen=True)
class SubjectOutcome:
    term: TermKey
    term_code: str
    subject: str
    status: SubjectStatus
    total_count: int | None = None
    fetched: int = 0
    error: str | None = None

    @property
    def complete(self) -> bool:
        """A successful response is complete even when it has no sections."""
        return self.status in {"saved", "empty"}


@dataclass
class OfferingDownloadReport:
    year: int
    subjects: list[SubjectOutcome] = field(default_factory=list)
    crn_capacities: dict[tuple[str, str], int | None] = field(default_factory=dict)
    crn_detail_errors: int = 0

    def failed_subjects(self) -> list[SubjectOutcome]:
        return [outcome for outcome in self.subjects if not outcome.complete]

    def sections_for_term(self, term_code: str) -> int:
        return sum(
            outcome.fetched
            for outcome in self.subjects
            if outcome.term_code == term_code and outcome.complete
        )
