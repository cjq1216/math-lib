"""Verify the initial question bank against real migrations and the paper generator."""

import json
from collections import defaultdict
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlmodel import Session, create_engine, select

from alembic import command
from app.api.v1.questions import compute_question_checksum
from app.curriculum_v0009 import curriculum_levels
from app.models.knowledge_point import KnowledgePoint
from app.models.question import Question, QuestionKnowledge, QuestionType
from app.models.source import Source, SourceType
from app.services.paper_exporter import export_markdown
from app.services.paper_generator import generate_paper

ROOT = Path(__file__).resolve().parents[1]
REVISION = "0010_junior_examples"
PREVIOUS = "0009_junior_math"


@pytest.fixture
def bank(tmp_path):
    url = f"sqlite:///{tmp_path / 'bank.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    engine = create_engine(url)
    try:
        yield config, engine
    finally:
        engine.dispose()


def test_initial_bank_covers_curriculum_and_generates_papers(bank):
    config, engine = bank
    command.upgrade(config, REVISION)
    _, chapters, _, leaves = curriculum_levels()
    expected = {p["code"] for p in leaves}
    with Session(engine) as session:
        source = session.exec(select(Source)).one()
        assert source.source_type == SourceType.AI_GENERATED
        points = {p.id: p.code for p in session.exec(select(KnowledgePoint))}
        links = defaultdict(list)
        for link in session.exec(select(QuestionKnowledge)):
            links[link.question_id].append(link)
        questions = session.exec(select(Question)).all()
        assert source.accepted_questions == len(questions) == len(leaves) + len(chapters)
        assert len({q.checksum for q in questions}) == len(questions)
        assert {q.question_type for q in questions} == set(QuestionType)
        single, multi = set(), set()
        for q in questions:
            assert q.source_id == source.id and q.is_active and not q.is_verified
            assert q.stem.strip() and q.answer.strip() and q.analysis.strip()
            assert 1 <= q.difficulty <= 5 and q.total_score > 0
            assert q.checksum == compute_question_checksum(q.stem, q.options)
            if q.question_type in (QuestionType.CHOICE_SINGLE, QuestionType.CHOICE_MULTI):
                assert [option[:3] for option in q.options] == [f"{s}. " for s in "ABCD"]
                assert len({option[3:].strip() for option in q.options}) == 4
                assert set(q.answer) <= set("ABCD") and q.answer == "".join(sorted(set(q.answer)))
                assert (len(q.answer) == 1) == (q.question_type == QuestionType.CHOICE_SINGLE)
            else:
                assert not q.options
                if q.question_type == QuestionType.FILL:
                    assert q.stem.count("____") == 1
                if q.question_type == QuestionType.JUDGE:
                    assert q.answer in {"正确", "错误"}
            tagged = links[q.id]
            primary, = [points[tag.knowledge_point_id] for tag in tagged if tag.is_primary]
            assert all(points[tag.knowledge_point_id] in expected for tag in tagged)
            assert sum(tag.weight for tag in tagged) == pytest.approx(1)
            if len(tagged) == 1:
                single.add(primary)
            else:
                assert len(tagged) >= 3
                multi.add(primary.rsplit("-", 2)[0])
        assert single == expected
        assert multi == {chapter["code"] for chapter in chapters}
        assert not session.connection().execute(text("PRAGMA foreign_key_check")).all()

        # 一道解答题须同时覆盖多个考点，且试卷与导出保留完整解法。
        mixed = next(q for q in questions if len(links[q.id]) > 1 and q.question_type == QuestionType.SOLUTION)
        required = [link.knowledge_point_id for link in links[mixed.id]]
        paper, rows = generate_paper(session, "综合练习", {
            "type_distribution": {"solution": 1}, "required_kps": required,
        }, seed=1)
        assert set(required) <= set(rows[0].details_snapshot["knowledge_point_ids"])
        markdown = export_markdown(paper, rows)
        assert rows[0].stem_snapshot in markdown and rows[0].analysis_snapshot in markdown


def test_upgrade_respects_local_questions_and_changed_branches(bank):
    config, engine = bank
    command.upgrade(config, PREVIOUS)
    volume = json.loads((ROOT / "alembic/seeds/0010/7A.json").read_text(encoding="utf-8"))
    duplicate = volume["CN-M7A-01-01-01"]
    with Session(engine) as session:
        local = Question(stem=duplicate["stem"], options=duplicate.get("options"),
                         answer="校本解答", is_verified=True, is_active=False)
        session.add(local)
        session.add(Question(stem="校本自编题", answer="校本答案"))
        session.commit()
        local_id = local.id
    with engine.begin() as conn:
        conn.execute(text("UPDATE knowledge_points SET is_active=0 WHERE code='CN-M8B-01'"))
        conn.execute(text("UPDATE knowledge_points SET name='其他校本内容' WHERE code='CN-M7A-01-01-02'"))
        conn.execute(text("UPDATE knowledge_points SET parent_id=NULL WHERE code='CN-M9A-01-01'"))
    command.upgrade(config, REVISION)
    with Session(engine) as session:
        local = session.get(Question, local_id)
        assert local.answer == "校本解答" and local.is_verified and not local.is_active
        assert session.exec(select(Question).where(Question.stem == local.stem)).one() is local
        codes = set(session.exec(select(KnowledgePoint.code).join(QuestionKnowledge)))
        assert not any(code.startswith(("CN-M8B-01-", "CN-M9A-01-01-")) for code in codes)
        assert "CN-M7A-01-01-02" not in codes
        assert "CN-M7A-01-01-03" in codes
        edited = session.exec(select(Question).where(Question.source_id.is_not(None))).first()
        edited.stem = "教师修订后的题干"
        edited.checksum = compute_question_checksum(edited.stem, edited.options)
        edited.is_active = False
        session.commit()
    with engine.connect() as conn:
        before = conn.execute(text("SELECT id,stem,is_active,source_id FROM questions ORDER BY id")).all()
    command.downgrade(config, PREVIOUS)
    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id,stem,is_active,source_id FROM questions ORDER BY id")).all() == before
        assert not conn.execute(text("PRAGMA foreign_key_check")).all()
