"""Tests for the Claude-based publication extractor.

All Claude API calls are mocked so no network or API key is needed.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from tycho_launch.db.models import Publication, PublicationExtraction
from tycho_launch.extract.publication_extractor import PublicationExtractor
from tycho_launch.extract.schema import PublicationExtractionResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_publication(
    session: Session,
    pmid: str = "27718847",
    abstract: str | None = None,
    full_text: str | None = None,
) -> Publication:
    pub = Publication(
        pmid=pmid,
        title="Pembrolizumab vs Chemotherapy in PD-L1-Positive NSCLC",
        authors=["Reck, Martin", "Rodriguez-Abreu, D"],
        journal="NEJM",
        publication_year=2016,
        abstract=abstract or (
            "Pembrolizumab significantly improved PFS compared with chemotherapy "
            "(HR 0.50, 95% CI 0.37-0.68, p<0.001) in patients with NSCLC and PD-L1 TPS ≥50%. "
            "NCT02142738."
        ),
        full_text=full_text,
        has_full_text=bool(full_text),
        nct_ids_mentioned=["NCT02142738"],
    )
    session.add(pub)
    session.flush()
    return pub


def _make_mock_claude_response(extraction_payload: dict) -> MagicMock:
    """Build a mock Anthropic client that returns a tool_use block."""
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "extract_trial_data"
    tool_block.input = extraction_payload

    response = MagicMock()
    response.content = [tool_block]

    client = MagicMock()
    client.messages.create.return_value = response
    return client


_MINIMAL_EXTRACTION = {
    "confidence_score": 0.55,
    "molecules": [
        {
            "inn_name": "pembrolizumab",
            "brand_name": "Keytruda",
            "synonyms": ["MK-3475"],
            "drug_class": "monoclonal antibody",
            "target": "PD-1",
            "mechanism_of_action": "PD-1/PD-L1 checkpoint inhibitor",
            "route_of_administration": "intravenous",
            "dose_and_schedule": "200 mg Q3W",
            "developer": "Merck & Co",
            "is_experimental": True,
        }
    ],
    "trial_design": {
        "nct_id": "NCT02142738",
        "trial_name": "KEYNOTE-024",
        "study_type": "randomized controlled trial",
        "phase": "Phase 3",
        "randomization": True,
        "blinding": "open-label",
        "comparator": "platinum-based chemotherapy",
        "arms": [
            {"name": "pembrolizumab", "treatment": "pembrolizumab 200 mg Q3W", "n_enrolled": 154},
            {"name": "chemotherapy", "treatment": "platinum doublet", "n_enrolled": 151},
        ],
        "sample_size_total": 305,
        "enrollment_period": "2014-2015",
        "follow_up_median_months": 11.2,
        "geography": ["US", "Europe", "Asia"],
    },
    "indication": {
        "disease": "non-small cell lung cancer",
        "disease_subtype": "squamous or non-squamous NSCLC",
        "stage_or_severity": "Stage IV",
        "biomarker_selection": ["PD-L1 TPS >= 50%"],
        "line_of_therapy": "first-line",
        "prior_treatments": [],
        "patient_population_description": "treatment-naive stage IV NSCLC with PD-L1 TPS ≥50%",
        "icd_10_code": "C34.9",
    },
    "primary_endpoint": {
        "measure": "progression-free survival",
        "endpoint_type": "primary",
        "time_frame": "from randomization",
        "result_experimental": "median PFS 10.3 months",
        "result_control": "median PFS 6.0 months",
        "effect_measure": "HR",
        "effect_value": 0.50,
        "confidence_interval_95_lower": 0.37,
        "confidence_interval_95_upper": 0.68,
        "p_value": 0.0001,
        "statistical_significance": True,
        "endpoint_met": True,
        "clinical_significance": "Clinically meaningful improvement in PFS",
    },
    "secondary_endpoints": [
        {
            "measure": "overall survival",
            "endpoint_type": "secondary",
            "time_frame": "from randomization",
            "result_experimental": "median OS 30.0 months",
            "result_control": "median OS 14.2 months",
            "effect_measure": "HR",
            "effect_value": 0.63,
            "p_value": 0.002,
            "statistical_significance": True,
            "endpoint_met": True,
            "clinical_significance": None,
        }
    ],
    "safety": {
        "any_adverse_event_rate_experimental_pct": 73.4,
        "grade_3_4_adverse_event_rate_experimental_pct": 26.6,
        "any_adverse_event_rate_control_pct": 90.0,
        "grade_3_4_adverse_event_rate_control_pct": 53.3,
        "serious_adverse_event_rate_experimental_pct": 21.4,
        "discontinuation_due_to_ae_experimental_pct": 7.1,
        "treatment_related_deaths": 1,
        "notable_adverse_events": ["immune-mediated pneumonitis", "hypothyroidism"],
    },
    "conclusions": {
        "authors_conclusion": (
            "Pembrolizumab significantly improved PFS vs chemotherapy in first-line NSCLC "
            "with PD-L1 TPS ≥50%, establishing a new standard of care."
        ),
        "primary_endpoint_met": True,
        "overall_benefit_risk_assessment": "positive",
        "standard_of_care_context": (
            "Results support pembrolizumab as first-line standard of care "
            "for PD-L1 high NSCLC, displacing platinum-based chemotherapy."
        ),
        "regulatory_implications": "Led to FDA approval for first-line NSCLC with PD-L1 TPS ≥50%",
        "practice_changing_potential": "High — established new standard of care",
        "soc_displacement_evidence": (
            "Pembrolizumab achieved a 50% reduction in PFS hazard vs chemotherapy in a "
            "biomarker-selected population. Subsequent OS benefit confirmed superiority. "
            "Safety was manageable. This directly displaced platinum doublets as SoC for "
            "PD-L1 high first-line NSCLC."
        ),
    },
    "extraction_notes": None,
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPublicationExtractor:
    def test_extract_creates_extraction_row(self, session: Session) -> None:
        """Successful extraction creates a PublicationExtraction row."""
        pub = _make_publication(session)
        client = _make_mock_claude_response(_MINIMAL_EXTRACTION)

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        result = extractor.extract(pub.id)

        assert result.status == "success"
        assert result.publication_id == pub.id
        assert result.confidence_score == pytest.approx(0.55)
        assert result.data_completeness == "abstract_only"

    def test_extract_denormalizes_key_fields(self, session: Session) -> None:
        """Molecule names, indication, and phase are denormalized for querying."""
        pub = _make_publication(session)
        client = _make_mock_claude_response(_MINIMAL_EXTRACTION)

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        result = extractor.extract(pub.id)

        assert result.molecule_names == ["pembrolizumab"]
        assert result.indication_name == "non-small cell lung cancer"
        assert result.trial_phase == "Phase 3"
        assert result.primary_endpoint_met == 1

    def test_extract_stores_full_structured_data(self, session: Session) -> None:
        """extracted_data JSON contains all nested fields."""
        pub = _make_publication(session)
        client = _make_mock_claude_response(_MINIMAL_EXTRACTION)

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        result = extractor.extract(pub.id)

        data = result.extracted_data
        assert data is not None
        assert data["molecules"][0]["target"] == "PD-1"
        assert data["trial_design"]["trial_name"] == "KEYNOTE-024"
        assert data["primary_endpoint"]["effect_value"] == pytest.approx(0.50)
        assert data["safety"]["grade_3_4_adverse_event_rate_experimental_pct"] == pytest.approx(26.6)
        assert "soc_displacement_evidence" in data["conclusions"]
        assert data["conclusions"]["soc_displacement_evidence"] is not None

    def test_extract_full_text_completeness(self, session: Session) -> None:
        """Publications with full text get data_completeness = full_text."""
        long_full_text = (
            "METHODS: Patients with stage IV NSCLC and PD-L1 TPS ≥50% were randomized 1:1. "
            "RESULTS: Pembrolizumab significantly improved PFS (HR 0.50, 95% CI 0.37-0.68, p<0.001). "
            "Median PFS was 10.3 months vs 6.0 months. Overall survival also improved "
            "(HR 0.63, 95% CI 0.47-0.86, p=0.002). SAFETY: Grade 3-4 AEs occurred in 26.6% vs 53.3%. "
            "CONCLUSIONS: Pembrolizumab established a new standard of care for first-line PD-L1 high NSCLC."
        )
        pub = _make_publication(session, pmid="99999", full_text=long_full_text)
        client = _make_mock_claude_response({**_MINIMAL_EXTRACTION, "confidence_score": 0.90})

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        result = extractor.extract(pub.id)

        assert result.data_completeness == "full_text"

    def test_extract_by_pmid(self, session: Session) -> None:
        """extract_by_pmid looks up the publication by PMID."""
        pub = _make_publication(session, pmid="27718847")
        client = _make_mock_claude_response(_MINIMAL_EXTRACTION)

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        result = extractor.extract_by_pmid("27718847")

        assert result.status == "success"
        assert result.publication_id == pub.id

    def test_extract_by_pmid_not_found(self, session: Session) -> None:
        """extract_by_pmid raises RuntimeError if PMID not in DB."""
        extractor = PublicationExtractor(session=session, anthropic_client=MagicMock())
        with pytest.raises(RuntimeError, match="27718847"):
            extractor.extract_by_pmid("27718847")

    def test_failed_extraction_on_missing_text(self, session: Session) -> None:
        """Publications with no abstract or full text produce a failed extraction."""
        pub = Publication(
            pmid="00000001",
            title="A publication with no text",
            has_full_text=False,
            nct_ids_mentioned=[],
        )
        session.add(pub)
        session.flush()

        extractor = PublicationExtractor(session=session, anthropic_client=MagicMock())
        result = extractor.extract(pub.id)

        assert result.status == "failed"
        assert "No text content" in result.extraction_notes

    def test_idempotent_extraction(self, session: Session) -> None:
        """Running extraction twice on the same pub/version updates in place."""
        pub = _make_publication(session)
        client = _make_mock_claude_response(_MINIMAL_EXTRACTION)

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        extractor.extract(pub.id)
        extractor.extract(pub.id)

        count = session.query(PublicationExtraction).filter_by(publication_id=pub.id).count()
        assert count == 1

    def test_secondary_endpoints_stored(self, session: Session) -> None:
        """Secondary endpoints are included in extracted_data."""
        pub = _make_publication(session)
        client = _make_mock_claude_response(_MINIMAL_EXTRACTION)

        extractor = PublicationExtractor(session=session, anthropic_client=client)
        result = extractor.extract(pub.id)

        data = result.extracted_data
        assert len(data["secondary_endpoints"]) == 1
        assert data["secondary_endpoints"][0]["measure"] == "overall survival"
        assert data["secondary_endpoints"][0]["effect_value"] == pytest.approx(0.63)


class TestPublicationExtractionResult:
    """Unit tests for the Pydantic extraction schema."""

    def test_valid_minimal(self) -> None:
        """A minimal result with just confidence_score and molecules is valid."""
        result = PublicationExtractionResult(
            data_completeness="abstract_only",
            confidence_score=0.5,
            molecules=[],
        )
        assert result.confidence_score == 0.5

    def test_confidence_score_bounds(self) -> None:
        """Confidence score must be between 0 and 1."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PublicationExtractionResult(
                data_completeness="abstract_only",
                confidence_score=1.5,
                molecules=[],
            )

    def test_full_result_round_trips(self) -> None:
        """A fully populated result survives model_dump / model_validate."""
        data = {
            "extraction_version": "1.0.0",
            "data_completeness": "full_text",
            "confidence_score": 0.9,
            "molecules": [
                {
                    "inn_name": "pembrolizumab",
                    "is_experimental": True,
                }
            ],
            "trial_design": {
                "nct_id": "NCT02142738",
                "trial_name": "KEYNOTE-024",
                "phase": "Phase 3",
                "randomization": True,
                "arms": [],
                "geography": [],
            },
            "indication": {
                "disease": "NSCLC",
                "biomarker_selection": ["PD-L1 >= 50%"],
                "prior_treatments": [],
            },
            "primary_endpoint": {
                "measure": "PFS",
                "endpoint_type": "primary",
                "effect_value": 0.50,
                "endpoint_met": True,
            },
            "secondary_endpoints": [],
        }
        result = PublicationExtractionResult.model_validate(data)
        dumped = result.model_dump()
        assert dumped["molecules"][0]["inn_name"] == "pembrolizumab"
        assert dumped["trial_design"]["trial_name"] == "KEYNOTE-024"
