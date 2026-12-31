"""Persist classroom uploads without relying on a writable application directory."""
from alembic import op

revision = "0007_resource_content"
down_revision = "0006_material_mapping"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The baseline creates tables from current metadata on fresh installations.
    op.execute("ALTER TABLE resources ADD COLUMN IF NOT EXISTS file_content BYTEA")


def downgrade() -> None:
    # Preserve uploads when rolling back application code.
    pass
