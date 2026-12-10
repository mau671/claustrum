"""Single-command UTN extraction and publishing CLI."""

from __future__ import annotations

import typer

from claustrum_publisher.client import ApiError
from claustrum_publisher.publisher import PublishReport
from claustrum_publisher.publisher import PublisherAbort
from src.workflows.pipeline import run

app = typer.Typer(
    pretty_exceptions_show_locals=False,
    add_completion=False,
    help="Extract UTN data and publish it through the REST API.",
)


def _print_summary(report: PublishReport) -> None:
    typer.echo("")
    typer.echo("=== UTN run summary ===")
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
    typer.echo(f"Catalog: complete={report.catalog_complete}")
    if report.blocked_scopes:
        typer.echo(f"Blocked scopes: {len(report.blocked_scopes)}")
        for entry in report.blocked_scopes[:10]:
            term = entry.get("term", {}) if isinstance(entry.get("term"), dict) else {}
            scope_label = "/".join(
                str(part)
                for part in (
                    entry.get("campus", ""),
                    entry.get("unit", ""),
                    term.get("year", ""),
                    term.get("modality", ""),
                    term.get("period", ""),
                )
                if part != ""
            )
            typer.echo(
                f"  blocked: {scope_label or entry.get('scope')} "
                f"reason={entry.get('reason', 'unknown')}"
                + (
                    f" externalPlanId={entry['externalPlanId']}"
                    if entry.get("externalPlanId") is not None
                    else ""
                )
            )
        if len(report.blocked_scopes) > 10:
            typer.echo(
                f"  ... and {len(report.blocked_scopes) - 10} more blocked scopes"
            )
    if report.failed_writes:
        typer.echo(f"Failed writes: {len(report.failed_writes)}")
        for entry in report.failed_writes[:10]:
            typer.echo(
                f"  failed: {entry.get('method') or ''} {entry.get('path')} "
                f"resource={entry.get('resource')} item={entry.get('item')} "
                f"error={entry.get('error')}"
            )
        if len(report.failed_writes) > 10:
            typer.echo(f"  ... and {len(report.failed_writes) - 10} more failed writes")
    typer.echo(f"Complete: {report.is_fully_complete()}")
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
        help="Academic year to extract and publish. The guide is published "
        "only when its cuatrimestre belongs to this year.",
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
    force_deletes: bool = typer.Option(
        False,
        "--force-deletes",
        "--allow-deletes",
        help=(
            "Escape hatch: bypass the per-scope delete guardrail (50 absolute "
            "/ 5% ratio) and row-diagnostic delete suppression. Never "
            "authorizes deletes in incomplete or unknown coverage scopes."
        ),
    ),
) -> None:
    """Extract UTN data and publish it through the REST API."""
    try:
        report = run(
            year, dry_run=dry_run, force=force, force_deletes=force_deletes
        )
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
    elif not dry_run and not report.is_fully_complete():
        typer.echo(
            "Published with partial success: writes stand, but coverage "
            "gaps / blocked scopes / failed writes remain. Exit 1.",
            err=True,
        )
        raise typer.Exit(1)
    elif not dry_run:
        typer.echo("Published successfully.")


if __name__ == "__main__":
    app()
