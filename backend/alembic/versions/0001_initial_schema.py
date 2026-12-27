"""Baseline idempotent schema migration covering existing & fresh AXIOM databases.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16
"""
from __future__ import annotations

from alembic import op
from sqlalchemy import text

import app.models  # noqa: F401
from app.db.migrations import STATEMENTS
from app.models import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    for statement in STATEMENTS:
        bind.execute(text(statement))


def downgrade() -> None:
    # Non-destructive by policy (D-hardening): preserve institutional records.
    pass
