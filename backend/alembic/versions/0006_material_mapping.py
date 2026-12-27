"""Store content-mapped unit and topic metadata on uploaded classroom resources.

Revision ID: 0006_material_mapping
Revises: 0005_study_task_classwork
Create Date: 2026-12-18
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_material_mapping"
down_revision = "0005_study_task_classwork"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("resources")}
    if "material_meta" not in columns:
        op.add_column(
            "resources",
            sa.Column(
                "material_meta",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("resources")}
    if "material_meta" in columns:
        op.drop_column("resources", "material_meta")
