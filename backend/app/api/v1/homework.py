"""作业下发、名单快照、成绩录入（支持每题明细与对错版）、Excel 导入与自动学情重算。"""

import io
import re
from dataclasses import dataclass
from decimal import Decimal
from math import isclose, isfinite
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.datetime_utils import utc_now
from app.core.dependencies import (
    can_access_class,
    can_access_homework,
    can_access_student,
    get_current_user,
    require_homework_access,
)
from app.models.class_ import Class, ClassStudent
from app.models.homework import (
    Homework,
    HomeworkClass,
    HomeworkQuestionResult,
    HomeworkResult,
    HomeworkStatus,
    HomeworkStudent,
)
from app.models.paper import Paper, PaperQuestion
from app.models.student import Student
from app.models.user import User, UserRole
from app.schemas.common import ImportErrorItem, ImportSummary
from app.schemas.homework import (
    HomeworkCreate,
    HomeworkRead,
    HomeworkResultCreate,
    HomeworkResultRead,
    HomeworkSummary,
    QuestionResultInput,
)
from app.services.analytics_service import recompute_student_stats
from app.services.audit_service import add_audit_event

router = APIRouter()


def _ensure_target_access(
    session: Session,
    current_user: User,
    class_ids: list[int],
    student_ids: list[int],
) -> None:
    forbidden_classes = [
        class_id
        for class_id in class_ids
        if not can_access_class(session, current_user, class_id)
    ]
    forbidden_students = [
        student_id
        for student_id in student_ids
        if not can_access_student(session, current_user, student_id)
    ]
    if forbidden_classes or forbidden_students:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "作业目标包含无权访问的对象",
                "class_ids": forbidden_classes,
                "student_ids": forbidden_students,
            },
        )


def _homework_roster(session: Session, homework: Homework) -> dict[int, int | None]:
    """返回下发时的学生与班级；已保存的空名单同样不可变。"""
    snapshot = dict(session.exec(
        select(HomeworkStudent.student_id, HomeworkStudent.class_id)
        .where(HomeworkStudent.homework_id == homework.id)
    ).all())
    if snapshot or session.exec(
        select(HomeworkClass.id).where(HomeworkClass.homework_id == homework.id)
    ).first() is not None:
        return snapshot
    # 回退兼容尚未生成快照的历史记录
    if homework.class_ids:
        for cid, sid in session.exec(
            select(ClassStudent.class_id, ClassStudent.student_id).where(
                ClassStudent.class_id.in_(homework.class_ids),
                ClassStudent.left_at.is_(None),
            ).order_by(ClassStudent.class_id)
        ):
            snapshot.setdefault(sid, cid)
    for sid in homework.student_ids or []:
        snapshot.setdefault(sid, None)
    return snapshot


def _roster_details(session: Session, homework: Homework) -> list[dict]:
    roster = _homework_roster(session, homework)
    if not roster:
        return []
    students = session.exec(
        select(Student).where(Student.id.in_(roster)).order_by(Student.student_no)
    ).all()
    class_ids = {cid for cid in roster.values() if cid is not None}
    class_names = dict(session.exec(
        select(Class.id, Class.name).where(Class.id.in_(class_ids))
    ).all()) if class_ids else {}
    return [
        {
            "student_id": student.id,
            "student_no": student.student_no,
            "name": student.name,
            "class_id": roster[student.id],
            "class_name": class_names.get(roster[student.id]),
        }
        for student in students
    ]


def _homework_summary(homework: Homework) -> dict:
    return {
        "id": homework.id,
        "title": homework.title,
        "type": homework.type,
        "status": homework.status,
        "paper_id": homework.paper_id,
        "due_at": homework.due_at,
        "created_at": homework.created_at,
    }


