"""Shared models for the offering download and extraction phases."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domains.registry import TermKey

ScheduleStatus = str  # "saved" | "empty" | "error"


@dataclass(frozen=True)
class ScheduleOutcome:
    term: TermKey
    campus: str
    unit: str
    status: ScheduleStatus

    @property
    def complete(self) -> bool:
        """A successful response is complete even when the table is empty."""
        return self.status in {"saved", "empty"}


@dataclass
class OfferingDownloadReport:
    year: int
    course_offer_status: dict[str, ScheduleStatus] = field(default_factory=dict)
    schedules: list[ScheduleOutcome] = field(default_factory=list)

    def complete_keys(self) -> set[tuple[TermKey, str, str]]:
        return {
            (outcome.term, outcome.campus, outcome.unit)
            for outcome in self.schedules
            if outcome.complete
        }
