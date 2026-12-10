"""Shared models for the offering download and extraction phases."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domains.registry import TermKey

GuideStatus = str  # "downloaded" | "empty" | "error"


@dataclass(frozen=True)
class GuideOutcome:
    term: TermKey
    campus: str
    status: GuideStatus

    @property
    def complete(self) -> bool:
        """A downloaded PDF with at least one parsed ficha is complete.

        A successfully downloaded guide that parses to zero fichas is
        treated as an error by the processor (conservative: never delete
        on the strength of an unparseable PDF).
        """
        return self.status in {"downloaded", "empty"}


@dataclass
class OfferingDownloadReport:
    year: int
    guides: list[GuideOutcome] = field(default_factory=list)
    ciclos_detected: list[int] = field(default_factory=list)
