"""Seed original worked examples and multi-topic problems for the 0009 curriculum."""

from alembic import op
from app.practice_v0011 import VOLUMES, examples
from app.seed_questions_v0010 import seed_questions

revision = "0010_junior_examples"
down_revision = "0009_junior_math"
branch_labels = None
depends_on = None


def upgrade() -> None:
    entries = (item for volume in (*VOLUMES, "integrated") for item in examples(volume).items())
    seed_questions(op.get_bind(), "JMQ10", "初中数学原创例题与综合题（0010）", entries)


def downgrade() -> None:
    """保留已入库的教师修改、停用状态和历史试卷引用。"""
