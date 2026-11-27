"""SQLAlchemy engine, session factory, and schema-aware Base configuration."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base with naming conventions for predictable Alembic migrations."""

    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def build_engine(database_url: str | None = None):
    """Build SQLAlchemy engine supporting PostgreSQL (with schemas) and SQLite (tests)."""
    settings = get_settings()
    url = database_url or settings.database_url
    kwargs: dict[str, Any] = {"pool_pre_ping": True}

    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        engine = create_engine(url, **kwargs)
        # Flatten PostgreSQL schemas to default schema when running in SQLite unit tests
        engine = engine.execution_options(
            schema_translate_map={
                "operations": None,
                "streaming": None,
                "analytics": None,
                "ml": None,
            }
        )
        return engine

    kwargs["pool_size"] = settings.db_pool_size
    kwargs["max_overflow"] = settings.db_max_overflow
    return create_engine(url, **kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schemas_exist(target_engine=None) -> None:
    """Create the four logical PostgreSQL schemas if connected to Postgres."""
    eng = target_engine or engine
    if eng.dialect.name == "postgresql":
        with eng.begin() as conn:
            for schema_name in ("operations", "streaming", "analytics", "ml"):
                conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"))
