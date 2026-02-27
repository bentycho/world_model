"""Confidence scoring for Asset Market Intelligence reports.

Stage 1 rule-based heuristic:
  base  = 0.2
  +0.1  if linked_trials >= 5
  +0.1  if endpoints_count > 0
  cap   = 0.5  (Stage 1 maximum – proprietary data required for higher scores)
"""

from __future__ import annotations

from dataclasses import dataclass

STAGE1_CAP = 0.5
BASE_SCORE = 0.2

STAGE1_GAPS: list[str] = [
    "Missing: CMS / claims-level prescription volume data",
    "Missing: FDA approval and label data",
    "Missing: Epidemiology and patient population estimates",
    "Missing: Pricing and reimbursement landscape",
    "Missing: Competitor launch event timelines",
]


@dataclass
class ConfidenceResult:
    """Output of a confidence scoring calculation."""

    data_sources_used: list[str]
    completeness_notes: list[str]
    confidence_score: float

    def as_dict(self) -> dict:
        return {
            "data_sources_used": self.data_sources_used,
            "completeness_notes": self.completeness_notes,
            "confidence_score": round(self.confidence_score, 4),
        }


def compute_confidence(
    linked_trials_count: int,
    endpoints_count: int,
    data_sources: list[str] | None = None,
) -> ConfidenceResult:
    """Compute a Stage 1 confidence score for an Asset Market Intelligence report.

    Parameters
    ----------
    linked_trials_count:
        Number of ClinicalTrial rows associated with the asset.
    endpoints_count:
        Total number of Endpoint rows across all linked trials.
    data_sources:
        List of source names that contributed data (e.g. ["clinicaltrials_gov"]).
    """
    if data_sources is None:
        data_sources = []

    score = BASE_SCORE
    notes: list[str] = []

    if linked_trials_count >= 5:
        score += 0.1
    else:
        notes.append(
            f"Only {linked_trials_count} trial(s) found; ≥5 trials would increase confidence."
        )

    if endpoints_count > 0:
        score += 0.1
    else:
        notes.append("No endpoint data extracted; endpoint presence increases confidence.")

    score = min(score, STAGE1_CAP)
    notes.extend(STAGE1_GAPS)

    return ConfidenceResult(
        data_sources_used=data_sources,
        completeness_notes=notes,
        confidence_score=score,
    )
