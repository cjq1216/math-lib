"""分层练习的入库、公开发行与校本隔离。"""

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, text

from alembic import command
from app.curriculum_v0009 import curriculum_levels
from app.practice_v0011 import LEVELS

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = "0010_junior_examples"
REVISION = "0011_tiered_practice"


def test_tiered_practice_upgrade_preserves_teacher_changes_and_prior_questions(tmp_path):
    url = f"sqlite:///{tmp_path / 'school.db'}"
    config = Config(str(ROOT / 'alembic.ini'))
    config.set_main_option('sqlalchemy.url', url)
    engine = create_engine(url)
    command.upgrade(config, PREVIOUS)
    with engine.begin() as db:
        first = db.scalar(text("SELECT min(id) FROM questions"))
        db.execute(text("UPDATE questions SET answer='校本答案' WHERE id=:id"), {'id': first})
        db.execute(text("UPDATE knowledge_points SET is_active=0 WHERE code='CN-M7A-01-01-01'"))
    command.upgrade(config, REVISION)
    with engine.begin() as db:
        assert db.scalar(text("SELECT answer FROM questions WHERE id=:id"), {'id': first}) == '校本答案'
        rows = dict(db.execute(text(
            "SELECT p.code, count(*) FROM knowledge_points p JOIN question_knowledge k "
            "ON p.id=k.knowledge_point_id JOIN questions q ON q.id=k.question_id "
            "WHERE q.source_question_no LIKE 'JMQ11-%' AND k.is_primary GROUP BY p.code"
        )).all())
        assert rows == {p['code']: 3 for p in curriculum_levels()[3] if p['code'] != 'CN-M7A-01-01-01'}
        assert db.execute(text(
            "SELECT DISTINCT difficulty FROM questions WHERE source_question_no LIKE 'JMQ11-%' ORDER BY 1"
        )).scalars().all() == [2, 3, 4]
        practice = db.scalar(text("SELECT min(id) FROM questions WHERE source_question_no LIKE 'JMQ11-%'"))
        db.execute(text("UPDATE questions SET stem='教师修订的练习', is_active=0 WHERE id=:id"), {'id': practice})
        count = db.scalar(text("SELECT count(*) FROM questions"))
    command.downgrade(config, PREVIOUS)
    command.upgrade(config, REVISION)
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM questions")) == count
        assert db.execute(text("SELECT stem,is_active FROM questions WHERE id=:id"), {'id': practice}).one() == (
            '教师修订的练习', 0,
        )
        assert not db.execute(text("PRAGMA foreign_key_check")).all()
    engine.dispose()


def test_student_can_read_release_practice_but_not_teacher_bank(client, test_engine):
    code = "CN-M7A-01-01-01"
    with test_engine.begin() as db:
        db.execute(text(
            "INSERT INTO questions (stem, question_type, difficulty, total_score, is_active, is_verified, "
            "source_question_no, created_at, updated_at) VALUES "
            "('内部试卷题', 'SOLUTION', 3, 6, 1, 1, 'JMQ11-CN-M7A-01-01-01-1', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ))
    path = f"/api/v1/public/knowledge/{code}/examples"
    response = client.get(path)
    assert response.status_code == 200
    assert "内部试卷题" not in response.text and "set-cookie" not in response.headers
    items = response.json()
    assert [item['level'] for item in items] == ['例题', *LEVELS]
    assert len({item['stem'] for item in items}) == 4
    assert all(item['hint'] and item['analysis'] and item['answer'] for item in items)
    assert client.get('/api/v1/public/knowledge/CN-M7A/examples').status_code == 404
    assert client.get('/api/v1/public/knowledge/LOCAL/examples').status_code == 404
    assert client.post(path, json={}).status_code == 405
    assert client.get('/api/v1/questions/').status_code == 401
