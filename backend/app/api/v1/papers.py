"""试卷 CRUD、智能组卷、题目微调与真实文件导出路由。"""

from collections import defaultdict
from decimal import Decimal
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import or_, update
from sqlmodel import Session, func, select

from app.core.database import get_session
from app.core.datetime_utils import utc_now
from app.core.dependencies import get_current_user
from app.models.homework import Homework, HomeworkStatus
from app.models.paper import Paper, PaperQuestion, PaperQuestionMedia, PaperStatus
from app.models.question import Question, QuestionKnowledge, QuestionType
from app.models.user import User
from app.schemas.common import IdResponse, OkResponse
from app.schemas.paper import (
    PaperCreate,
    PaperGenerateRequest,
    PaperGenerateResponse,
    PaperQuestionAddRequest,
    PaperQuestionRead,
    PaperQuestionReplaceRequest,
    PaperQuestionsReorderRequest,
    PaperQuestionUpdatePayload,
    PaperRead,
    PaperSummary,
)
from app.services.audit_service import add_audit_event
from app.services.diagrams import diagram_url
from app.services.paper_exporter import export_docx, export_markdown
from app.services.paper_generator import (
    SECTION_NAMES,
    ConstraintUnsatisfiableError,
)
from app.services.paper_generator import (
    generate_paper as run_generate_paper,
)
from app.services.paper_snapshot import capture_paper_snapshots, clear_snapshot_media

router = APIRouter()


def _paper_summary(paper: Paper) -> dict:
    return {
        "id": paper.id,
        "title": paper.title,
        "total_score": paper.total_score,
        "duration_minutes": paper.duration_minutes,
        "status": paper.status,
        "question_count": paper.question_count,
        "created_at": paper.created_at,
    }


def _pq_to_dict(pq: PaperQuestion) -> dict:
    return {
        "id": pq.id,
        "display_order": pq.display_order,
        "section": pq.section,
        "score": pq.score,
        "stem": pq.stem_snapshot,
        "diagram": diagram_url(pq.stem_snapshot),
        "answer": pq.answer_snapshot,
        "analysis": pq.analysis_snapshot,
        "options": pq.options_snapshot,
    }


def _assigned_homework_exists(paper_id: int):
    return select(Homework.id).where(
        Homework.paper_id == paper_id,
        or_(Homework.assigned_at.is_not(None), Homework.status != HomeworkStatus.DRAFT),
    ).exists()


def _read_paper_for_write(session: Session, paper_id: int) -> Paper:
    # SQLite 的首条写语句先取得写锁，与下发作业的写事务串行。
    # 必须在读取作业关联、题目或媒体之前取锁，并持有到事务结束。
    session.exec(update(Paper).where(Paper.id == paper_id).values(updated_at=Paper.updated_at))
    paper = session.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="试卷不存在")
    return paper


def _read_editable_paper(session: Session, paper_id: int) -> Paper:
    paper = _read_paper_for_write(session, paper_id)
    if session.exec(select(_assigned_homework_exists(paper_id))).one():
        raise HTTPException(status_code=409, detail="试卷已下发为作业，请复制为新草稿后修改")
    return paper


