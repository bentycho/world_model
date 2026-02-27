"""SQLAlchemy ORM models for Tycho Launch Stage 1.

All tables include:
- UUID primary key (stored as String(36) for cross-DB compatibility)
- created_at / updated_at timestamps
- source provenance via source_document_id FK where applicable
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.utcnow()


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# SourceDocument – raw ingested payload from an external source
# ---------------------------------------------------------------------------
class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    raw_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    # Back-references (optional, for convenience)
    clinical_trials: Mapped[list[ClinicalTrial]] = relationship(
        "ClinicalTrial", back_populates="source_document", foreign_keys="ClinicalTrial.source_document_id"
    )


# ---------------------------------------------------------------------------
# IngestionRun – tracks a single pipeline execution
# ---------------------------------------------------------------------------
class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    number_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    number_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    number_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)

    clinical_trials: Mapped[list[ClinicalTrial]] = relationship(
        "ClinicalTrial", back_populates="ingestion_run"
    )


# ---------------------------------------------------------------------------
# TherapeuticArea
# ---------------------------------------------------------------------------
class TherapeuticArea(Base):
    __tablename__ = "therapeutic_areas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    indications: Mapped[list[Indication]] = relationship("Indication", back_populates="therapeutic_area")


# ---------------------------------------------------------------------------
# Indication
# ---------------------------------------------------------------------------
class Indication(Base):
    __tablename__ = "indications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    therapeutic_area_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("therapeutic_areas.id"), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    therapeutic_area: Mapped[TherapeuticArea | None] = relationship(
        "TherapeuticArea", back_populates="indications"
    )
    diseases: Mapped[list[Disease]] = relationship("Disease", back_populates="indication")


# ---------------------------------------------------------------------------
# Disease
# ---------------------------------------------------------------------------
class Disease(Base):
    __tablename__ = "diseases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    indication_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("indications.id"), nullable=True
    )
    icd_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    indication: Mapped[Indication | None] = relationship("Indication", back_populates="diseases")


# ---------------------------------------------------------------------------
# Company
# ---------------------------------------------------------------------------
class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    hq_country: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    assets: Mapped[list[Asset]] = relationship("Asset", back_populates="company")


# ---------------------------------------------------------------------------
# MechanismOfAction
# ---------------------------------------------------------------------------
class MechanismOfAction(Base):
    __tablename__ = "mechanisms_of_action"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    assets: Mapped[list[Asset]] = relationship("Asset", back_populates="mechanism_of_action")


# ---------------------------------------------------------------------------
# Asset – a drug / biologic / device in development or on market
# ---------------------------------------------------------------------------
class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id"), nullable=True
    )
    mechanism_of_action_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mechanisms_of_action.id"), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    company: Mapped[Company | None] = relationship("Company", back_populates="assets")
    mechanism_of_action: Mapped[MechanismOfAction | None] = relationship(
        "MechanismOfAction", back_populates="assets"
    )


# ---------------------------------------------------------------------------
# ClinicalTrial
# ---------------------------------------------------------------------------
class ClinicalTrial(Base):
    __tablename__ = "clinical_trials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    nct_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phase: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Stored as JSON arrays (list[str])
    conditions: Mapped[Any] = mapped_column(JSON, nullable=True)
    interventions: Mapped[Any] = mapped_column(JSON, nullable=True)
    sponsor: Mapped[str | None] = mapped_column(String(256), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    completion_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    ingestion_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ingestion_runs.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    source_document: Mapped[SourceDocument | None] = relationship(
        "SourceDocument",
        back_populates="clinical_trials",
        foreign_keys=[source_document_id],
    )
    ingestion_run: Mapped[IngestionRun | None] = relationship(
        "IngestionRun", back_populates="clinical_trials"
    )
    endpoints: Mapped[list[Endpoint]] = relationship(
        "Endpoint", back_populates="clinical_trial", cascade="all, delete-orphan"
    )
    publications: Mapped[list[TrialPublication]] = relationship(
        "TrialPublication", back_populates="clinical_trial", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# Endpoint – trial outcome measure
# ---------------------------------------------------------------------------
class Endpoint(Base):
    __tablename__ = "endpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    clinical_trial_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinical_trials.id"), nullable=False
    )
    endpoint_type: Mapped[str] = mapped_column(String(32), nullable=False)  # primary | secondary
    measure: Mapped[str | None] = mapped_column(Text, nullable=True)
    time_frame: Mapped[str | None] = mapped_column(String(256), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    clinical_trial: Mapped[ClinicalTrial] = relationship(
        "ClinicalTrial", back_populates="endpoints"
    )


# ---------------------------------------------------------------------------
# EntityAlias – minimal entity resolution support
# ---------------------------------------------------------------------------
class EntityAlias(Base):
    __tablename__ = "entity_aliases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)  # e.g. "Asset", "Company"
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    alias: Mapped[str] = mapped_column(String(512), nullable=False)
    source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)


# ---------------------------------------------------------------------------
# Publication – a scientific paper from PubMed / PMC
# ---------------------------------------------------------------------------
class Publication(Base):
    """A scientific paper retrieved from PubMed or PubMed Central.

    Text content is stored here so extraction can run offline against the DB.
    full_text is populated only for open-access PMC articles.
    """

    __tablename__ = "publications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    pmid: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    pmc_id: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    doi: Mapped[str | None] = mapped_column(String(256), nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    authors: Mapped[Any] = mapped_column(JSON, nullable=True)        # list[str]
    journal: Mapped[str | None] = mapped_column(String(512), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    publication_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    has_full_text: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)  # 0/1
    # NCT IDs explicitly mentioned in the paper (from text parsing or PubMed metadata)
    nct_ids_mentioned: Mapped[Any] = mapped_column(JSON, nullable=True)  # list[str]
    source_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_documents.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    trial_links: Mapped[list[TrialPublication]] = relationship(
        "TrialPublication", back_populates="publication", cascade="all, delete-orphan"
    )
    extractions: Mapped[list[PublicationExtraction]] = relationship(
        "PublicationExtraction", back_populates="publication", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# TrialPublication – M2M between ClinicalTrial and Publication
# ---------------------------------------------------------------------------
class TrialPublication(Base):
    """Links a ClinicalTrial to a Publication with a relationship type."""

    __tablename__ = "trial_publications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    clinical_trial_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("clinical_trials.id"), nullable=False, index=True
    )
    publication_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("publications.id"), nullable=False, index=True
    )
    # e.g. "primary_result", "secondary_analysis", "protocol", "subgroup"
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False, default="primary_result")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)

    clinical_trial: Mapped[ClinicalTrial] = relationship(
        "ClinicalTrial", back_populates="publications"
    )
    publication: Mapped[Publication] = relationship(
        "Publication", back_populates="trial_links"
    )


# ---------------------------------------------------------------------------
# PublicationExtraction – Claude-extracted structured data from a publication
# ---------------------------------------------------------------------------
class PublicationExtraction(Base):
    """Stores the result of running the Claude extraction pipeline on a Publication.

    extracted_data holds the full PublicationExtractionResult JSON.
    Key fields are also denormalized (molecule_names, indication_name, etc.)
    for direct SQL querying without JSON parsing.
    """

    __tablename__ = "publication_extractions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    publication_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("publications.id"), nullable=False, index=True
    )
    extraction_model: Mapped[str] = mapped_column(String(128), nullable=False)
    extraction_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    extracted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    # Full structured result from Claude
    extracted_data: Mapped[Any] = mapped_column(JSON, nullable=True)
    # Denormalized key fields for querying
    molecule_names: Mapped[Any] = mapped_column(JSON, nullable=True)       # list[str]
    indication_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    trial_phase: Mapped[str | None] = mapped_column(String(64), nullable=True)
    primary_endpoint_met: Mapped[bool | None] = mapped_column(Integer, nullable=True)  # 0/1/None
    has_results: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_completeness: Mapped[str | None] = mapped_column(String(32), nullable=True)
    extraction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_now, onupdate=_now
    )

    publication: Mapped[Publication] = relationship(
        "Publication", back_populates="extractions"
    )
