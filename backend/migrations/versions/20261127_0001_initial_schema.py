"""Initial LibriX 4-schema database tables.

Revision ID: 20261127_0001
Revises:
Create Date: 2026-11-27 09:00:00
"""
from __future__ import annotations

from alembic import op
from sqlalchemy import text

import backend.app.models  # noqa: F401
from backend.app.database import Base

revision = "20261127_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for schema_name in ("operations", "streaming", "analytics", "ml"):
            bind.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"))
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
