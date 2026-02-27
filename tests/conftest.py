"""Shared pytest fixtures for Tycho Launch tests.

Uses an in-memory SQLite database for fast, isolated unit tests.
JSON columns (stored as TEXT in SQLite) work transparently because
SQLAlchemy's JSON type handles serialisation/deserialisation.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from tycho_launch.db.models import Base


@pytest.fixture(scope="function")
def engine():
    """In-memory SQLite engine with all tables created."""
    eng = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture(scope="function")
def session(engine) -> Session:
    """Database session bound to the in-memory SQLite engine."""
    with Session(engine) as sess:
        yield sess
