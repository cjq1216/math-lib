"""Seed the six junior mathematics volumes without replacing school data."""

import sqlalchemy as sa

from alembic import op
from app.curriculum_v0009 import curriculum_levels

revision = "0009_junior_math"
down_revision = "0008_import_embedding_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    points = sa.table(
        "knowledge_points",
        sa.column("id", sa.Integer), sa.column("code", sa.String), sa.column("name", sa.String),
        sa.column("parent_id", sa.Integer), sa.column("grade", sa.Integer),
        sa.column("semester", sa.String), sa.column("chapter", sa.String),
        sa.column("section", sa.String), sa.column("display_order", sa.Integer),
        sa.column("subject", sa.String), sa.column("is_active", sa.Boolean),
    )
    existing = {row.code: row for row in connection.execute(
        sa.select(points).where(points.c.code.like("CN-M%"))
    )}
    ids = {}
    for depth, level in enumerate(curriculum_levels()):
        batch = []
        for row in level:
            code = row["code"]
            parent_id = ids.get(code.rsplit("-", 1)[0]) if depth else None
            if depth and parent_id is None:
                continue
            current = existing.get(code)
            if current is not None:
                # 保留已有名称、排序、停用和移动结果。冲突分支不得挂到无关节点下。
                if (current.is_active and current.subject == "math" and current.grade == row["grade"]
                        and current.semester == row["semester"] and current.parent_id == parent_id):
                    ids[code] = current.id
                continue
            batch.append(dict(row, parent_id=parent_id, subject="math", is_active=True))
        if batch:
            connection.execute(points.insert(), batch)
            if depth < 3:
                ids.update(connection.execute(sa.select(points.c.code, points.c.id).where(
                    points.c.code.in_([row["code"] for row in batch])
                )).all())


def downgrade() -> None:
    """目录升级后即为可编辑业务数据。旧版表结构相同，回退时保留引用和修改。"""
