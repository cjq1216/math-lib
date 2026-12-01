"""可移植的题目向量存储与同模型流式 Top-K 检索。"""

from __future__ import annotations

import heapq
import math
from typing import Any

from sqlmodel import Session, select

from app.core.config import settings
from app.core.datetime_utils import utc_now
from app.models.question import Question
from app.models.question_embedding import QuestionEmbedding


def cosine_similarity(u: list[float], v: list[float]) -> float:
    """计算两个浮点向量之间的余弦相似度（取值范围 -1.0 到 1.0）。"""
    return _cosine_with_norm(u, math.hypot(*u), v)


def _cosine_with_norm(u: list[float], norm_u: float, v: list[float]) -> float:
    if not norm_u or len(u) != len(v):
        return 0.0
    norm_v = math.hypot(*v)
    if not norm_v:
        return 0.0
    return sum(a * b for a, b in zip(u, v, strict=True)) / (norm_u * norm_v)


def save_question_embedding(
    session: Session,
    question_id: int,
    vector: list[float],
    model_name: str | None = None,
) -> QuestionEmbedding:
    """持久化保存或更新题目的向量数据。"""
    record = session.get(QuestionEmbedding, question_id)
    target_model = model_name or settings.embedding_model

    if record:
        record.embedding = vector
        record.dimensions = len(vector)
        record.model = target_model
        record.updated_at = utc_now()
    else:
        record = QuestionEmbedding(
            question_id=question_id,
            embedding=vector,
            dimensions=len(vector),
            model=target_model,
        )
        session.add(record)

    session.flush()
    return record


def find_similar_questions(
    session: Session,
    target_vector: list[float],
    *,
    model_name: str,
    top_k: int = 5,
    threshold: float = 0.7,
    exclude_question_id: int | None = None,
) -> list[tuple[int, float]]:
    """根据给定的向量在已持久化的题库向量中进行余弦相似度检索。

    返回: [(question_id, similarity_score), ...] 降序排列。
    """
    if not target_vector:
        return []

    stmt = (
        select(QuestionEmbedding.question_id, QuestionEmbedding.embedding)
        .join(Question, Question.id == QuestionEmbedding.question_id)
        .where(
            Question.is_active.is_(True),
            QuestionEmbedding.model == model_name,
            QuestionEmbedding.dimensions == len(target_vector),
        )
        .execution_options(yield_per=64)
    )
    if exclude_question_id is not None:
        stmt = stmt.where(QuestionEmbedding.question_id != exclude_question_id)

    norm = math.hypot(*target_vector)
    # 同分优先较小的题号；仅保留 K 项，不物化全部向量或得分。
    candidates = (
        (score, -question_id)
        for question_id, vector in session.exec(stmt)
        if (score := _cosine_with_norm(target_vector, norm, vector)) >= threshold
    )
    return [(-neg_id, score) for score, neg_id in heapq.nlargest(top_k, candidates)]


def find_similar_by_question_id(
    session: Session,
    question_id: int,
    top_k: int = 5,
    threshold: float = 0.7,
) -> list[dict[str, Any]]:
    """根据指定题目 ID 查找题库中的相似题，包含题目详细信息及相似度。"""
    record = session.get(QuestionEmbedding, question_id)
    if not record or not record.embedding:
        return []

    similar_pairs = find_similar_questions(
        session=session,
        target_vector=record.embedding,
        model_name=record.model,
        top_k=top_k,
        threshold=threshold,
        exclude_question_id=question_id,
    )

    if not similar_pairs:
        return []
    questions = {
        q.id: q for q in session.exec(
            select(Question.id, Question.stem, Question.question_type, Question.difficulty, Question.total_score)
            .where(Question.id.in_([qid for qid, _ in similar_pairs]), Question.is_active.is_(True))
        )
    }
    return [
        {
            "question_id": q.id,
            "similarity": round(similarity, 4),
            "stem": q.stem,
            "question_type": q.question_type.value,
            "difficulty": q.difficulty,
            "total_score": q.total_score,
        }
        for qid, similarity in similar_pairs
        if (q := questions.get(qid)) is not None
    ]
