"""Tycho Launch CLI.

Commands
--------
  tycho-launch db up         – Start Postgres via docker compose
  tycho-launch db migrate    – Apply Alembic migrations (upgrade head)
  tycho-launch ingest clinicaltrials --query TEXT --limit N
                             – Fetch & store trials from ClinicalTrials.gov
  tycho-launch report asset --asset TEXT
                             – Generate Asset Market Intelligence JSON report
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import typer

app = typer.Typer(
    name="tycho-launch",
    help="Agentic Drug Launch Platform – Stage 1 CLI",
    no_args_is_help=True,
)

db_app = typer.Typer(help="Database management commands.", no_args_is_help=True)
ingest_app = typer.Typer(help="Data ingestion commands.", no_args_is_help=True)
report_app = typer.Typer(help="Reporting commands.", no_args_is_help=True)

app.add_typer(db_app, name="db")
app.add_typer(ingest_app, name="ingest")
app.add_typer(report_app, name="report")


# ---------------------------------------------------------------------------
# db commands
# ---------------------------------------------------------------------------

@db_app.command("up")
def db_up() -> None:
    """Start the Postgres database using docker compose."""
    typer.echo("Starting database with docker compose …")
    result = subprocess.run(
        ["docker", "compose", "up", "-d"],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        typer.echo(typer.style("✓ Database started.", fg=typer.colors.GREEN))
        if result.stdout:
            typer.echo(result.stdout)
    else:
        typer.echo(
            typer.style("✗ docker compose failed.", fg=typer.colors.RED),
            err=True,
        )
        if result.stderr:
            typer.echo(result.stderr, err=True)
        typer.echo("\nTo start manually, run:\n  docker compose up -d")
        raise typer.Exit(code=1)


@db_app.command("migrate")
def db_migrate() -> None:
    """Apply pending Alembic database migrations (upgrade head)."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from tycho_launch.config import settings

    migrations_dir = Path(__file__).parent / "db" / "migrations"

    typer.echo(f"Running migrations from {migrations_dir} …")
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

    try:
        alembic_command.upgrade(cfg, "head")
        typer.echo(typer.style("✓ Migrations applied.", fg=typer.colors.GREEN))
    except Exception as exc:
        typer.echo(typer.style(f"✗ Migration failed: {exc}", fg=typer.colors.RED), err=True)
        raise typer.Exit(code=1) from exc


# ---------------------------------------------------------------------------
# ingest commands
# ---------------------------------------------------------------------------

@ingest_app.command("clinicaltrials")
def ingest_clinicaltrials(
    query: str = typer.Option(..., "--query", "-q", help="Full-text search query."),
    limit: int = typer.Option(10, "--limit", "-n", help="Max number of trials to fetch."),
) -> None:
    """Fetch clinical trials from ClinicalTrials.gov and store in the database."""
    from tycho_launch.db.engine import get_session
    from tycho_launch.ingest.clinicaltrials_gov import ClinicalTrialsIngester

    typer.echo(f"Ingesting ClinicalTrials.gov: query={query!r}, limit={limit}")

    with get_session() as session:
        ingester = ClinicalTrialsIngester(session=session)
        try:
            run = ingester.ingest(query=query, limit=limit)
        except Exception as exc:
            typer.echo(
                typer.style(f"✗ Ingestion error: {exc}", fg=typer.colors.RED), err=True
            )
            raise typer.Exit(code=1) from exc

    typer.echo(typer.style("✓ Ingestion complete.", fg=typer.colors.GREEN))
    typer.echo(f"  Run ID       : {run.id}")
    typer.echo(f"  Status       : {run.status}")
    typer.echo(f"  Fetched      : {run.number_fetched}")
    typer.echo(f"  Created      : {run.number_created}")
    typer.echo(f"  Updated      : {run.number_updated}")
    typer.echo(f"  Errors       : {run.errors_count}")


# ---------------------------------------------------------------------------
# report commands
# ---------------------------------------------------------------------------

@report_app.command("asset")
def report_asset(
    asset: str = typer.Option(..., "--asset", "-a", help="Asset / drug name to report on."),
) -> None:
    """Generate an Asset Market Intelligence JSON report and write it to ./out/."""
    from tycho_launch.db.engine import get_session
    from tycho_launch.reporting.asset_report import generate_asset_report

    typer.echo(f"Generating report for asset: {asset!r}")

    with get_session() as session:
        report = generate_asset_report(session=session, asset_name=asset)

    out_dir = Path("./out")
    out_dir.mkdir(exist_ok=True)
    safe_name = asset.replace(" ", "_").replace("/", "-")
    out_file = out_dir / f"{safe_name}_report.json"

    report_json = report.model_dump_json(indent=2)
    out_file.write_text(report_json, encoding="utf-8")

    typer.echo(typer.style(f"✓ Report written to {out_file}", fg=typer.colors.GREEN))
    typer.echo(report_json)
