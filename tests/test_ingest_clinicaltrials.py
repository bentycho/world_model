"""Unit tests for the ClinicalTrials.gov ingestion pipeline.

HTTP calls are mocked; tests use an in-memory SQLite database (via conftest fixtures).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from tycho_launch.db.models import ClinicalTrial, Endpoint, IngestionRun, SourceDocument
from tycho_launch.ingest.clinicaltrials_gov import ClinicalTrialsIngester

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

MOCK_API_RESPONSE = {
    "studies": [
        {
            "protocolSection": {
                "identificationModule": {
                    "nctId": "NCT12345678",
                    "briefTitle": "A Phase 3 Study of Adalimumab in Psoriasis",
                },
                "statusModule": {
                    "overallStatus": "COMPLETED",
                    "startDateStruct": {"date": "2020-01"},
                    "completionDateStruct": {"date": "2023-06"},
                },
                "designModule": {
                    "phases": ["PHASE3"],
                },
                "conditionsModule": {
                    "conditions": ["Psoriasis", "Plaque Psoriasis"],
                },
                "armsInterventionsModule": {
                    "interventions": [
                        {"interventionType": "DRUG", "name": "adalimumab"},
                        {"interventionType": "OTHER", "name": "placebo"},
                    ],
                },
                "sponsorCollaboratorsModule": {
                    "leadSponsor": {"name": "AbbVie"},
                },
                "outcomesModule": {
                    "primaryOutcomes": [
                        {
                            "measure": "PASI 75 response at Week 16",
                            "timeFrame": "Week 16",
                            "description": "Proportion achieving ≥75% improvement",
                        }
                    ],
                    "secondaryOutcomes": [
                        {
                            "measure": "DLQI score at Week 16",
                            "timeFrame": "Week 16",
                            "description": "Dermatology Life Quality Index",
                        }
                    ],
                },
            }
        }
    ],
    "totalCount": 1,
}


def _make_mock_client(response_data: dict) -> MagicMock:
    """Return a mock httpx.Client whose .get() returns *response_data*."""
    mock_response = MagicMock()
    mock_response.json.return_value = response_data
    mock_response.url = "https://clinicaltrials.gov/api/v2/studies?query.term=psoriasis&pageSize=5"
    mock_response.raise_for_status = MagicMock()  # no-op

    mock_client = MagicMock()
    mock_client.get.return_value = mock_response
    return mock_client


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestClinicalTrialsIngester:
    def test_creates_source_document(self, session):
        """A SourceDocument row should be created for each ingest call."""
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        ingester.ingest(query="psoriasis", limit=5)

        assert session.query(SourceDocument).count() == 1
        doc = session.query(SourceDocument).first()
        assert doc.source_name == "clinicaltrials_gov"
        assert doc.raw_json is not None

    def test_creates_clinical_trial(self, session):
        """One ClinicalTrial row per study in the response."""
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        ingester.ingest(query="psoriasis", limit=5)

        assert session.query(ClinicalTrial).count() == 1
        trial = session.query(ClinicalTrial).first()
        assert trial.nct_id == "NCT12345678"
        assert trial.status == "COMPLETED"
        assert trial.phase == "PHASE3"
        assert trial.sponsor == "AbbVie"
        assert "adalimumab" in trial.interventions
        assert "Psoriasis" in trial.conditions

    def test_ingestion_run_stats(self, session):
        """IngestionRun should record correct fetch/create counts."""
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        run = ingester.ingest(query="psoriasis", limit=5)

        assert run.status == "completed"
        assert run.number_fetched == 1
        assert run.number_created == 1
        assert run.number_updated == 0
        assert run.errors_count == 0

    def test_creates_endpoints(self, session):
        """Primary and secondary endpoints are extracted and stored."""
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        ingester.ingest(query="psoriasis", limit=5)

        endpoints = session.query(Endpoint).all()
        assert len(endpoints) == 2

        primary = [e for e in endpoints if e.endpoint_type == "primary"]
        secondary = [e for e in endpoints if e.endpoint_type == "secondary"]
        assert len(primary) == 1
        assert len(secondary) == 1
        assert "PASI 75" in primary[0].measure

    def test_idempotency_on_second_run(self, session):
        """Running ingest twice with the same data should update, not create."""
        ingester1 = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        run1 = ingester1.ingest(query="psoriasis", limit=5)
        assert run1.number_created == 1
        assert run1.number_updated == 0

        # Second run with same NCT ID
        ingester2 = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        run2 = ingester2.ingest(query="psoriasis", limit=5)
        assert run2.number_created == 0
        assert run2.number_updated == 1

        # Still only one ClinicalTrial row
        assert session.query(ClinicalTrial).count() == 1

    def test_ingestion_run_stored_in_db(self, session):
        """IngestionRun is persisted in the database."""
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        run = ingester.ingest(query="psoriasis", limit=5)

        db_run = session.query(IngestionRun).filter_by(id=run.id).first()
        assert db_run is not None
        assert db_run.source_name == "clinicaltrials_gov"

    def test_empty_response_creates_no_trials(self, session):
        """An API response with zero studies should create no trial rows."""
        empty_response = {"studies": [], "totalCount": 0}
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(empty_response))
        run = ingester.ingest(query="nothing", limit=5)

        assert run.number_fetched == 0
        assert run.number_created == 0
        assert session.query(ClinicalTrial).count() == 0


class TestAssetReport:
    """Integration-style tests for the asset report generation."""

    def test_report_matches_by_intervention_substring(self, session):
        """generate_asset_report should match trials by case-insensitive substring."""
        from tycho_launch.reporting.asset_report import generate_asset_report

        # Seed data
        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        ingester.ingest(query="psoriasis", limit=5)

        report = generate_asset_report(session, asset_name="adalimumab")
        assert report.asset_name == "adalimumab"
        assert report.linked_trials_count == 1
        assert len(report.trial_summaries) == 1
        assert report.trial_summaries[0].nct_id == "NCT12345678"

    def test_report_confidence_score(self, session):
        """Confidence score should be 0.3 for 1 trial with endpoints (0.2 + 0.1 endpoints)."""
        from tycho_launch.reporting.asset_report import generate_asset_report

        ingester = ClinicalTrialsIngester(session=session, client=_make_mock_client(MOCK_API_RESPONSE))
        ingester.ingest(query="psoriasis", limit=5)

        report = generate_asset_report(session, asset_name="adalimumab")
        # 0.2 base + 0.1 (endpoints present) = 0.3
        assert report.confidence.confidence_score == pytest.approx(0.3)
        assert "clinicaltrials_gov" in report.confidence.data_sources_used

    def test_report_no_trials_found(self, session):
        """Report for an unknown asset should show 0 trials and base confidence."""
        from tycho_launch.reporting.asset_report import generate_asset_report

        report = generate_asset_report(session, asset_name="unknowndrug999")
        assert report.linked_trials_count == 0
        assert report.confidence.confidence_score == pytest.approx(0.2)
