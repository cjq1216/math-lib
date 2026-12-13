"""0010、0011 共用的题库写入规则，独立于业务 ORM。"""

import hashlib
import json
import logging

import sqlalchemy as sa

from app.curriculum_v0009 import curriculum_levels

SCORES = {"choice_single": 3, "choice_multi": 4, "judge": 2, "fill": 3, "solution": 6, "proof": 8}


def _checksum(stem, options):
    # 固定迁移时的题库去重算法，不依赖今后 API 实现的变化。
    values = [s.strip() for s in options or [] if s.strip()]
    content = f"{stem.strip()}|{json.dumps(values, ensure_ascii=False)}"
    return hashlib.sha256(content.encode()).hexdigest()


def _compatible_points(connection, levels):
    rows = connection.execute(sa.text(
        "SELECT id, code, name, parent_id, grade, semester FROM knowledge_points "
        "WHERE is_active IS TRUE AND subject = 'math' AND code LIKE 'CN-M%'"
    ))
    points = {row.code: row for row in rows}
    ids = {}
    for depth, level in enumerate(levels):
        for expected in level:
            code = expected["code"]
            row = points.get(code)
            if not row or row.grade != expected["grade"] or row.semester != expected["semester"]:
                continue
            if depth == 0:
                if row.parent_id is not None:
                    continue
            elif row.parent_id is None or row.parent_id != ids.get(code.rsplit("-", 1)[0]):
                continue
            # 校本同码考点可能已改为其他内容，不冒险贴错标签。
            if depth == 3 and row.name != expected["name"]:
                continue
            ids[code] = row.id
    return ids


def seed_questions(connection, prefix, title, entries):
    levels = curriculum_levels()
    ids = _compatible_points(connection, levels)
    leaves = {point["code"]: point for point in levels[3]}
    books = {book["code"]: book["name"] for book in levels[0]}
    questions = sa.table(
        "questions", sa.column("id", sa.Integer), sa.column("source_id", sa.Integer),
        sa.column("source_question_no", sa.String), sa.column("stem", sa.Text),
        sa.column("options", sa.JSON(none_as_null=True)), sa.column("question_type", sa.String),
        sa.column("difficulty", sa.Integer), sa.column("total_score", sa.Float),
        sa.column("answer", sa.Text), sa.column("analysis", sa.Text), sa.column("tags", sa.JSON),
        sa.column("checksum", sa.String), sa.column("is_active", sa.Boolean),
        sa.column("is_verified", sa.Boolean),
    )
    sources = sa.table(
        "sources", sa.column("id", sa.Integer), sa.column("title", sa.String),
        sa.column("source_type", sa.String), sa.column("parse_status", sa.String),
        sa.column("total_questions", sa.Integer), sa.column("accepted_questions", sa.Integer),
    )
    links = sa.table(
        "question_knowledge", sa.column("question_id", sa.Integer),
        sa.column("knowledge_point_id", sa.Integer), sa.column("is_primary", sa.Boolean),
        sa.column("weight", sa.Float),
    )
    # 包含停用题。稳定题号保护教师改写的题面，校验和保护已有的同题。
    q = questions.c
    numbers = set(connection.scalars(sa.select(q.source_question_no).where(
        q.source_question_no.like(f"{prefix}-%")
    )))
    pending = {}
    point_ids = {}
    skipped = 0
    for key, item in entries:
        number = f"{prefix}-{key}"
        if number in numbers:
            continue
        codes = item.get("points", [key])
        primary = leaves[codes[0]]
        if any(k not in ids for k in codes):
            skipped += 1
            continue
        options = item.get("options")
        checksum = _checksum(item["stem"], options)
        mixed = len(codes) > 1
        kind = item["type"]
        pending[checksum] = dict(
            source_question_no=number, checksum=checksum, stem=item["stem"], options=options,
            question_type=kind.upper(), difficulty=item["difficulty"],
            total_score=12 if mixed else SCORES[kind], answer=item["answer"],
            analysis=item["analysis"], is_active=True, is_verified=False,
            tags=[*item.get("tags", ["初始题库", "综合题" if mixed else "考点例题"]), books[codes[0][:6]], primary["chapter"]],
        )
        point_ids[number] = [ids[k] for k in codes]
    if skipped:
        logging.getLogger("alembic.runtime.migration").warning(
            "校本目录与标准考点不匹配，跳过 %d 道初始题", skipped,
        )
    if not pending:
        return
    for checksum in connection.scalars(sa.select(q.checksum).where(q.checksum.in_(pending.keys()))):
        pending.pop(checksum, None)
    for row in connection.execute(sa.select(q.stem, q.options).where(q.checksum.is_(None))):
        pending.pop(_checksum(row.stem, row.options), None)
    if not pending:
        return

    source_id = connection.scalar(sources.insert().values(
        title=title, source_type="AI_GENERATED", parse_status="done",
        total_questions=len(pending), accepted_questions=len(pending),
    ).returning(sources.c.id))
    rows = connection.execute(
        questions.insert().values(source_id=source_id).returning(q.id, q.source_question_no),
        list(pending.values()),
    )
    associations = []
    for question_id, number in rows:
        targets = point_ids[number]
        for index, kp_id in enumerate(targets):
            weight = 1.0 if len(targets) == 1 else (0.6 if index == 0 else 0.4 / (len(targets) - 1))
            associations.append(dict(question_id=question_id, knowledge_point_id=kp_id,
                                     is_primary=index == 0, weight=weight))
    connection.execute(links.insert(), associations)
