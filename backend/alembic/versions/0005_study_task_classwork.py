"""Persist interactive guided micro-lesson and mastery check on study tasks.

Revision ID: 0005_study_task_classwork
Revises: 0004_ai_quiz_questions
Create Date: 2026-12-18
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_study_task_classwork"
down_revision = "0004_ai_quiz_questions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("study_tasks")}
    if "classwork_payload" not in columns:
        op.add_column(
            "study_tasks",
            sa.Column(
                "classwork_payload",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("study_tasks")}
    if "classwork_payload" in columns:
        op.drop_column("study_tasks", "classwork_payload")
