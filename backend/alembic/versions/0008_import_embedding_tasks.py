"""Persist the idempotency key for each imported batch.

Revision ID: 0008_import_embedding_tasks
Revises: 0007_paper_question_snapshots
"""

import sqlalchemy as sa

from alembic import op

revision = "0008_import_embedding_tasks"
down_revision = "0007_paper_question_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("background_tasks", sa.Column("idempotency_key", sa.String(69)))
    op.create_index(
        "ux_background_tasks_owner_idempotency_key",
        "background_tasks",
        ["created_by", "idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ux_background_tasks_owner_idempotency_key", table_name="background_tasks")
    op.drop_column("background_tasks", "idempotency_key")
