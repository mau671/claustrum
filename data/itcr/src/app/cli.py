"""Single-command ITCR extraction and publishing CLI."""

from __future__ import annotations

import typer

from src.publisher.client import ApiError
from src.publisher.publisher import PublishReport
from src.publisher.publisher import PublisherAbort
from src.workflows.pipeline import run

app = typer.Typer(
    pretty_exceptions_show_locals=False,
    add_completion=False,
    help="Extract ITCR data and publish it through the REST API.",
)


def _print_summary(report: PublishReport) -> None:
    typer.echo("")
    typer.echo("=== ITCR run summary ===")
    counts = report.registry_counts
    typer.echo(
        "Registry: "
        f"campuses={counts.get('campuses', 0)} "
        f"units={counts.get('units', 0)} "
        f"modalities={counts.get('modalities', 0)} "
        f"terms={counts.get('terms', 0)}"
    )
    if report.snapshot_sha256:
        typer.echo(
            f"Snapshot: {report.snapshot_sha256}"
            + (" (dry-run: not published)" if report.dry_run else "")
        )
    typer.echo("Resources (inserted / updated / deleted / restored):")
    for name in sorted(report.resources):
        stats = report.resources[name]
        typer.echo(
            f"  {name:<26} {stats.inserted:>6} / {stats.updated:>6} / "
            f"{stats.deleted:>6} / {stats.restored:>6}"
        )
    typer.echo(
        f"Coverage: entries={report.coverage_entries} gaps={len(report.coverage_gaps)}"
    )
    for gap in report.coverage_gaps[:10]:
        term = gap.get("term", {})
        typer.echo(
            "  gap: "
            f"{gap.get('campus')}/{gap.get('unit')}/"
            f"{term.get('year')}_{term.get('modality')}_{term.get('period')}"
        )
    if len(report.coverage_gaps) > 10:
        typer.echo(f"  ... and {len(report.coverage_gaps) - 10} more gaps")
    if report.blocked_scopes:
        typer.echo(
            f"Blocked delete scopes (incomplete coverage): "
            f"{len(report.blocked_scopes)}"
        )
    typer.echo(
        f"Pending course removals (not seen): "
        f"{len(report.pending_course_removals)}"
    )
    for code in report.pending_course_removals[:10]:
        typer.echo(f"  course: {code}")
    typer.echo(
        f"Pending professor removals (not seen): "
        f"{len(report.pending_professor_removals)}"
    )
    for name in report.pending_professor_removals[:10]:
        typer.echo(f"  professor: {name}")


@app.command()
def main(
    year: int = typer.Option(
        2026,
        "--year",
        help="Academic year to extract and publish.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Compute and print the diff without performing HTTP writes.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Publish even when the snapshot matches the last successful run.",
    ),
) -> None:
    """Extract ITCR data and publish it through the REST API."""
    try:
        report = run(year, dry_run=dry_run, force=force)
    except PublisherAbort as exc:
        typer.echo(f"ABORTED: {exc}", err=True)
        _print_summary(exc.report)
        raise typer.Exit(1) from exc
    except (ApiError, ValueError, FileNotFoundError, RuntimeError) as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(1) from exc

    _print_summary(report)
    if report.skipped:
        typer.echo("Snapshot unchanged; publish skipped.")
    elif not dry_run:
        typer.echo("Published successfully.")


if __name__ == "__main__":
    app()
