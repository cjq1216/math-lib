"""学情分析服务：基于每题明细的掌握度、趋势、薄弱点和针对性出题。"""

import random
from collections import defaultdict
from datetime import datetime
from math import isfinite
from typing import NamedTuple

from sqlalchemy import and_, func, or_
from sqlmodel import Session, select

from app.core.datetime_utils import utc_now
from app.models.analytics import StudentKPStats, WeakPoint
from app.models.class_ import ClassStudent
from app.models.homework import (
    Homework,
    HomeworkClass,
    HomeworkQuestionResult,
    HomeworkResult,
    HomeworkStudent,
)
from app.models.knowledge_point import KnowledgePoint
from app.models.paper import PaperQuestion
from app.models.question import Question, QuestionKnowledge
from app.models.student import Student


class _Attempt(NamedTuple):
    question_id: int
    is_correct: bool
    score_ratio: float


def _legacy_attempts(
    details: list[dict], questions: dict[int, PaperQuestion]
) -> list[_Attempt]:
    """旧成绩没有正规明细时，仅从该成绩所属试卷匹配题目，不使用 JSON 知识点。"""
    attempts = []
    seen = set()
    for item in details:
        if not isinstance(item, dict):
            continue
        qid = item.get("question_id")
        if not isinstance(qid, int) or qid in seen:
            continue
        question = questions.get(qid)
        correct = item.get("is_correct")
        if question is None or not isinstance(correct, bool):
            continue
        try:
            score = float(item.get("score", 0))
        except (ValueError, TypeError, OverflowError):
            continue
        if isfinite(score) and 0 <= score <= question.score:
            attempts.append(_Attempt(qid, correct, score / question.score if question.score else 0.0))
            seen.add(qid)
    return attempts


