"""ClinicalTrials.gov v2 API ingestion pipeline.

Fetches studies matching a text query, stores the raw payload as a
SourceDocument, then upserts ClinicalTrial and Endpoint rows.

Idempotency:
    Trials are matched by nct_id (UNIQUE constraint). On duplicate,
    all mutable fields are updated and updated_at is refreshed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from tycho_launch.db.models import ClinicalTrial, Endpoint, IngestionRun, SourceDocument
from tycho_launch.ingest.base import BaseIngester

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"


# ---------------------------------------------------------------------------
# Pydantic models for ClinicalTrials.gov v2 API response
# ---------------------------------------------------------------------------

class _AliasModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class IdentificationModule(_AliasModel):
    nct_id: str = Field(alias="nctId", default="")
    brief_title: str = Field(alias="briefTitle", default="")


class DateStruct(_AliasModel):
    date: str = Field(default="")


class StatusModule(_AliasModel):
    overall_status: str = Field(alias="overallStatus", default="")
    start_date_struct: DateStruct | None = Field(alias="startDateStruct", default=None)
    completion_date_struct: DateStruct | None = Field(alias="completionDateStruct", default=None)


class DesignModule(_AliasModel):
    phases: list[str] = Field(default_factory=list)


class ConditionsModule(_AliasModel):
    conditions: list[str] = Field(default_factory=list)


class Intervention(_AliasModel):
    intervention_type: str = Field(alias="interventionType", default="")
    name: str = Field(default="")


class ArmsInterventionsModule(_AliasModel):
    interventions: list[Intervention] = Field(default_factory=list)


class LeadSponsor(_AliasModel):
    name: str = Field(default="")


class SponsorCollaboratorsModule(_AliasModel):
    lead_sponsor: LeadSponsor = Field(alias="leadSponsor", default_factory=LeadSponsor)


class Outcome(_AliasModel):
    measure: str = Field(default="")
    time_frame: str = Field(alias="timeFrame", default="")
    description: str = Field(default="")


class OutcomesModule(_AliasModel):
    primary_outcomes: list[Outcome] = Field(alias="primaryOutcomes", default_factory=list)
    secondary_outcomes: list[Outcome] = Field(alias="secondaryOutcomes", default_factory=list)


class ProtocolSection(_AliasModel):
    identification_module: IdentificationModule = Field(alias="identificationModule")
    status_module: StatusModule = Field(alias="statusModule", default_factory=StatusModule)
    design_module: DesignModule = Field(alias="designModule", default_factory=DesignModule)
    conditions_module: ConditionsModule | None = Field(alias="conditionsModule", default=None)
    arms_interventions_module: ArmsInterventionsModule | None = Field(
        alias="armsInterventionsModule", default=None
    )
    sponsor_collaborators_module: SponsorCollaboratorsModule | None = Field(
        alias="sponsorCollaboratorsModule", default=None
    )
    outcomes_module: OutcomesModule | None = Field(alias="outcomesModule", default=None)


class Study(_AliasModel):
    protocol_section: ProtocolSection = Field(alias="protocolSection")


class ClinicalTrialsResponse(_AliasModel):
    studies: list[Study] = Field(default_factory=list)
    total_count: int = Field(alias="totalCount", default=0)


# ---------------------------------------------------------------------------
# Ingester
# ---------------------------------------------------------------------------

class ClinicalTrialsIngester(BaseIngester):
    """Ingests studies from the ClinicalTrials.gov v2 REST API."""

    source_name = "clinicaltrials_gov"

    def __init__(self, session: Session, client: httpx.Client | None = None) -> None:
        super().__init__(session)
        self._client = client  # injected for testing; created lazily otherwise

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=30.0)
        return self._client

    # ------------------------------------------------------------------
    def ingest(self, query: str, limit: int = 10, **kwargs) -> IngestionRun:  # type: ignore[override]
        """Fetch trials matching *query* and upsert into the database.

        Parameters
        ----------
        query:  Full-text search query (passed as ``query.term``).
        limit:  Maximum number of studies to fetch (``pageSize``).
        """
        run = IngestionRun(
            source_name=self.source_name,
            started_at=datetime.utcnow(),
            status="running",
            number_fetched=0,
            number_created=0,
            number_updated=0,
            errors_count=0,
        )
        self.session.add(run)
        self.session.flush()

        try:
            raw_data, source_url = self._fetch(query, limit)
            source_doc = self._store_source_document(raw_data, source_url)

            ct_response = ClinicalTrialsResponse.model_validate(raw_data)
            run.number_fetched = len(ct_response.studies)

            for study in ct_response.studies:
                try:
                    self._process_study(study, source_doc, run)
                except Exception:
                    run.errors_count += 1

            run.status = "completed"
            run.completed_at = datetime.utcnow()
            self.session.commit()

        except Exception as exc:
            run.status = "failed"
            run.errors_count += 1
            run.completed_at = datetime.utcnow()
            self.session.commit()
            raise RuntimeError(f"Ingestion failed: {exc}") from exc

        return run

    # ------------------------------------------------------------------
    def _fetch(self, query: str, limit: int) -> tuple[dict[str, Any], str]:
        params: dict[str, Any] = {
            "query.term": query,
            "pageSize": limit,
            "format": "json",
        }
        response = self.client.get(BASE_URL, params=params)
        response.raise_for_status()
        return response.json(), str(response.url)

    def _store_source_document(
        self, raw_data: dict[str, Any], source_url: str
    ) -> SourceDocument:
        doc = SourceDocument(
            source_name=self.source_name,
            source_url=source_url,
            retrieved_at=datetime.utcnow(),
            raw_json=raw_data,
        )
        self.session.add(doc)
        self.session.flush()
        return doc

    def _process_study(
        self, study: Study, source_doc: SourceDocument, run: IngestionRun
    ) -> None:
        proto = study.protocol_section
        nct_id = proto.identification_module.nct_id
        if not nct_id:
            run.errors_count += 1
            return

        # Build field values
        conditions: list[str] = (
            proto.conditions_module.conditions if proto.conditions_module else []
        )
        interventions: list[str] = []
        if proto.arms_interventions_module:
            interventions = [
                iv.name
                for iv in proto.arms_interventions_module.interventions
                if iv.name
            ]

        phases = proto.design_module.phases if proto.design_module else []
        phase = ", ".join(phases) if phases else None

        sponsor = ""
        if proto.sponsor_collaborators_module:
            sponsor = proto.sponsor_collaborators_module.lead_sponsor.name

        start_date = (
            proto.status_module.start_date_struct.date
            if proto.status_module.start_date_struct
            else None
        )
        completion_date = (
            proto.status_module.completion_date_struct.date
            if proto.status_module.completion_date_struct
            else None
        )

        existing: ClinicalTrial | None = (
            self.session.query(ClinicalTrial).filter_by(nct_id=nct_id).first()
        )

        if existing:
            existing.title = proto.identification_module.brief_title
            existing.status = proto.status_module.overall_status
            existing.phase = phase
            existing.conditions = conditions
            existing.interventions = interventions
            existing.sponsor = sponsor
            existing.start_date = start_date
            existing.completion_date = completion_date
            existing.source_document_id = source_doc.id
            existing.updated_at = datetime.utcnow()
            run.number_updated += 1
            trial = existing
        else:
            trial = ClinicalTrial(
                nct_id=nct_id,
                title=proto.identification_module.brief_title,
                status=proto.status_module.overall_status,
                phase=phase,
                conditions=conditions,
                interventions=interventions,
                sponsor=sponsor,
                start_date=start_date,
                completion_date=completion_date,
                source_document_id=source_doc.id,
                ingestion_run_id=run.id,
            )
            self.session.add(trial)
            self.session.flush()
            run.number_created += 1

        # Upsert endpoints: delete existing and re-insert
        if proto.outcomes_module:
            self.session.query(Endpoint).filter_by(clinical_trial_id=trial.id).delete()
            for outcome in proto.outcomes_module.primary_outcomes:
                self.session.add(
                    Endpoint(
                        clinical_trial_id=trial.id,
                        endpoint_type="primary",
                        measure=outcome.measure,
                        time_frame=outcome.time_frame,
                        description=outcome.description,
                    )
                )
            for outcome in proto.outcomes_module.secondary_outcomes:
                self.session.add(
                    Endpoint(
                        clinical_trial_id=trial.id,
                        endpoint_type="secondary",
                        measure=outcome.measure,
                        time_frame=outcome.time_frame,
                        description=outcome.description,
                    )
                )
