"""Allow syllabus scans to register fine-grained topics under each unit.

Revision ID: 0003_syllabus_topics
Revises: 0002_hardening_indexes
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op

revision = "0003_syllabus_topics"
down_revision = "0002_hardening_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE topic_kind ADD VALUE IF NOT EXISTS 'TOPIC'")


def downgrade() -> None:
    # PostgreSQL enum values cannot be removed safely in place. The unused value
    # remains available after downgrade; application downgrade is intentionally
    # not destructive to registered syllabus data.
    pass