@router.post("/", response_model=IdResponse, status_code=status.HTTP_201_CREATED)
def create_paper(
    payload: PaperCreate,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> IdResponse:
    """创建空白试卷。"""
    values = payload.model_dump(exclude={"constraint"})
    paper = Paper(
        **values,
        status=PaperStatus.DRAFT,
        constraint_json=payload.constraint,
        created_by=current_user.id,
    )
    session.add(paper)
    session.flush()
    add_audit_event(
        session,
        action="create",
        resource_type="paper",
        actor=current_user,
        resource_id=paper.id,
        changes={"title": paper.title},
        request=request,
    )
    session.commit()
    return IdResponse(id=paper.id)


class _PaperPage(BaseModel):
    items: list[PaperSummary]
    total: int


@router.get("/", response_model=list[PaperSummary] | _PaperPage)
def list_papers(
    session: Annotated[Session, Depends(get_session)],
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    paper_status: PaperStatus | None = Query(default=None, alias="status"),
    keyword: str | None = None,
    paper_id: int | None = Query(default=None, ge=1, le=2**63 - 1),
    include_total: bool = False,
) -> list[dict] | dict:
    """列出机构共享试卷；include_total 返回同一筛选条件下的分页总数。"""
    statement = select(Paper)
    if paper_status:
        statement = statement.where(Paper.status == paper_status)
    if search := (keyword or "").strip():
        statement = statement.where(Paper.title.contains(search, autoescape=True))
    if paper_id is not None:
        statement = statement.where(Paper.id == paper_id)
    papers = session.exec(
        statement.order_by(Paper.created_at.desc(), Paper.id.desc()).offset(skip).limit(limit)
    ).all()
    items = [_paper_summary(paper) for paper in papers]
    if not include_total:
        return items
    total = session.exec(
        select(func.count()).select_from(statement.with_only_columns(Paper.id).subquery())
    ).one()
    return {"items": items, "total": total}


@router.get("/{paper_id}", response_model=PaperRead)
def get_paper(
    paper_id: int,
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    """读取试卷详情及题目快照。"""
    row = session.exec(
        select(Paper, _assigned_homework_exists(paper_id)).where(Paper.id == paper_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="试卷不存在")
    paper, is_frozen = row
    questions = session.exec(
        select(PaperQuestion)
        .where(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.display_order, PaperQuestion.id)
    ).all()
    return {
        "id": paper.id,
        "title": paper.title,
        "description": paper.description,
        "total_score": paper.total_score,
        "duration_minutes": paper.duration_minutes,
        "status": paper.status,
        "is_frozen": is_frozen,
        "questions": [_pq_to_dict(q) for q in questions],
    }


@router.post("/generate", response_model=PaperGenerateResponse)
def generate_paper(
    payload: PaperGenerateRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """调用分层贪心智能组卷引擎（支持四步拆分、硬约束达标与结构化报错）。"""
    constraint_dict = payload.constraint.model_dump()
    seed = constraint_dict.get("seed")
    type_scores = constraint_dict.get("type_scores")

    try:
        paper, paper_questions = run_generate_paper(
            session=session,
            title=payload.title,
            constraint=constraint_dict,
            created_by=current_user.id,
            seed=seed,
            score_strategy=type_scores,
        )
    except ConstraintUnsatisfiableError as e:
        raise HTTPException(
            status_code=422,
            detail=e.to_dict(),
        ) from None

    add_audit_event(
        session,
        action="generate",
        resource_type="paper",
        actor=current_user,
        resource_id=paper.id,
        changes={"question_count": len(paper_questions), "total_score": paper.total_score},
        request=request,
    )
    session.commit()

    return {
        "paper_id": paper.id,
        "question_count": len(paper_questions),
        "total_score": paper.total_score,
        "questions": [
            {
                "id": question.id,
                "display_order": question.display_order,
                "section": question.section,
                "score": question.score,
                "stem": question.stem_snapshot,
            }
            for question in paper_questions
        ],
    }


@router.post("/{paper_id}/publish", response_model=OkResponse)
def publish_paper(
    paper_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> OkResponse:
    """发布试卷。"""
    paper = _read_editable_paper(session, paper_id)
    paper.status = PaperStatus.PUBLISHED
    paper.published_at = utc_now()
    paper.updated_at = utc_now()
    session.add(paper)
    add_audit_event(
        session,
        action="publish",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        request=request,
    )
    session.commit()
    return OkResponse()


@router.get("/{paper_id}/export")
@router.post("/{paper_id}/export")
def export_paper_file(
    paper_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
    format: str = Query(default="word", pattern="^(word|markdown)$"),
) -> Response:
    """真实导出试卷快照为 Markdown 或 Word (.docx) 文件流并触发浏览器下载。"""
    paper = session.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="试卷不存在")

    questions = session.exec(
        select(PaperQuestion)
        .where(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.display_order, PaperQuestion.id)
    ).all()
    media_rows = session.exec(
        select(PaperQuestionMedia)
        .join(PaperQuestion, PaperQuestion.id == PaperQuestionMedia.paper_question_id)
        .where(PaperQuestion.paper_id == paper_id, PaperQuestionMedia.usage_type.is_not(None))
        .order_by(PaperQuestionMedia.id)
    )
    media_by_question = defaultdict(list)
    for media in media_rows:
        media_by_question[media.paper_question_id].append(media)

    clean_title = re_clean_filename(paper.title)

    if format == "markdown":
        md_text = export_markdown(paper, questions, media_by_question=media_by_question)
        filename = f"{clean_title}.md"
        encoded_filename = quote(filename)
        add_audit_event(
            session,
            action="export",
            resource_type="paper",
            actor=current_user,
            resource_id=paper_id,
            changes={"format": "markdown", "filename": filename},
            request=request,
        )
        session.commit()
        return Response(
            content=md_text.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
        )

    # Word (.docx) 导出
    docx_bytes = export_docx(paper, questions, media_by_question=media_by_question)
    filename = f"{clean_title}.docx"
    encoded_filename = quote(filename)
    add_audit_event(
        session,
        action="export",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        changes={"format": "word", "filename": filename},
        request=request,
    )
    session.commit()
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )


# ===== 试卷题目微调接口（改分、替换、删除、排序、添加） =====


def _read_paper_questions(session: Session, paper_id: int) -> list[PaperQuestion]:
    return list(session.exec(
        select(PaperQuestion)
        .where(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.display_order, PaperQuestion.id)
    ))


@router.post("/{paper_id}/copy", response_model=IdResponse, status_code=status.HTTP_201_CREATED)
def copy_paper(
    paper_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> IdResponse:
    """从已有试卷的内容、题目和媒体快照复制出独立草稿。"""
    source = _read_paper_for_write(session, paper_id)
    questions = _read_paper_questions(session, paper_id)
    suffix = "（副本）"
    draft = Paper(
        title=f"{source.title[:255 - len(suffix)]}{suffix}",
        description=source.description,
        total_score=source.total_score,
        duration_minutes=source.duration_minutes,
        constraint_json=source.constraint_json,
        grade=source.grade,
        semester=source.semester,
        tags=source.tags,
        parent_template_id=source.parent_template_id,
        question_count=len(questions),
        notes=source.notes,
        created_by=current_user.id,
    )
    session.add(draft)
    session.flush()

    copies = {
        question.id: PaperQuestion(
            paper_id=draft.id,
            question_id=question.question_id,
            section=question.section,
            display_order=question.display_order,
            score=question.score,
            stem_snapshot=question.stem_snapshot,
            answer_snapshot=question.answer_snapshot,
            analysis_snapshot=question.analysis_snapshot,
            options_snapshot=question.options_snapshot,
            details_snapshot=question.details_snapshot,
        )
        for question in questions
    }
    session.add_all(copies.values())
    session.flush()
    media_rows = session.exec(
        select(PaperQuestionMedia)
        .join(PaperQuestion, PaperQuestion.id == PaperQuestionMedia.paper_question_id)
        .where(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestionMedia.id)
    )
    for media in media_rows:
        session.add(PaperQuestionMedia(
            paper_question_id=copies[media.paper_question_id].id,
            media_id=media.media_id,
            storage_path=media.storage_path,
            usage_type=media.usage_type,
            alt_text=media.alt_text,
        ))

    add_audit_event(
        session,
        action="copy",
        resource_type="paper",
        actor=current_user,
        resource_id=draft.id,
        changes={"source_paper_id": paper_id},
        request=request,
    )
    session.commit()
    return IdResponse(id=draft.id)


def _update_paper_totals(paper: Paper, questions: list[PaperQuestion]) -> None:
    paper.question_count = len(questions)
    paper.total_score = float(sum(Decimal(str(q.score)) for q in questions))
    paper.updated_at = utc_now()


@router.put("/{paper_id}/questions/reorder", response_model=OkResponse)
def reorder_paper_questions(
    paper_id: int,
    payload: PaperQuestionsReorderRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> OkResponse:
    """批量调整试卷题目的显示顺序。"""
    paper = _read_editable_paper(session, paper_id)

    questions = {row.id: row for row in _read_paper_questions(session, paper_id)}
    moves = {item.paper_question_id: item.display_order for item in payload.items}
    if moves.keys() - questions.keys():
        raise HTTPException(status_code=404, detail="试卷题目不存在")
    if len(moves) != len(payload.items) or set(
        moves.get(q.id, q.display_order) for q in questions.values()
    ) != set(range(1, len(questions) + 1)):
        raise HTTPException(status_code=422, detail="题号必须连续且不能重复")
    for pq_id, order in moves.items():
        questions[pq_id].display_order = order

    paper.updated_at = utc_now()
    session.add(paper)

    add_audit_event(
        session,
        action="reorder_paper_questions",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        changes={"count": len(payload.items)},
        request=request,
    )
    session.commit()
    return OkResponse()


@router.put("/{paper_id}/questions/{paper_question_id}", response_model=PaperQuestionRead)
def update_paper_question(
    paper_id: int,
    paper_question_id: int,
    payload: PaperQuestionUpdatePayload,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """修改试卷中单道题目的分值、区段或题号，并自动重算试卷总分。"""
    paper = _read_editable_paper(session, paper_id)

    pq = session.get(PaperQuestion, paper_question_id)
    if pq is None or pq.paper_id != paper_id:
        raise HTTPException(status_code=404, detail="试卷题目不存在")

    updates = payload.model_dump(exclude_unset=True)
    questions = _read_paper_questions(session, paper_id)
    if "display_order" in updates:
        new_order = updates["display_order"]
        if new_order > len(questions):
            raise HTTPException(status_code=422, detail="题号不能超出试卷题量")
        questions.remove(pq)
        questions.insert(new_order - 1, pq)
        for order, question in enumerate(questions, start=1):
            question.display_order = order
    for field, value in updates.items():
        setattr(pq, field, value)
    _update_paper_totals(paper, questions)

    add_audit_event(
        session,
        action="update_paper_question",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        changes={"paper_question_id": paper_question_id, "fields": updates},
        request=request,
    )
    session.commit()
    return _pq_to_dict(pq)


@router.delete("/{paper_id}/questions/{paper_question_id}", response_model=OkResponse)
def remove_paper_question(
    paper_id: int,
    paper_question_id: int,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> OkResponse:
    """从试卷中删除单道题目，自动重排后续题号并重算试卷总分。"""
    paper = _read_editable_paper(session, paper_id)

    pq = session.get(PaperQuestion, paper_question_id)
    if pq is None or pq.paper_id != paper_id:
        raise HTTPException(status_code=404, detail="试卷题目不存在")
    clear_snapshot_media(session, pq.id)

    session.delete(pq)
    session.flush()

    # 重排后续题号并更新总分
    remaining_pqs = _read_paper_questions(session, paper_id)

    for idx, item in enumerate(remaining_pqs, start=1):
        item.display_order = idx
        session.add(item)

    _update_paper_totals(paper, remaining_pqs)

    add_audit_event(
        session,
        action="remove_paper_question",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        changes={"removed_pq_id": paper_question_id, "new_count": paper.question_count},
        request=request,
    )
    session.commit()
    return OkResponse()


@router.post("/{paper_id}/questions/{paper_question_id}/replace", response_model=PaperQuestionRead)
def replace_paper_question(
    paper_id: int,
    paper_question_id: int,
    payload: PaperQuestionReplaceRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """在试卷中替换题目（可指定目标题号或在题库同类型同难度中智能寻找替补题），写入新快照。"""
    paper = _read_editable_paper(session, paper_id)

    pq = session.get(PaperQuestion, paper_question_id)
    if pq is None or pq.paper_id != paper_id:
        raise HTTPException(status_code=404, detail="试卷题目不存在")

    current_questions = _read_paper_questions(session, paper_id)
    unavailable_ids = {row.question_id for row in current_questions}

    constraint = paper.constraint_json or {}
    generated = bool(constraint.get("type_distribution"))
    details = pq.details_snapshot or {}
    original_q = session.get(Question, pq.question_id)
    target_type = QuestionType(details.get("question_type") or original_q.question_type)
    required = set(constraint.get("required_kps", ())) if generated else set()
    forbidden = set(constraint.get("forbidden_kps", ())) if generated else set()
    if required:
        others = [row for row in current_questions if row.id != pq.id]
        legacy_ids = [row.question_id for row in others if row.details_snapshot is None]
        for row in others:
            if row.details_snapshot is not None:
                required.difference_update(row.details_snapshot["knowledge_point_ids"])
        if legacy_ids and required:
            required.difference_update(session.exec(
                select(QuestionKnowledge.knowledge_point_id).where(
                    QuestionKnowledge.question_id.in_(legacy_ids),
                    QuestionKnowledge.knowledge_point_id.in_(required),
                )
            ))

    candidates_stmt = select(Question).where(
        Question.is_active.is_(True),
        Question.id.not_in(unavailable_ids),
    )
    if generated or payload.target_question_id is None:
        candidates_stmt = candidates_stmt.where(Question.question_type == target_type)
    if forbidden:
        candidates_stmt = candidates_stmt.where(
            Question.id.not_in(select(QuestionKnowledge.question_id).where(
                QuestionKnowledge.knowledge_point_id.in_(forbidden)
            ))
        )
    if required:
        required_candidates = (
            select(QuestionKnowledge.question_id)
            .where(QuestionKnowledge.knowledge_point_id.in_(required))
            .group_by(QuestionKnowledge.question_id)
            .having(func.count(func.distinct(QuestionKnowledge.knowledge_point_id)) == len(required))
        )
        candidates_stmt = candidates_stmt.where(Question.id.in_(required_candidates))

    if payload.target_question_id is not None:
        candidates_stmt = candidates_stmt.where(Question.id == payload.target_question_id)
    else:
        candidates_stmt = candidates_stmt.order_by(
            func.abs(Question.difficulty - original_q.difficulty), Question.id,
        )
    target_q = session.exec(candidates_stmt.limit(1)).first()
    if target_q is None:
        raise HTTPException(status_code=422, detail="无可用替补题目：题目必须有效、未在卷内且符合组卷约束")

    # 更新题目快照
    original_question_id = pq.question_id
    clear_snapshot_media(session, pq.id)
    capture_paper_snapshots(session, [(pq, target_q)])

    paper.updated_at = utc_now()
    session.add(paper)

    add_audit_event(
        session,
        action="replace_paper_question",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        changes={
            "paper_question_id": paper_question_id,
            "old_question_id": original_question_id,
            "new_question_id": target_q.id,
        },
        request=request,
    )
    session.commit()
    return _pq_to_dict(pq)


@router.post("/{paper_id}/questions", response_model=IdResponse, status_code=status.HTTP_201_CREATED)
def add_paper_question(
    paper_id: int,
    payload: PaperQuestionAddRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> IdResponse:
    """手动添加单道题目到试卷（写入快照）。"""
    paper = _read_editable_paper(session, paper_id)

    q = session.get(Question, payload.question_id)
    if q is None or not q.is_active:
        raise HTTPException(status_code=422, detail="题目不存在或已停用")

    exists = session.exec(
        select(PaperQuestion).where(
            PaperQuestion.paper_id == paper_id,
            PaperQuestion.question_id == payload.question_id,
        )
    ).first()
    if exists:
        raise HTTPException(status_code=422, detail="该题已在当前试卷中")

    max_order = session.exec(
        select(PaperQuestion.display_order)
        .where(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.display_order.desc())
    ).first() or 0

    section_name = payload.section or SECTION_NAMES.get(q.question_type.value, "其他题型")
    pq = PaperQuestion(
        paper_id=paper_id,
        question_id=q.id,
        section=section_name,
        display_order=max_order + 1,
        score=payload.score,
        stem_snapshot=q.stem,
    )
    session.add(pq)
    session.flush()
    capture_paper_snapshots(session, [(pq, q)])

    # 更新试卷统计
    _update_paper_totals(paper, _read_paper_questions(session, paper_id))

    add_audit_event(
        session,
        action="add_paper_question",
        resource_type="paper",
        actor=current_user,
        resource_id=paper_id,
        changes={"question_id": q.id, "display_order": pq.display_order, "score": pq.score},
        request=request,
    )
    session.commit()
    return IdResponse(id=pq.id)



def re_clean_filename(text: str) -> str:
    """清理文件名中的非法字符。"""
    cleaned = "".join(c for c in text if c.isalnum() or c in ("-", "_", " ", "(", ")", "（", "）")).strip()
    return cleaned or "试卷导出"
