"""SQLAlchemy engine and session factory."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from tycho_launch.config import settings

_engines: dict[str, object] = {}


def get_engine(database_url: str | None = None):
    """Create (or reuse) a cached SQLAlchemy engine for *database_url*."""
    url = database_url or settings.DATABASE_URL
    if url not in _engines:
        _engines[url] = create_engine(url, echo=False)
    return _engines[url]


def get_session_factory(database_url: str | None = None):
    """Return a session factory bound to the configured engine."""
    engine = get_engine(database_url)
    return sessionmaker(bind=engine, class_=Session, expire_on_commit=False)


@contextmanager
def get_session(database_url: str | None = None) -> Generator[Session, None, None]:
    """Context manager that yields a database session.

    Commits on clean exit; rolls back and re-raises on exception.

    Usage::

        with get_session() as session:
            session.add(SomeModel(...))
    """
    factory = get_session_factory(database_url)
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
