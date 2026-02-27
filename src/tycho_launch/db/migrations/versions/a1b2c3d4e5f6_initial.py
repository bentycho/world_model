"""Initial schema – all Stage 1 entities.

Revision ID: a1b2c3d4e5f6
Revises:
Create Date: 2024-01-01 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # source_documents
    op.create_table(
        "source_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("source_url", sa.Text, nullable=True),
        sa.Column("retrieved_at", sa.DateTime, nullable=False),
        sa.Column("raw_json", sa.JSON, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # ingestion_runs
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("started_at", sa.DateTime, nullable=False),
        sa.Column("completed_at", sa.DateTime, nullable=True),
        sa.Column("number_fetched", sa.Integer, nullable=False, server_default="0"),
        sa.Column("number_created", sa.Integer, nullable=False, server_default="0"),
        sa.Column("number_updated", sa.Integer, nullable=False, server_default="0"),
        sa.Column("errors_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )

    # therapeutic_areas
    op.create_table(
        "therapeutic_areas",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False, unique=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # indications
    op.create_table(
        "indications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("therapeutic_area_id", sa.String(36), sa.ForeignKey("therapeutic_areas.id"), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # diseases
    op.create_table(
        "diseases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("indication_id", sa.String(36), sa.ForeignKey("indications.id"), nullable=True),
        sa.Column("icd_code", sa.String(32), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # companies
    op.create_table(
        "companies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False, unique=True),
        sa.Column("hq_country", sa.String(64), nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # mechanisms_of_action
    op.create_table(
        "mechanisms_of_action",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False, unique=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # assets
    op.create_table(
        "assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("company_id", sa.String(36), sa.ForeignKey("companies.id"), nullable=True),
        sa.Column("mechanism_of_action_id", sa.String(36), sa.ForeignKey("mechanisms_of_action.id"), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # clinical_trials
    op.create_table(
        "clinical_trials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("nct_id", sa.String(32), nullable=False, unique=True),
        sa.Column("title", sa.Text, nullable=True),
        sa.Column("status", sa.String(64), nullable=True),
        sa.Column("phase", sa.String(64), nullable=True),
        sa.Column("conditions", sa.JSON, nullable=True),
        sa.Column("interventions", sa.JSON, nullable=True),
        sa.Column("sponsor", sa.String(256), nullable=True),
        sa.Column("start_date", sa.String(32), nullable=True),
        sa.Column("completion_date", sa.String(32), nullable=True),
        sa.Column("source_document_id", sa.String(36), sa.ForeignKey("source_documents.id"), nullable=True),
        sa.Column("ingestion_run_id", sa.String(36), sa.ForeignKey("ingestion_runs.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_clinical_trials_nct_id", "clinical_trials", ["nct_id"])

    # endpoints
    op.create_table(
        "endpoints",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("clinical_trial_id", sa.String(36), sa.ForeignKey("clinical_trials.id"), nullable=False),
        sa.Column("endpoint_type", sa.String(32), nullable=False),
        sa.Column("measure", sa.Text, nullable=True),
        sa.Column("time_frame", sa.String(256), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    # entity_aliases
    op.create_table(
        "entity_aliases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False),
        sa.Column("alias", sa.String(512), nullable=False),
        sa.Column("source", sa.String(128), nullable=True),
        sa.Column("confidence_score", sa.Float, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("entity_aliases")
    op.drop_index("ix_clinical_trials_nct_id", table_name="clinical_trials")
    op.drop_table("endpoints")
    op.drop_table("clinical_trials")
    op.drop_table("assets")
    op.drop_table("mechanisms_of_action")
    op.drop_table("companies")
    op.drop_table("diseases")
    op.drop_table("indications")
    op.drop_table("therapeutic_areas")
    op.drop_table("ingestion_runs")
    op.drop_table("source_documents")
