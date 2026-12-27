"""Add performance indexes for audit trail and agent analytics queries.

Revision ID: 0002_hardening_indexes
Revises: 0001_initial_schema
Create Date: 2026-12-16
"""
from __future__ import annotations

from alembic import op

revision = "0002_hardening_indexes"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_audit_log_created_at ON audit_log (created_at)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_agent_runs_specialist_created ON agent_runs (specialist, created_at)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_agent_runs_specialist_created")
    op.execute("DROP INDEX IF EXISTS ix_audit_log_created_at")
