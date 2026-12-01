"""Preserve structured question content and media references on papers.

Revision ID: 0007_paper_question_snapshots
Revises: 0006_question_knowledge_unique_and_media_integrity
"""

import sqlalchemy as sa

from alembic import op

revision = "0007_paper_question_snapshots"
down_revision = "0006_question_knowledge_unique_and_media_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("paper_questions", sa.Column("details_snapshot", sa.JSON(), nullable=True))
    op.create_table(
        "paper_question_media",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("paper_question_id", sa.Integer(), nullable=False),
        sa.Column("media_id", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(512), nullable=False),
        sa.Column("usage_type", sa.String(16), nullable=True),
        sa.Column("alt_text", sa.String(255), nullable=True),
        sa.ForeignKeyConstraint(["paper_question_id"], ["paper_questions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["media_id"], ["media_resource.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_paper_question_media_paper_question_id", "paper_question_media", ["paper_question_id"])
    op.create_index("ix_paper_question_media_media_id", "paper_question_media", ["media_id"])


def downgrade() -> None:
    op.drop_table("paper_question_media")
    op.drop_column("paper_questions", "details_snapshot")
