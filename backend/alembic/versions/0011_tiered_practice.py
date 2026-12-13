"""为各末级考点新增基础、提高、拓展三层练习。"""

from alembic import op
from app.practice_v0011 import LEVELS, VOLUMES, exercises
from app.seed_questions_v0010 import seed_questions

revision = "0011_tiered_practice"
down_revision = "0010_junior_examples"
branch_labels = None
depends_on = None


def _entries():
    for volume in VOLUMES:
        for code, items in exercises(volume).items():
            for index, (level, item) in enumerate(zip(LEVELS, items, strict=True)):
                yield f"{code}-{index + 1}", {
                    **item, "type": "solution", "difficulty": (2, 3, 4)[index],
                    "points": [code], "tags": ["分层练习", level],
                }


def upgrade() -> None:
    seed_questions(op.get_bind(), "JMQ11", "初中数学分层练习（0011）", _entries())


def downgrade() -> None:
    """保留已入库的教师修改、停用状态和历史试卷引用。"""
