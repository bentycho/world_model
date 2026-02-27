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
