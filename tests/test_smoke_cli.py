"""Smoke tests for the Tycho Launch CLI.

These tests verify the CLI surface (help text, command registration) without
touching the database or making network calls.
"""

from __future__ import annotations

from tycho_launch.cli import app
from typer.testing import CliRunner

runner = CliRunner()


def test_root_help():
    """Root --help exits cleanly and mentions sub-commands."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0, result.output
    assert "db" in result.output
    assert "ingest" in result.output
    assert "report" in result.output


def test_db_help():
    result = runner.invoke(app, ["db", "--help"])
    assert result.exit_code == 0, result.output
    assert "up" in result.output
    assert "migrate" in result.output


def test_ingest_help():
    result = runner.invoke(app, ["ingest", "--help"])
    assert result.exit_code == 0, result.output
    assert "clinicaltrials" in result.output


def test_report_help():
    result = runner.invoke(app, ["report", "--help"])
    assert result.exit_code == 0, result.output
    assert "asset" in result.output


def test_ingest_clinicaltrials_help():
    result = runner.invoke(app, ["ingest", "clinicaltrials", "--help"])
    assert result.exit_code == 0, result.output
    assert "--query" in result.output
    assert "--limit" in result.output


def test_report_asset_help():
    result = runner.invoke(app, ["report", "asset", "--help"])
    assert result.exit_code == 0, result.output
    assert "--asset" in result.output
