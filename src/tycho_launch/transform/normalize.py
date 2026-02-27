"""Normalization helpers for ingested data.

These are thin utilities; heavy lifting is done by Pydantic in the ingesters.
"""

from __future__ import annotations


def normalize_phase(phases: list[str]) -> str | None:
    """Join a list of phase strings into a single display string."""
    if not phases:
        return None
    cleaned = [p.replace("PHASE", "Phase ").replace("_", " ") for p in phases]
    return ", ".join(cleaned)


def normalize_intervention_names(interventions: list[dict]) -> list[str]:
    """Extract the 'name' field from a list of intervention dicts."""
    return [iv.get("name", "").strip() for iv in interventions if iv.get("name")]


def normalize_date(date_struct: dict | None) -> str | None:
    """Extract date string from a ClinicalTrials.gov date struct dict."""
    if not date_struct:
        return None
    return date_struct.get("date")


def coerce_list(value: list | None) -> list:
    """Return a list; coerce None to empty list."""
    return value if isinstance(value, list) else []