def recompute_student_stats(session: Session, student_id: int) -> None:
    """
    重算某学生的知识点掌握度、趋势与薄弱点闭环：
    1. 优先从 HomeworkQuestionResult 关联真实题库知识点 QuestionKnowledge（不信任客户端任意输入）；
    2. 计算累计正确率、最近 5 次正确率与趋势（up/down/stable）；
    3. 自动识别薄弱点，并在正确率提升后自动解除（is_resolved = True）；
    4. 刷新 student 表的作业总次数与平均分。
    """
    homework_results = session.exec(
        select(HomeworkResult, Homework.paper_id)
        .join(Homework, Homework.id == HomeworkResult.homework_id)
        .where(HomeworkResult.student_id == student_id)
        .order_by(HomeworkResult.recorded_at, HomeworkResult.id)
    ).all()
    by_result: dict[int, list[_Attempt]] = defaultdict(list)
    if homework_results:
        for qr in session.exec(
            select(HomeworkQuestionResult)
            .join(PaperQuestion, PaperQuestion.id == HomeworkQuestionResult.paper_question_id)
            .where(HomeworkQuestionResult.homework_result_id.in_([hr.id for hr, _ in homework_results]))
            .order_by(PaperQuestion.display_order, PaperQuestion.id)
        ):
            by_result[qr.homework_result_id].append(
                _Attempt(qr.question_id, qr.is_correct, qr.score / qr.max_score if qr.max_score else 0.0)
            )

    legacy_papers = {pid for hr, pid in homework_results if hr.result_detail and hr.id not in by_result}
    if legacy_papers:
        questions_by_paper: dict[int, dict[int, PaperQuestion]] = defaultdict(dict)
        for pq in session.exec(
            select(PaperQuestion).where(PaperQuestion.paper_id.in_(legacy_papers))
        ):
            questions_by_paper[pq.paper_id][pq.question_id] = pq
        for hr, pid in homework_results:
            if hr.result_detail and hr.id not in by_result:
                by_result[hr.id] = _legacy_attempts(hr.result_detail, questions_by_paper[pid])

    qids = {attempt.question_id for attempts in by_result.values() for attempt in attempts}
    q_to_kps: dict[int, list[QuestionKnowledge]] = defaultdict(list)
    weights: dict[int, float] = defaultdict(float)
    if qids:
        for qk in session.exec(select(QuestionKnowledge).where(QuestionKnowledge.question_id.in_(qids))):
            q_to_kps[qk.question_id].append(qk)
            weights[qk.question_id] += qk.weight

    # 按作业首次录入时间聚合；重录已有成绩不改变其作答顺序。
    kp_attempts: dict[int, list[tuple[bool, float, datetime]]] = defaultdict(list)
    score_sum = 0.0
    score_count = 0
    for hr, _ in homework_results:
        if hr.total_score is not None:
            score_sum += hr.total_score
            score_count += 1
        for attempt in by_result.get(hr.id, ()):
            total_weight = weights[attempt.question_id]
            for qk in q_to_kps.get(attempt.question_id, ()):
                weighted_score = attempt.score_ratio * qk.weight / total_weight if total_weight else 0.0
                kp_attempts[qk.knowledge_point_id].append((attempt.is_correct, weighted_score, hr.recorded_at))

    previous_stats = {
        row.knowledge_point_id: row
        for row in session.exec(select(StudentKPStats).where(StudentKPStats.student_id == student_id))
    }
    previous_weak_points = {
        row.knowledge_point_id: row
        for row in session.exec(select(WeakPoint).where(WeakPoint.student_id == student_id))
    }
    now = utc_now()
    for kp_id, attempts in kp_attempts.items():
        total = len(attempts)
        correct = sum(entry[0] for entry in attempts)
        accuracy = correct / total
        recent = attempts[-5:]
        recent_accuracy = sum(entry[0] for entry in recent) / len(recent)
        trend = "stable"
        if total >= 3:
            half = total // 2
            early_correct = sum(entry[0] for entry in attempts[:half])
            diff = (correct - early_correct) / (total - half) - early_correct / half
            if diff >= 0.1:
                trend = "up"
            elif diff <= -0.1:
                trend = "down"

        stats = previous_stats.pop(kp_id, None)
        if stats is None:
            stats = StudentKPStats(student_id=student_id, knowledge_point_id=kp_id)
        stats.total_attempts = total
        stats.correct_count = correct
        stats.accuracy = accuracy
        stats.weighted_score = sum(entry[1] for entry in attempts)
        stats.recent_5_accuracy = recent_accuracy
        stats.trend = trend
        stats.last_practiced_at = attempts[-1][2]
        stats.last_updated_at = now
        session.add(stats)

        if total < 3:
            continue
        remedied = accuracy >= 0.6 or recent_accuracy >= 0.8 or (attempts[-1][0] and attempts[-2][0])
        weak = previous_weak_points.pop(kp_id, None)
        if weak is None:
            if remedied:
                continue
            weak = WeakPoint(student_id=student_id, knowledge_point_id=kp_id)

        weak.accuracy = accuracy
        weak.attempts = total
        weak.updated_at = now
        if remedied:
            if not weak.is_resolved:
                weak.is_resolved = True
                weak.resolved_at = now
        else:
            weak.severity = "high" if accuracy < 0.4 else "medium"
            weak.recommended_practice_count = min(10, max(3, int((1 - accuracy) * 10)))
            weak.is_resolved = False
            weak.resolved_at = None
        session.add(weak)

    for obsolete in previous_stats.values():
        session.delete(obsolete)
    for obsolete in previous_weak_points.values():
        session.delete(obsolete)

    student = session.get(Student, student_id)
    student.total_homework_count = len(homework_results)
    student.average_score = round(score_sum / score_count, 1) if score_count else None
    session.flush()


def get_student_overview(session: Session, student_id: int) -> dict:
    """学生学情概览。"""
    student = session.get(Student, student_id)
    if not student:
        return {"error": "学生不存在"}

    stats = session.exec(
        select(StudentKPStats).where(StudentKPStats.student_id == student_id)
    ).all()

    # 仅展示未攻克的活跃薄弱点
    active_weak_points = session.exec(
        select(WeakPoint)
        .where(WeakPoint.student_id == student_id)
        .where(WeakPoint.is_resolved.is_(False))
        .order_by(WeakPoint.accuracy.asc())
        .limit(5)
    ).all()

    kp_ids = [w.knowledge_point_id for w in active_weak_points]
    kp_stats_map = {s.knowledge_point_id: s for s in stats if s.knowledge_point_id in kp_ids}

    return {
        "student_id": student_id,
        "name": student.name,
        "average_score": student.average_score,
        "total_homework": student.total_homework_count,
        "knowledge_points_practiced": len(stats),
        "weak_points": [
            {
                "kp_id": w.knowledge_point_id,
                "accuracy": w.accuracy,
                "severity": w.severity,
                "trend": kp_stats_map.get(w.knowledge_point_id).trend if kp_stats_map.get(w.knowledge_point_id) else None,
                "recent_5_accuracy": kp_stats_map.get(w.knowledge_point_id).recent_5_accuracy if kp_stats_map.get(w.knowledge_point_id) else None,
            }
            for w in active_weak_points
        ],
    }


