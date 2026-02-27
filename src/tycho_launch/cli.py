"""Tycho Launch CLI.

Commands
--------
  tycho-launch db up         – Start Postgres via docker compose
  tycho-launch db migrate    – Apply Alembic migrations (upgrade head)
  tycho-launch ingest clinicaltrials --query TEXT --limit N
                             – Fetch & store trials from ClinicalTrials.gov
  tycho-launch ingest pubmed --nct-id NCT... [--query TEXT] [--limit N]
                             – Fetch publications from PubMed for a trial
  tycho-launch extract publication --pmid PMID
                             – Run Claude extraction on a stored publication
  tycho-launch extract trial --nct-id NCT...
                             – Fetch publications + extract all for a trial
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
extract_app = typer.Typer(help="Publication extraction commands.", no_args_is_help=True)
report_app = typer.Typer(help="Reporting commands.", no_args_is_help=True)

app.add_typer(db_app, name="db")
app.add_typer(ingest_app, name="ingest")
app.add_typer(extract_app, name="extract")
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
# ingest pubmed command
# ---------------------------------------------------------------------------

@ingest_app.command("pubmed")
def ingest_pubmed(
    nct_id: str | None = typer.Option(
        None,
        "--nct-id",
        "-n",
        help="NCT identifier to search for linked publications.",
    ),
    query: str | None = typer.Option(
        None,
        "--query",
        "-q",
        help="Additional PubMed search terms (combined with NCT ID if both given).",
    ),
    limit: int = typer.Option(20, "--limit", "-l", help="Max publications to fetch."),
) -> None:
    """Fetch publications from PubMed linked to a clinical trial and store in DB.

    If --nct-id is given, each fetched publication is linked to the corresponding
    ClinicalTrial row via a TrialPublication record.
    """
    if not nct_id and not query:
        typer.echo(
            typer.style("✗ Provide at least --nct-id or --query.", fg=typer.colors.RED),
            err=True,
        )
        raise typer.Exit(code=1)

    from tycho_launch.db.engine import get_session
    from tycho_launch.ingest.pubmed import PubMedIngester

    label = nct_id or query
    typer.echo(f"Fetching PubMed publications for: {label!r} (limit={limit})")

    with get_session() as session:
        ingester = PubMedIngester(session=session)
        try:
            run = ingester.ingest(nct_id=nct_id, query=query, limit=limit)
        except Exception as exc:
            typer.echo(
                typer.style(f"✗ Ingestion error: {exc}", fg=typer.colors.RED), err=True
            )
            raise typer.Exit(code=1) from exc

    typer.echo(typer.style("✓ PubMed ingestion complete.", fg=typer.colors.GREEN))
    typer.echo(f"  Run ID   : {run.id}")
    typer.echo(f"  Status   : {run.status}")
    typer.echo(f"  Fetched  : {run.number_fetched}")
    typer.echo(f"  Created  : {run.number_created}")
    typer.echo(f"  Updated  : {run.number_updated}")
    typer.echo(f"  Errors   : {run.errors_count}")


# ---------------------------------------------------------------------------
# extract commands
# ---------------------------------------------------------------------------

@extract_app.command("publication")
def extract_publication(
    pmid: str = typer.Option(..., "--pmid", "-p", help="PubMed ID of the stored publication."),
) -> None:
    """Run Claude extraction on a single stored publication (by PMID).

    The publication must already be ingested via `tycho-launch ingest pubmed`.
    Requires ANTHROPIC_API_KEY in environment.
    """
    from tycho_launch.db.engine import get_session
    from tycho_launch.extract.publication_extractor import PublicationExtractor

    typer.echo(f"Extracting clinical trial data from PMID: {pmid}")

    with get_session() as session:
        extractor = PublicationExtractor(session=session)
        try:
            result = extractor.extract_by_pmid(pmid)
        except Exception as exc:
            typer.echo(
                typer.style(f"✗ Extraction error: {exc}", fg=typer.colors.RED), err=True
            )
            raise typer.Exit(code=1) from exc

    typer.echo(typer.style("✓ Extraction complete.", fg=typer.colors.GREEN))
    typer.echo(f"  Extraction ID : {result.id}")
    typer.echo(f"  Status        : {result.status}")
    typer.echo(f"  Model         : {result.extraction_model}")
    typer.echo(f"  Completeness  : {result.data_completeness}")
    typer.echo(f"  Confidence    : {result.confidence_score}")
    typer.echo(f"  Molecules     : {result.molecule_names}")
    typer.echo(f"  Indication    : {result.indication_name}")
    typer.echo(f"  Phase         : {result.trial_phase}")
    typer.echo(f"  Endpoint met  : {bool(result.primary_endpoint_met)}")
    if result.extraction_notes:
        typer.echo(f"  Notes         : {result.extraction_notes}")

    # Write extraction JSON to ./out/
    import json

    out_dir = Path("./out")
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / f"extraction_pmid_{pmid}.json"
    if result.extracted_data:
        out_file.write_text(json.dumps(result.extracted_data, indent=2), encoding="utf-8")
        typer.echo(typer.style(f"✓ Full extraction written to {out_file}", fg=typer.colors.GREEN))


@extract_app.command("trial")
def extract_trial(
    nct_id: str = typer.Option(..., "--nct-id", "-n", help="NCT ID of the trial to process."),
    limit: int = typer.Option(5, "--limit", "-l", help="Max publications to fetch and extract."),
    skip_ingest: bool = typer.Option(
        False, "--skip-ingest", help="Skip PubMed ingestion; extract from already-stored pubs."
    ),
) -> None:
    """Full pipeline for a trial: fetch publications from PubMed, then extract each.

    Steps:
      1. Search PubMed for publications linked to --nct-id
      2. Store publications in DB (PubMed ingestion)
      3. Run Claude extraction on each publication
      4. Write a combined JSON report to ./out/

    Requires ANTHROPIC_API_KEY in environment.
    """
    import json

    from tycho_launch.db.engine import get_session
    from tycho_launch.db.models import Publication, TrialPublication, ClinicalTrial
    from tycho_launch.extract.publication_extractor import PublicationExtractor
    from tycho_launch.ingest.pubmed import PubMedIngester

    typer.echo(f"Full extraction pipeline for trial: {nct_id}")

    with get_session() as session:
        # Step 1 – PubMed ingestion
        if not skip_ingest:
            typer.echo("  [1/2] Fetching publications from PubMed …")
            ingester = PubMedIngester(session=session)
            try:
                run = ingester.ingest(nct_id=nct_id, limit=limit)
                typer.echo(f"        Fetched {run.number_fetched}, created {run.number_created}")
            except Exception as exc:
                typer.echo(
                    typer.style(f"  ✗ PubMed ingestion failed: {exc}", fg=typer.colors.YELLOW),
                    err=True,
                )

        # Step 2 – Collect linked publications
        typer.echo("  [2/2] Running Claude extraction …")
        trial: ClinicalTrial | None = (
            session.query(ClinicalTrial).filter_by(nct_id=nct_id).first()
        )
        if trial is None:
            typer.echo(
                typer.style(
                    f"  ✗ Trial {nct_id} not in DB — run `ingest clinicaltrials` first.",
                    fg=typer.colors.RED,
                ),
                err=True,
            )
            raise typer.Exit(code=1)

        linked_pub_ids = [
            link.publication_id
            for link in session.query(TrialPublication)
            .filter_by(clinical_trial_id=trial.id)
            .all()
        ]

        if not linked_pub_ids:
            typer.echo(
                typer.style("  No publications linked to this trial.", fg=typer.colors.YELLOW)
            )
            raise typer.Exit(code=0)

        extractor = PublicationExtractor(session=session)
        extractions = []
        for pub_id in linked_pub_ids[:limit]:
            pub: Publication | None = session.get(Publication, pub_id)
            if pub is None:
                continue
            typer.echo(f"        Extracting PMID {pub.pmid} …")
            try:
                ext = extractor.extract(pub_id)
                extractions.append(
                    {
                        "pmid": pub.pmid,
                        "title": pub.title,
                        "status": ext.status,
                        "confidence": ext.confidence_score,
                        "molecules": ext.molecule_names,
                        "indication": ext.indication_name,
                        "phase": ext.trial_phase,
                        "primary_endpoint_met": bool(ext.primary_endpoint_met),
                        "extracted_data": ext.extracted_data,
                    }
                )
            except Exception as exc:
                typer.echo(
                    typer.style(f"        ✗ PMID {pub.pmid}: {exc}", fg=typer.colors.YELLOW)
                )

    # Write combined report
    out_dir = Path("./out")
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / f"trial_extraction_{nct_id}.json"
    report = {"nct_id": nct_id, "publications_extracted": len(extractions), "extractions": extractions}
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")

    typer.echo(typer.style(f"✓ Extraction complete. {len(extractions)} publications.", fg=typer.colors.GREEN))
    typer.echo(typer.style(f"✓ Report written to {out_file}", fg=typer.colors.GREEN))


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