def _result_to_dict(result: HomeworkResult, q_results: list[HomeworkQuestionResult] | None = None) -> dict:
    detail_items = []
    if q_results:
        detail_items = [
            {
                "id": qr.id,
                "paper_question_id": qr.paper_question_id,
                "question_id": qr.question_id,
                "score": qr.score,
                "max_score": qr.max_score,
                "is_correct": qr.is_correct,
                "answer_text": qr.answer_text,
                "time_spent_seconds": qr.time_spent_seconds,
            }
            for qr in q_results
        ]
    return {
        "id": result.id,
        "student_id": result.student_id,
        "total_score": result.total_score,
        "max_score": result.max_score,
        "percentage": result.percentage,
        "time_spent_minutes": result.time_spent_minutes,
        "question_results": detail_items,
    }


@router.post("/", response_model=HomeworkSummary, status_code=status.HTTP_201_CREATED)
def create_homework(
    payload: HomeworkCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """向有权访问的班级/学生下发作业并建立不可变名单快照。"""
    paper = session.get(Paper, payload.paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="试卷不存在")
    class_ids = list(dict.fromkeys(payload.class_ids))
    student_ids = list(dict.fromkeys(payload.student_ids))
    if not class_ids and not student_ids:
        raise HTTPException(status_code=422, detail="至少选择一个班级或学生")
    _ensure_target_access(session, current_user, class_ids, student_ids)

    homework = Homework(
        title=payload.title,
        type=payload.type,
        status=HomeworkStatus.ASSIGNED,
        paper_id=payload.paper_id,
        class_ids=class_ids,
        student_ids=student_ids,
        assigned_at=utc_now(),
        due_at=payload.due_at,
        time_limit_minutes=payload.time_limit_minutes,
        allow_retake=payload.allow_retake,
        notes=payload.notes,
        created_by=current_user.id,
    )
    session.add(homework)
    session.flush()

    # 1. 保存关联班级快照
    for cid in class_ids:
        session.add(HomeworkClass(homework_id=homework.id, class_id=cid))

    # 2. 收集并保存目标学生快照（记录学生下发时所在的班级）
    target_roster: dict[int, int | None] = {}
    if class_ids:
        class_students = session.exec(
            select(ClassStudent.class_id, ClassStudent.student_id).where(
                ClassStudent.class_id.in_(class_ids),
                ClassStudent.left_at.is_(None),
            ).order_by(ClassStudent.class_id)
        )
        for cid, sid in class_students:
            if sid not in target_roster:
                target_roster[sid] = cid
    for sid in student_ids:
        if sid not in target_roster:
            target_roster[sid] = None

    for sid, cid in target_roster.items():
        session.add(
            HomeworkStudent(
                homework_id=homework.id,
                student_id=sid,
                class_id=cid,
            )
        )
    session.flush()

    add_audit_event(
        session,
        action="create",
        resource_type="homework",
        actor=current_user,
        resource_id=homework.id,
        changes={
            "class_ids": class_ids,
            "student_ids": student_ids,
            "total_students_targeted": len(target_roster),
        },
        request=request,
    )
    session.commit()
    return _homework_summary(homework)


@router.get("/", response_model=list[HomeworkSummary])
def list_homework(
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> list[dict]:
    """按当前用户对象权限列出作业。"""
    statement = select(Homework).order_by(Homework.created_at.desc())
    if current_user.role == UserRole.ADMIN:
        items = session.exec(statement.offset(skip).limit(limit)).all()
    else:
        accessible = [
            homework
            for homework in session.exec(statement).all()
            if can_access_homework(session, current_user, homework)
        ]
        items = accessible[skip : skip + limit]
    return [_homework_summary(item) for item in items]


@router.get("/{homework_id}", response_model=HomeworkRead)
def get_homework(
    homework: Annotated[Homework, Depends(require_homework_access)],
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    """读取有权访问的作业、名单快照、试卷题目与已录入成绩。"""
    target_students = _roster_details(session, homework)

    # 2. 试卷题目列表
    paper_questions = session.exec(
        select(PaperQuestion)
        .where(PaperQuestion.paper_id == homework.paper_id)
        .order_by(PaperQuestion.display_order)
    ).all()
    pq_list = [
        {
            "id": pq.id,
            "question_id": pq.question_id,
            "display_order": pq.display_order,
            "score": pq.score,
            "stem_snapshot": pq.stem_snapshot,
            "question_type": None,
        }
        for pq in paper_questions
    ]

    # 3. 成绩汇总与每题明细
    results = session.exec(
        select(HomeworkResult).where(HomeworkResult.homework_id == homework.id)
    ).all()
    res_ids = [r.id for r in results if r.id is not None]
    q_res_by_result_id: dict[int, list[HomeworkQuestionResult]] = {}
    if res_ids:
        all_q_results = session.exec(
            select(HomeworkQuestionResult).where(
                HomeworkQuestionResult.homework_result_id.in_(res_ids)
            )
        ).all()
        for qr in all_q_results:
            q_res_by_result_id.setdefault(qr.homework_result_id, []).append(qr)

    return {
        "id": homework.id,
        "title": homework.title,
        "type": homework.type,
        "status": homework.status,
        "paper_id": homework.paper_id,
        "class_ids": homework.class_ids,
        "student_ids": homework.student_ids,
        "due_at": homework.due_at,
        "results": [
            _result_to_dict(result, q_res_by_result_id.get(result.id, []))
            for result in results
        ],
        "target_students": target_students,
        "paper_questions": pq_list,
    }


@dataclass(slots=True)
class _QuestionGrade:
    question: PaperQuestion
    score: float
    is_correct: bool
    manual_input: QuestionResultInput | None = None


def _paper_max_score(session: Session, paper_id: int, questions: list[PaperQuestion]) -> float:
    if questions:
        return float(sum(Decimal(str(question.score)) for question in questions))
    return session.get(Paper, paper_id).total_score


def _sum_grades(grades: list[_QuestionGrade]) -> float:
    return float(sum(Decimal(str(grade.score)) for grade in grades))


def _find_result(session: Session, homework_id: int, student_id: int) -> HomeworkResult | None:
    return session.exec(
        select(HomeworkResult).where(
            HomeworkResult.homework_id == homework_id,
            HomeworkResult.student_id == student_id,
        )
    ).first()


def _save_result(
    session: Session,
    result: HomeworkResult,
    grades: list[_QuestionGrade],
    total_score: float,
    max_score: float,
    source: str,
    user_id: int,
) -> list[HomeworkQuestionResult]:
    """一次提交替换该生成绩明细，行汇总与学情使用同一份数据。"""
    result.total_score = total_score
    result.max_score = max_score
    result.percentage = (total_score / max_score * 100) if max_score else 0.0
    result.result_detail = None
    result.input_source = source
    result.recorded_by = user_id
    result.updated_at = utc_now()
    if result.id is None:
        session.add(result)
        session.flush()
        previous = {}
    else:
        previous = {
            qr.paper_question_id: qr
            for qr in session.exec(
                select(HomeworkQuestionResult).where(
                    HomeworkQuestionResult.homework_result_id == result.id
                )
            )
        }

    saved = []
    for grade in grades:
        pq = grade.question
        qr = previous.pop(pq.id, None)
        if qr is None:
            qr = HomeworkQuestionResult(
                homework_result_id=result.id,
                paper_question_id=pq.id,
                question_id=pq.question_id,
            )
        qr.score = grade.score
        qr.max_score = pq.score
        qr.is_correct = grade.is_correct
        if grade.manual_input is not None:
            for field in ("answer_text", "time_spent_seconds"):
                if field in grade.manual_input.model_fields_set:
                    setattr(qr, field, getattr(grade.manual_input, field))
        session.add(qr)
        saved.append(qr)
    for obsolete in previous.values():
        session.delete(obsolete)
    return saved


@router.post("/{homework_id}/results", response_model=HomeworkResultRead)
def record_result(
    payload: HomeworkResultCreate,
    request: Request,
    homework: Annotated[Homework, Depends(require_homework_access)],
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """录入作业成绩（支持按题录入与自动汇总），并自动重算学情。"""
    student = session.get(Student, payload.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="学生不存在")
    if student.id not in _homework_roster(session, homework):
        raise HTTPException(status_code=403, detail="该学生不在作业目标名单中")

    paper_questions = session.exec(
        select(PaperQuestion).where(PaperQuestion.paper_id == homework.paper_id)
    ).all()
    max_score = _paper_max_score(session, homework.paper_id, paper_questions)
    grades: list[_QuestionGrade] = []

    if payload.question_results:
        pq_map = {pq.id: pq for pq in paper_questions}

        # 检查是否重复传入同一道试卷题目
        seen_pqs = set()
        for qr in payload.question_results:
            if qr.paper_question_id in seen_pqs:
                raise HTTPException(status_code=422, detail=f"试卷题目 ID {qr.paper_question_id} 重复传入")
            seen_pqs.add(qr.paper_question_id)

            pq = pq_map.get(qr.paper_question_id)
            if pq is None:
                raise HTTPException(
                    status_code=422,
                    detail=f"试卷题目 ID {qr.paper_question_id} 不属于试卷 #{homework.paper_id}",
                )
            if qr.score < 0 or qr.score > pq.score:
                raise HTTPException(
                    status_code=422,
                    detail=f"第 {pq.display_order} 题得分必须在 0 到 {pq.score} 之间",
                )

            is_correct = qr.is_correct if qr.is_correct is not None else (qr.score >= pq.score)
            grades.append(_QuestionGrade(pq, qr.score, is_correct, qr))

        total_score = _sum_grades(grades)
    else:
        if payload.total_score is None:
            raise HTTPException(status_code=422, detail="请填写小题得分或总分")
        if payload.max_score is not None and not isclose(payload.max_score, max_score):
            raise HTTPException(status_code=422, detail=f"满分必须与试卷满分 {max_score} 一致")
        if payload.total_score > max_score:
            raise HTTPException(status_code=422, detail="总分不能超过满分")
        total_score = payload.total_score

    result = _find_result(session, homework.id, student.id)
    action = "update_result" if result else "create_result"
    if result is None:
        result = HomeworkResult(homework_id=homework.id, student_id=student.id)
    result.time_spent_minutes = payload.time_spent_minutes
    if "teacher_comment" in payload.model_fields_set:
        result.teacher_comment = payload.teacher_comment
    saved_q_results = _save_result(session, result, grades, total_score, max_score, "manual", current_user.id)
    session.add(result)
    session.flush()

    # 3. 自动触发学情重算，消除教师手工点重算的负担
    recompute_student_stats(session, student.id)

    add_audit_event(
        session,
        action=action,
        resource_type="homework_result",
        actor=current_user,
        resource_id=result.id,
        changes={
            "homework_id": homework.id,
            "student_id": student.id,
            "total_score": result.total_score,
            "has_question_details": len(saved_q_results) > 0,
        },
        request=request,
    )
    session.commit()
    return _result_to_dict(result, saved_q_results)


def _parse_cell_score(cell_value: object, max_score: float) -> tuple[float, bool]:
    """数字（包括文本格式）按分数解释；明确的对错标记转换为分数。"""
    if isinstance(cell_value, bool):
        return (max_score if cell_value else 0.0), cell_value
    text = str(cell_value).strip().lower()
    if text in {"√", "对", "t", "true", "正确", "pass", "y", "yes"}:
        return max_score, True
    if text in {"×", "错", "f", "false", "错误", "fail", "n", "no", "x"}:
        return 0.0, False
    try:
        score = float(text)
    except ValueError as error:
        raise ValueError(f"无法识别的分数或对错标记: {cell_value}") from error
    if not isfinite(score) or not 0 <= score <= max_score:
        raise ValueError(f"得分必须在 0 到 {max_score} 之间")
    return score, score == max_score


def _has_value(value: object) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


_QUESTION_HEADER = re.compile(r"第\s*(\d+)\s*题(?:\s*[（(][^)）]*[)）])?(?:\s*\[ID:(\d+)])?")


def _import_columns(
    headers: list[str], questions: list[PaperQuestion]
) -> tuple[dict[str, int], dict[int, PaperQuestion]]:
    by_id = {pq.id: pq for pq in questions}
    by_order = {pq.display_order: pq for pq in questions}
    general: dict[str, int] = {}
    graded: dict[int, PaperQuestion] = {}
    seen_ids: set[int] = set()
    for index, header in enumerate(headers):
        if header in {"学号", "姓名", "总分", "用时", "用时(分钟)"}:
            key = "用时" if header == "用时(分钟)" else header
            if key in general:
                raise HTTPException(status_code=400, detail=f"Excel 表头列「{header}」重复")
            general[key] = index
        elif match := _QUESTION_HEADER.fullmatch(header):
            order, question_id = match.groups()
            question = by_id.get(int(question_id)) if question_id else by_order.get(int(order))
            if question is None:
                raise HTTPException(status_code=400, detail=f"Excel 表头列「{header}」不属于本试卷")
            if question.id in seen_ids:
                raise HTTPException(status_code=400, detail=f"Excel 表头重复绑定「{header}」对应的试卷题目")
            graded[index] = question
            seen_ids.add(question.id)
    if not general.keys() >= {"学号", "姓名"}:
        raise HTTPException(status_code=400, detail="Excel 至少需要包含列：学号、姓名")
    if not graded and "总分" not in general:
        raise HTTPException(status_code=400, detail="Excel 至少需要包含一列试卷题目或总分")
    return general, graded


@router.post("/{homework_id}/import-results", response_model=ImportSummary)
def import_results(
    request: Request,
    homework: Annotated[Homework, Depends(require_homework_access)],
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    file: Annotated[UploadFile, File(...)],
) -> ImportSummary:
    """
    Excel 批量导入成绩：
    1. 模板列精确绑定试卷题目（如「第1题」或「第1题(5分)」）；
    2. 同时支持得分数值版与对错版（√/×）；
    3. 幂等 upsert 并保存每题明细；
    4. 导入后自动触发受影响学生的学情重算；
    5. 返回行列级错误摘要。
    """
    file.file.seek(0)
    try:
        workbook = load_workbook(file.file)
    except Exception as error:
        raise HTTPException(status_code=400, detail=f"无法读取 Excel: {error}") from error
    worksheet = workbook.active
    headers = [str(cell.value).strip() if cell.value is not None else "" for cell in worksheet[1]]

    # 加载试卷全部题目
    paper_questions = session.exec(
        select(PaperQuestion)
        .where(PaperQuestion.paper_id == homework.paper_id)
        .order_by(PaperQuestion.display_order)
    ).all()
    max_score = _paper_max_score(session, homework.paper_id, paper_questions)
    columns, col_to_pq = _import_columns(headers, paper_questions)
    roster = _homework_roster(session, homework)
    total_column = columns.get("总分")
    time_column = columns.get("用时")

    created = 0
    updated = 0
    errors: list[ImportErrorItem] = []
    affected_students: set[int] = set()

    for row_index, row in enumerate(
        worksheet.iter_rows(min_row=2, values_only=True), start=2
    ):
        raw_no = row[columns["学号"]]
        raw_name = row[columns["姓名"]]
        raw_total = row[total_column] if total_column is not None else None
        raw_time = row[time_column] if time_column is not None else None
        graded_cells = [(index, pq, row[index]) for index, pq in col_to_pq.items() if _has_value(row[index])]
        if not graded_cells and not _has_value(raw_total) and not _has_value(raw_time):
            # 名单模板常常只填部分学生的成绩，空白成绩行不是错误。
            continue
        if not _has_value(raw_no):
            errors.append(ImportErrorItem(
                row=row_index, column="学号", code="missing_student_no", message="请填写学号",
            ))
            continue
        student_no = str(raw_no).strip()
        student = session.exec(
            select(Student).where(Student.student_no == student_no)
        ).first()
        if student is None:
            errors.append(
                ImportErrorItem(
                    row=row_index,
                    column="学号",
                    code="student_not_found",
                    message=f"学号 {student_no} 不存在",
                )
            )
            continue

        if student.id not in roster:
            errors.append(ImportErrorItem(
                row=row_index, column="学号", code="student_forbidden",
                message="该生不在作业名单快照中",
            ))
            continue
        if raw_name is None or str(raw_name).strip() != student.name:
            errors.append(
                ImportErrorItem(
                    row=row_index,
                    column="姓名",
                    code="student_name_mismatch",
                    message=f"姓名与学号不匹配（填报：{raw_name}，系统：{student.name}）",
                )
            )
            continue

        column = "总分"
        code = "invalid_total_score"
        grades: list[_QuestionGrade] = []
        try:
            if graded_cells:
                code = "invalid_question_score"
                for index, question, value in graded_cells:
                    column = headers[index]
                    score, is_correct = _parse_cell_score(value, question.score)
                    grades.append(_QuestionGrade(question, score, is_correct))
                total_score = _sum_grades(grades)
            elif _has_value(raw_total):
                total_score = float(raw_total)
                if not isfinite(total_score) or not 0 <= total_score <= max_score:
                    raise ValueError(f"总分必须在 0 到 {max_score} 之间")
            else:
                code = "missing_scores"
                raise ValueError("未填写任何小题得分或总分")

            minutes = None
            if _has_value(raw_time):
                code = "invalid_time_spent"
                column = headers[time_column]
                time_value = float(raw_time)
                if not time_value.is_integer() or time_value < 0 or time_value >= 2**63:
                    raise ValueError("用时必须是非负整数")
                minutes = int(time_value)
        except (TypeError, ValueError, OverflowError) as error:
            errors.append(ImportErrorItem(row=row_index, column=column, code=code, message=str(error)))
            continue

        result = _find_result(session, homework.id, student.id)

        if result is None:
            result = HomeworkResult(homework_id=homework.id, student_id=student.id)
            created += 1
        else:
            updated += 1

        if minutes is not None:
            result.time_spent_minutes = minutes
        _save_result(session, result, grades, total_score, max_score, "excel", current_user.id)
        affected_students.add(student.id)

    session.flush()

    # 自动重算所有受影响学生的学情
    for sid in affected_students:
        recompute_student_stats(session, sid)

    add_audit_event(
        session,
        action="import",
        resource_type="homework_result",
        actor=current_user,
        resource_id=homework.id,
        changes={
            "created": created,
            "updated": updated,
            "error_count": len(errors),
            "recomputed_students": len(affected_students),
        },
        request=request,
    )
    session.commit()
    return ImportSummary(created=created, updated=updated, errors=errors)


@router.get("/{homework_id}/template", response_class=StreamingResponse)
def download_result_template(
    homework: Annotated[Homework, Depends(require_homework_access)],
    session: Annotated[Session, Depends(get_session)],
) -> StreamingResponse:
    """下载绑定试卷题目且预填名单快照的成绩录入 Excel 模板。"""
    questions = session.exec(
        select(PaperQuestion)
        .where(PaperQuestion.paper_id == homework.paper_id)
        .order_by(PaperQuestion.display_order)
    ).all()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "成绩录入"

    # 表头设计：学号、姓名、班级、各小题（标明满分）、总分、用时
    headers = ["学号", "姓名", "班级"]
    headers.extend(
        f"第{question.display_order}题({question.score}分) [ID:{question.id}]" for question in questions
    )
    headers.extend(["总分", "用时(分钟)"])
    worksheet.append(headers)

    # 预填目标名单快照中的学生
    for student in _roster_details(session, homework):
        worksheet.append([student["student_no"], student["name"], student["class_name"]])

    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=homework_{homework.id}_template.xlsx"
        },
    )
