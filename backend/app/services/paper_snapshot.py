"""Capture the content needed by paper exports in the same transaction as paper edits."""

import re
from collections import defaultdict
from pathlib import PurePosixPath
from urllib.parse import quote, unquote, urlsplit

from sqlalchemy import delete
from sqlmodel import Session, select

from app.core.config import settings
from app.models.media import MediaResource, QuestionMedia
from app.models.paper import PaperQuestion, PaperQuestionMedia
from app.models.question import Question, QuestionAnswer, QuestionKnowledge, SubQuestion

MARKDOWN_IMAGE = re.compile(r"!\[((?:\\.|[^\]\\])*)\]\(([^\s()]+)\)")


def media_storage_path(url: str) -> str | None:
    """Match the local media mount or configured media base, never a bare filename."""
    try:
        parsed = urlsplit(url)
        base = urlsplit(settings.media_base_url)
    except ValueError:
        return None
    if not parsed.netloc and not parsed.scheme:
        prefixes = tuple(dict.fromkeys(filter(None, ("/static", base.path.rstrip("/")))))
    elif (parsed.scheme, parsed.netloc) == (base.scheme, base.netloc):
        prefixes = (base.path.rstrip("/"),)
    else:
        return None
    for prefix in prefixes:
        if parsed.path.startswith(f"{prefix}/"):
            relative = unquote(parsed.path[len(prefix) + 1:])
            parts = PurePosixPath(relative).parts
            if parts and not relative.startswith("/") and ".." not in parts and not re.search(r"[\\:\x00]", relative):
                return relative
    return None


def snapshot_media_markdown(media: PaperQuestionMedia) -> str:
    label = (media.alt_text or "配图").replace("\\", "\\\\").replace("]", r"\]").replace("\n", " ")
    return f"![{label}](/static/{quote(media.storage_path)})"


def clear_snapshot_media(session: Session, paper_question_id: int) -> None:
    session.exec(delete(PaperQuestionMedia).where(PaperQuestionMedia.paper_question_id == paper_question_id))


def capture_paper_snapshots(session: Session, pairs: list[tuple[PaperQuestion, Question]]) -> None:
    """Capture structured text and pin both associated and inline uploaded media."""
    question_ids = [question.id for _, question in pairs]
    sub_rows = session.exec(
        select(SubQuestion).where(SubQuestion.question_id.in_(question_ids))
        .order_by(SubQuestion.display_order, SubQuestion.id)
    )
    subs_by_question = defaultdict(list)
    for sub in sub_rows:
        subs_by_question[sub.question_id].append({
            "label": sub.label, "stem": sub.stem, "score": sub.score,
            "answer": sub.answer, "analysis": sub.analysis,
        })

    answer_rows = session.exec(
        select(QuestionAnswer).where(
            QuestionAnswer.question_id.in_(question_ids),
            QuestionAnswer.sub_question_id.is_(None),
        ).order_by(QuestionAnswer.blank_index, QuestionAnswer.id)
    )
    answers_by_question = defaultdict(list)
    for answer in answer_rows:
        answers_by_question[answer.question_id].append({
            "blank_index": answer.blank_index, "answer_text": answer.answer_text,
            "is_primary": answer.is_primary,
        })

    kp_rows = session.exec(
        select(QuestionKnowledge.question_id, QuestionKnowledge.knowledge_point_id)
        .where(QuestionKnowledge.question_id.in_(question_ids))
        .order_by(QuestionKnowledge.knowledge_point_id)
    )
    kps_by_question = defaultdict(list)
    for question_id, kp_id in kp_rows:
        kps_by_question[question_id].append(kp_id)

    associated_rows = session.exec(
        select(QuestionMedia, MediaResource).join(MediaResource, MediaResource.id == QuestionMedia.media_id)
        .where(QuestionMedia.question_id.in_(question_ids))
        .order_by(QuestionMedia.display_order, QuestionMedia.id)
    )
    media_by_question = defaultdict(list)
    for relation, media in associated_rows:
        media_by_question[relation.question_id].append((relation, media))

    extra_paths: dict[str, list[int]] = defaultdict(list)
    for row, question in pairs:
        row.question_id = question.id
        row.stem_snapshot = question.stem
        row.answer_snapshot = question.answer
        row.analysis_snapshot = question.analysis
        row.options_snapshot = question.options
        subs = subs_by_question.get(question.id, [])
        answers = answers_by_question.get(question.id, [])
        row.details_snapshot = {
            "sub_questions": subs,
            "answers": answers,
            "question_type": question.question_type.value,
            "knowledge_point_ids": kps_by_question.get(question.id, []),
        }
        inline_paths = set()
        texts = [question.stem, question.answer, question.analysis, *(question.options or ())]
        for sub in subs:
            texts.extend(sub[field] for field in ("stem", "answer", "analysis"))
        texts.extend(answer["answer_text"] for answer in answers)
        for text in texts:
            if text:
                for match in MARKDOWN_IMAGE.finditer(text):
                    path = media_storage_path(match.group(2))
                    if path:
                        inline_paths.add(path)
        associated_paths = set()
        for relation, media in media_by_question.get(question.id, ()):
            session.add(PaperQuestionMedia(
                paper_question_id=row.id, media_id=media.id, storage_path=media.storage_path,
                usage_type=None if media.storage_path in inline_paths else relation.usage_type.value,
                alt_text=relation.caption or relation.alt_text or media.alt_text or media.original_name,
            ))
            associated_paths.add(media.storage_path)
        for path in inline_paths - associated_paths:
            extra_paths[path].append(row.id)

    if extra_paths:
        registered = session.exec(
            select(MediaResource.id, MediaResource.storage_path)
            .where(MediaResource.storage_path.in_(extra_paths))
        )
        for media_id, path in registered:
            for row_id in extra_paths[path]:
                session.add(PaperQuestionMedia(paper_question_id=row_id, media_id=media_id, storage_path=path))
