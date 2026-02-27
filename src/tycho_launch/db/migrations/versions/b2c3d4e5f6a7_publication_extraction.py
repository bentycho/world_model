"""Add publications, trial_publications, and publication_extractions tables.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2025-02-27 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # publications
    op.create_table(
        "publications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("pmid", sa.String(20), nullable=False, unique=True),
        sa.Column("pmc_id", sa.String(20), nullable=True),
        sa.Column("doi", sa.String(256), nullable=True),
        sa.Column("title", sa.Text, nullable=True),
        sa.Column("authors", sa.JSON, nullable=True),
        sa.Column("journal", sa.String(512), nullable=True),
        sa.Column("publication_year", sa.Integer, nullable=True),
        sa.Column("publication_date", sa.String(32), nullable=True),
        sa.Column("abstract", sa.Text, nullable=True),
        sa.Column("full_text", sa.Text, nullable=True),
        sa.Column("has_full_text", sa.Integer, nullable=False, server_default="0"),
        sa.Column("nct_ids_mentioned", sa.JSON, nullable=True),
        sa.Column(
            "source_document_id",
            sa.String(36),
            sa.ForeignKey("source_documents.id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_publications_pmid", "publications", ["pmid"])
    op.create_index("ix_publications_pmc_id", "publications", ["pmc_id"])

    # trial_publications (M2M junction)
    op.create_table(
        "trial_publications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "clinical_trial_id",
            sa.String(36),
            sa.ForeignKey("clinical_trials.id"),
            nullable=False,
        ),
        sa.Column(
            "publication_id",
            sa.String(36),
            sa.ForeignKey("publications.id"),
            nullable=False,
        ),
        sa.Column("relationship_type", sa.String(64), nullable=False, server_default="primary_result"),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index(
        "ix_trial_publications_trial_id", "trial_publications", ["clinical_trial_id"]
    )
    op.create_index(
        "ix_trial_publications_pub_id", "trial_publications", ["publication_id"]
    )

    # publication_extractions
    op.create_table(
        "publication_extractions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "publication_id",
            sa.String(36),
            sa.ForeignKey("publications.id"),
            nullable=False,
        ),
        sa.Column("extraction_model", sa.String(128), nullable=False),
        sa.Column("extraction_version", sa.String(32), nullable=False, server_default="1.0.0"),
        sa.Column("extracted_at", sa.DateTime, nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="success"),
        sa.Column("extracted_data", sa.JSON, nullable=True),
        # Denormalized fields for querying
        sa.Column("molecule_names", sa.JSON, nullable=True),
        sa.Column("indication_name", sa.String(512), nullable=True),
        sa.Column("trial_phase", sa.String(64), nullable=True),
        sa.Column("primary_endpoint_met", sa.Integer, nullable=True),
        sa.Column("has_results", sa.Integer, nullable=False, server_default="0"),
        sa.Column("confidence_score", sa.Float, nullable=True),
        sa.Column("data_completeness", sa.String(32), nullable=True),
        sa.Column("extraction_notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    op.create_index(
        "ix_publication_extractions_pub_id", "publication_extractions", ["publication_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_publication_extractions_pub_id", table_name="publication_extractions")
    op.drop_table("publication_extractions")
    op.drop_index("ix_trial_publications_pub_id", table_name="trial_publications")
    op.drop_index("ix_trial_publications_trial_id", table_name="trial_publications")
    op.drop_table("trial_publications")
    op.drop_index("ix_publications_pmc_id", table_name="publications")
    op.drop_index("ix_publications_pmid", table_name="publications")
    op.drop_table("publications")