def get_student_weak_points(session: Session, student_id: int, top_n: int = 5) -> list[dict]:
    """获取学生薄弱知识点列表（包含已攻克标记与趋势）。"""
    weak_points = session.exec(
        select(WeakPoint)
        .where(WeakPoint.student_id == student_id)
        .order_by(WeakPoint.is_resolved.asc(), WeakPoint.accuracy.asc())
        .limit(top_n)
    ).all()

    stats_map = {
        s.knowledge_point_id: s
        for s in session.exec(
            select(StudentKPStats).where(StudentKPStats.student_id == student_id)
        ).all()
    }

    result = []
    for wp in weak_points:
        kp = session.get(KnowledgePoint, wp.knowledge_point_id)
        st = stats_map.get(wp.knowledge_point_id)
        result.append(
            {
                "kp_id": wp.knowledge_point_id,
                "kp_name": kp.name if kp else None,
                "kp_code": kp.code if kp else None,
                "accuracy": wp.accuracy,
                "severity": wp.severity,
                "attempts": wp.attempts,
                "recommended_practice_count": wp.recommended_practice_count,
                "trend": st.trend if st else None,
                "recent_5_accuracy": st.recent_5_accuracy if st else None,
                "is_resolved": wp.is_resolved,
                "resolved_at": wp.resolved_at,
            }
        )
    return result


