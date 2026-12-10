"""Database configuration — SQLAlchemy 2.0.

Phase 0: engine + session + Base + init_db() only. The tables are the
minimal audit tables defined in models.py; analysis columns are added
in Phases 1-2, never claimed before they exist.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

connect_args = {}
if settings.database_url.startswith("sqlite"):
    # SQLite needs this flag for FastAPI's threaded use.
    connect_args = {"check_same_thread": False}

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # Import here so models register on Base before create_all runs.
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
