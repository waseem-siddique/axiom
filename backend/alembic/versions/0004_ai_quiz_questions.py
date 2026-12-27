"""Persist AI-authored quiz questions and student answers.

Revision ID: 0004_ai_quiz_questions
Revises: 0003_syllabus_topics
Create Date: 2026-12-17
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_ai_quiz_questions"
down_revision = "0003_syllabus_topics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 builds the baseline from current model metadata, so a fresh database
    # already has these columns. Only add them when upgrading an older schema.
    inspector = sa.inspect(op.get_bind())
    test_columns = {column["name"] for column in inspector.get_columns("periodic_tests")}
    if "questions" not in test_columns:
        op.add_column(
            "periodic_tests",
            sa.Column("questions", postgresql.JSONB(), nullable=False,
                      server_default=sa.text("'[]'::jsonb")),
        )
    result_columns = {column["name"] for column in inspector.get_columns("periodic_test_results")}
    if "answers" not in result_columns:
        op.add_column(
            "periodic_test_results",
            sa.Column("answers", postgresql.JSONB(), nullable=False,
                      server_default=sa.text("'[]'::jsonb")),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    result_columns = {column["name"] for column in inspector.get_columns("periodic_test_results")}
    if "answers" in result_columns:
        op.drop_column("periodic_test_results", "answers")
    test_columns = {column["name"] for column in inspector.get_columns("periodic_tests")}
    if "questions" in test_columns:
        op.drop_column("periodic_tests", "questions")
