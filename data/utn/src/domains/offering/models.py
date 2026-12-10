"""Models for the UTN guide download phase."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GuiaCampusOutcome:
    campus: str
    status: str  # "saved" | "error"
    file: str | None = None
    md5: str | None = None
    rows: int = 0
    pages: int = 0

    @property
    def complete(self) -> bool:
        """A successfully downloaded guide file is complete for its campus."""
        return self.status == "saved"


@dataclass
class GuiaDownloadReport:
    year: int  # requested year (--year)
    guia_year: int | None = None
    guia_period: int | None = None
    outcomes: list[GuiaCampusOutcome] = field(default_factory=list)
    buffers: int = 0

    @property
    def matches_requested(self) -> bool:
        return self.guia_year is not None and self.guia_year == self.year

    def outcome_for(self, campus: str) -> GuiaCampusOutcome | None:
        for outcome in self.outcomes:
            if outcome.campus == campus:
                return outcome
        return None
