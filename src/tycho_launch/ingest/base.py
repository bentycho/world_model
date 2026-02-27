"""Abstract base class for ingestion pipelines."""

from __future__ import annotations

from abc import ABC, abstractmethod

from sqlalchemy.orm import Session

from tycho_launch.db.models import IngestionRun


class BaseIngester(ABC):
    """All ingesters must implement this interface."""

    source_name: str = "unknown"

    def __init__(self, session: Session) -> None:
        self.session = session

    @abstractmethod
    def ingest(self, **kwargs) -> IngestionRun:
        """Execute the ingestion pipeline and return the IngestionRun record."""
        ...