def generate_targeted_practice(
    session: Session,
    student_id: int,
    count: int = 5,
    difficulty_min: int = 1,
    difficulty_max: int = 5,
) -> dict:
    """
    基于薄弱知识点选题并严格去重：
    1. 取学生未攻克的活跃薄弱知识点 Top N；
    2. 严格排除该学生已作答过的所有题目（通过 HomeworkQuestionResult 查重）；
    3. 确保薄弱点题目命中率 >= 80%（PRD 验收要求）；
    4. 难度区间严格过滤。
    """
    active_weak_points = session.exec(
        select(WeakPoint)
        .where(WeakPoint.student_id == student_id)
        .where(WeakPoint.is_resolved.is_(False))
        .order_by(WeakPoint.accuracy.asc())
    ).all()

    if not active_weak_points:
        return {"questions": [], "message": "该生暂无可识别的未攻克薄弱知识点"}

    weak_kp_ids = [wp.knowledge_point_id for wp in active_weak_points]

    # 查询该学生所有已作答过的 question_id
    hr_ids = session.exec(
        select(HomeworkResult.id).where(HomeworkResult.student_id == student_id)
    ).all()
    done_question_ids: set[int] = set()
    if hr_ids:
        qr_qids = session.exec(
            select(HomeworkQuestionResult.question_id).where(
                HomeworkQuestionResult.homework_result_id.in_(hr_ids)
            )
        ).all()
        done_question_ids.update(qr_qids)

    # 1. 优先从薄弱知识点中选出未做过的新题
    weak_candidates = session.exec(
        select(Question)
        .join(QuestionKnowledge, QuestionKnowledge.question_id == Question.id)
        .where(QuestionKnowledge.knowledge_point_id.in_(weak_kp_ids))
        .where(Question.is_active.is_(True))
        .where(Question.difficulty >= difficulty_min)
        .where(Question.difficulty <= difficulty_max)
        .where(~Question.id.in_(done_question_ids) if done_question_ids else True)
    ).all()

    # 去重（因为一题可能关联多个薄弱点）
    unique_weak_map = {q.id: q for q in weak_candidates}
    unique_weak_list = list(unique_weak_map.values())

    # 洗牌随机选取
    random.shuffle(unique_weak_list)
    selected: list[Question] = unique_weak_list[:count]

    # 只有补充后仍符合 80% 命中率才加入非薄弱点题目。
    supplemental_count = min(count - len(selected), len(selected) // 4)
    if supplemental_count:
        all_excluded_ids = done_question_ids | {q.id for q in selected}
        supplemental_candidates = list(session.exec(
            select(Question)
            .where(Question.is_active.is_(True))
            .where(Question.difficulty >= difficulty_min)
            .where(Question.difficulty <= difficulty_max)
            .where(~Question.id.in_(all_excluded_ids))
            .limit(supplemental_count * 3)
        ))
        random.shuffle(supplemental_candidates)
        selected.extend(supplemental_candidates[:supplemental_count])

    return {
        "questions": [
            {
                "id": q.id,
                "stem": q.stem,
                "question_type": q.question_type,
                "difficulty": q.difficulty,
            }
            for q in selected
        ],
        "based_on": weak_kp_ids,
        "total": len(selected),
    }


def _class_results(class_id: int):
    # 一个学生可同时在多个班；名单只保存一个班级，次要班级从下发时的成员关系补齐。
    member_at_assignment = (
        select(ClassStudent.id)
        .where(
            ClassStudent.class_id == class_id,
            ClassStudent.student_id == HomeworkResult.student_id,
            ClassStudent.joined_at <= func.coalesce(Homework.assigned_at, Homework.created_at),
            or_(
                ClassStudent.left_at.is_(None),
                ClassStudent.left_at > func.coalesce(Homework.assigned_at, Homework.created_at),
            ),
        ).exists()
    )
    return (
        select(HomeworkResult)
        .join(Homework, Homework.id == HomeworkResult.homework_id)
        .join(HomeworkClass, HomeworkClass.homework_id == Homework.id)
        .join(HomeworkStudent, and_(
            HomeworkStudent.homework_id == Homework.id,
            HomeworkStudent.student_id == HomeworkResult.student_id,
        ))
        .where(
            HomeworkClass.class_id == class_id,
            or_(
                HomeworkStudent.class_id == class_id,
                and_(HomeworkStudent.class_id.is_not(None), member_at_assignment),
            ),
        )
    )


def get_class_ranking(
    session: Session,
    class_id: int,
    homework_id: int | None = None,
) -> list[dict]:
    """单次作业按下发时的班级名单排名，综合排行按在读学生的班级作业平均百分比排名。"""
    if homework_id is not None:
        results = session.exec(
            _class_results(class_id)
            .where(HomeworkResult.homework_id == homework_id, HomeworkResult.percentage.is_not(None))
            .order_by(HomeworkResult.percentage.desc(), HomeworkResult.student_id)
        ).all()
        if not results:
            return []
        students = {
            s.id: s for s in session.exec(select(Student).where(Student.id.in_([r.student_id for r in results])))
        }
        return [
            {
                "rank": idx + 1,
                "student_id": result.student_id,
                "name": students[result.student_id].name,
                "student_no": students[result.student_id].student_no,
                "total_score": result.total_score,
                "max_score": result.max_score,
                "percentage": result.percentage,
            }
            for idx, result in enumerate(results)
        ]

    # 获取班级在读学生名单
    active_students = session.exec(
        select(Student)
        .join(ClassStudent, ClassStudent.student_id == Student.id)
        .where(
            ClassStudent.class_id == class_id,
            ClassStudent.left_at.is_(None),
        )
    ).all()
    active_students = {s.id: s for s in active_students}

    if not active_students:
        return []

    student_scores: dict[int, list[float]] = defaultdict(list)
    for result in session.exec(
        _class_results(class_id)
        .where(HomeworkResult.student_id.in_(active_students), HomeworkResult.percentage.is_not(None))
    ):
        student_scores[result.student_id].append(result.percentage)

    student_avg = []
    for student in active_students.values():
        scores = student_scores.get(student.id)
        student_avg.append((student, sum(scores) / len(scores) if scores else None))
    student_avg.sort(key=lambda row: (row[1] is None, -(row[1] or 0), row[0].student_no))
    return [
        {
            "rank": idx + 1,
            "student_id": student.id,
            "name": student.name,
            "student_no": student.student_no,
            "total_score": round(avg_pct, 1) if avg_pct is not None else None,
            "max_score": 100.0,
            "percentage": round(avg_pct, 1) if avg_pct is not None else None,
        }
        for idx, (student, avg_pct) in enumerate(student_avg)
    ]


def get_class_overview(session: Session, class_id: int) -> dict:
    """班级作业及其历史成绩；学生人数仍展示当前在读人数。"""
    student_count = session.exec(
        select(func.count(ClassStudent.student_id.distinct())).where(
            ClassStudent.class_id == class_id,
            ClassStudent.left_at.is_(None),
        )
    ).one()
    homework_count = session.exec(
        select(func.count(HomeworkClass.id)).where(HomeworkClass.class_id == class_id)
    ).one()
    scores = _class_results(class_id).with_only_columns(HomeworkResult.percentage).subquery()
    average, highest, lowest = session.exec(select(
        func.avg(scores.c.percentage), func.max(scores.c.percentage), func.min(scores.c.percentage)
    )).one()

    return {
        "class_id": class_id,
        "student_count": student_count,
        "total_homework": homework_count,
        "avg_score": round(average, 1) if average is not None else None,
        "max_score": round(highest, 1) if highest is not None else None,
        "min_score": round(lowest, 1) if lowest is not None else None,
    }
