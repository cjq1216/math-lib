"""知识点层级约束与批量写入。事务及审计由调用方管理。"""

from collections import defaultdict
from typing import NamedTuple

from fastapi import HTTPException
from sqlalchemy import insert, update
from sqlmodel import Session, select

from app.core.datetime_utils import utc_now
from app.models.knowledge_point import KnowledgePoint
from app.schemas.knowledge import KnowledgeImportItem

MAX_TREE_DEPTH = 6


class Branch(NamedTuple):
    parent_id: int | None
    grade: int | None
    subject: str
    active: bool


def _validate(branches: dict[int | None, Branch], changed: set[int | None]) -> None:
    # 移动整棵子树时，未出现在请求中的后代也可能超深或跨年级。
    children = defaultdict(list)
    for key, branch in branches.items():
        if branch.parent_id is not None and branch.active:
            children[branch.parent_id].append(key)
    pending = list(changed)
    visited = set()
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        pending.extend(children[key])
        path = {key}
        node = branches[key]
        while node.parent_id is not None:
            if node.parent_id in path:
                detail = "知识点不能以自身为父节点" if len(path) == 1 else "知识点存在循环引用"
                raise HTTPException(422, detail)
            parent = branches.get(node.parent_id)
            if parent is None or not parent.active:
                raise HTTPException(422, "父知识点不存在或已停用")
            if node.subject != parent.subject:
                raise HTTPException(422, "父子知识点学科不一致")
            if node.grade is not None and parent.grade is not None and node.grade != parent.grade:
                raise HTTPException(422, "父子知识点年级不一致")
            path.add(node.parent_id)
            if len(path) > MAX_TREE_DEPTH:
                raise HTTPException(422, f"知识点树最大允许深度为 {MAX_TREE_DEPTH} 层")
            node = parent


def validate_move(session: Session, kp_id: int | None, branch: Branch) -> None:
    if kp_id is None and branch.parent_id is None:
        return
    kp = KnowledgePoint
    rows = session.exec(select(kp.id, kp.parent_id, kp.grade, kp.subject, kp.is_active))
    branches = {key: Branch(parent, grade, subject, active) for key, parent, grade, subject, active in rows}
    # 尚未入库的节点以 None 标记，不会和已有的整数主键冲突。
    branches[kp_id] = branch
    _validate(branches, {kp_id})


def import_catalog(session: Session, items: list[KnowledgeImportItem]) -> None:
    """先分配本库 ID，再按最终关系校验。来源库的 ID 不能覆盖 parent_code。"""
    if len({item.code for item in items}) != len(items):
        raise HTTPException(422, "导入数据存在重复的知识点编码")
    existing = {kp.code: kp for kp in session.exec(select(KnowledgePoint))}
    ids = {code: kp.id for code, kp in existing.items()}
    new_rows = [
        item.model_dump(exclude={"parent_code", "parent_id"})
        for item in items if item.code not in existing
    ]
    if new_rows:
        table = KnowledgePoint.__table__
        result = session.connection().execute(
            insert(table).returning(table.c.code, table.c.id), new_rows
        )
        ids.update(result.tuples().all())

    branches = {
        kp.id: Branch(kp.parent_id, kp.grade, kp.subject, kp.is_active)
        for kp in existing.values()
    }
    existing_ids = set(branches)
    for item in items:
        parent_id = item.parent_id
        if item.parent_code is not None:
            parent_id = ids.get(item.parent_code)
            if parent_id is None:
                raise HTTPException(422, f"未找到父知识点 {item.parent_code}")
        elif parent_id is not None and parent_id not in existing_ids:
            raise HTTPException(422, "父知识点不存在，请用 parent_code 关联跨库数据")
        branches[ids[item.code]] = Branch(parent_id, item.grade, item.subject, True)
    _validate(branches, {ids[item.code] for item in items})

    now = utc_now()
    links = []
    for item in items:
        key = ids[item.code]
        parent_id = branches[key].parent_id
        kp = existing.get(item.code)
        if kp is None:
            if parent_id is not None:
                links.append({"id": key, "parent_id": parent_id})
            continue
        for field, value in item.model_dump(exclude={"parent_code", "parent_id"}).items():
            setattr(kp, field, value)
        kp.parent_id = parent_id
        kp.is_active = True
        kp.updated_at = now
    if links:
        session.execute(update(KnowledgePoint), links)
