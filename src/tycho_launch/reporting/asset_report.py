"""Asset Market Intelligence Report – Stage 1.

Output schema (stable, Pydantic-defined):
  AssetReport
    asset_name: str
    generated_at: datetime (ISO 8601)
    linked_trials_count: int
    trial_summaries: list[TrialSummary]
    extracted_endpoints_count: int
    confidence: ConfidenceOutput

Confidence is computed using the Stage 1 rule-based heuristic
(see ontology/confidence.py).

Usage example:
    from sqlalchemy.orm import Session
    from tycho_launch.reporting.asset_report import generate_asset_report

    with Session(engine) as session:
        report = generate_asset_report(session, asset_name="adalimumab")
        print(report.model_dump_json(indent=2))
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from tycho_launch.db.models import ClinicalTrial, Endpoint
from tycho_launch.ontology.confidence import ConfidenceResult, compute_confidence

# ---------------------------------------------------------------------------
# Output schema (stable)
# ---------------------------------------------------------------------------

class TrialSummary(BaseModel):
    """Minimal trial descriptor included in each asset report."""

    nct_id: str
    title: str | None
    phase: str | None
    status: str | None
    sponsor: str | None


class ConfidenceOutput(BaseModel):
    """Serialisable confidence metadata."""

    data_sources_used: list[str]
    completeness_notes: list[str]
    confidence_score: float = Field(..., ge=0.0, le=1.0)

    @classmethod
    def from_result(cls, result: ConfidenceResult) -> ConfidenceOutput:
        return cls(**result.as_dict())


class AssetReport(BaseModel):
    """Top-level Asset Market Intelligence report for Stage 1.

    Fields
    ------
    asset_name:
        The name used to search for matching trials.
    generated_at:
        UTC timestamp when the report was generated.
    linked_trials_count:
        Number of ClinicalTrial rows whose interventions include asset_name
        (case-insensitive substring match).
    trial_summaries:
        Abbreviated view of each linked trial.
    extracted_endpoints_count:
        Total number of Endpoint rows across all linked trials.
    confidence:
        Stage 1 heuristic confidence object.
    """

    asset_name: str
    generated_at: datetime
    linked_trials_count: int
    trial_summaries: list[TrialSummary]
    extracted_endpoints_count: int
    confidence: ConfidenceOutput


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_asset_report(session: Session, asset_name: str) -> AssetReport:
    """Build an AssetReport for *asset_name* using data in *session*.

    Trial matching:
        Queries all ClinicalTrial rows, then filters in Python for those
        whose interventions list contains asset_name as a case-insensitive
        substring.  (Stage 1 heuristic – adequate for MVP scale.)
    """
    asset_lower = asset_name.lower()

    all_trials: list[ClinicalTrial] = session.query(ClinicalTrial).all()
    matched: list[ClinicalTrial] = [
        t
        for t in all_trials
        if any(
            asset_lower in iv.lower()
            for iv in (t.interventions or [])
            if isinstance(iv, str)
        )
    ]

    summaries = [
        TrialSummary(
            nct_id=t.nct_id,
            title=t.title,
            phase=t.phase,
            status=t.status,
            sponsor=t.sponsor,
        )
        for t in matched
    ]

    trial_ids = [t.id for t in matched]
    endpoints_count = 0
    if trial_ids:
        endpoints_count = (
            session.query(Endpoint)
            .filter(Endpoint.clinical_trial_id.in_(trial_ids))
            .count()
        )

    confidence = compute_confidence(
        linked_trials_count=len(matched),
        endpoints_count=endpoints_count,
        data_sources=["clinicaltrials_gov"],
    )

    return AssetReport(
        asset_name=asset_name,
        generated_at=datetime.utcnow(),
        linked_trials_count=len(matched),
        trial_summaries=summaries,
        extracted_endpoints_count=endpoints_count,
        confidence=ConfidenceOutput.from_result(confidence),
    )
