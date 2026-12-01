"""已下发试卷的并发冻结、快照复制及历史作业回归。"""

import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import docx
import pytest
from openpyxl import load_workbook
from PIL import Image
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings
from app.models.homework import Homework, HomeworkStatus


@pytest.fixture
def test_engine(tmp_path):
    # SQLite 文件库使并发请求走独立连接；内存库的 StaticPool 无法模拟写锁。
    engine = create_engine(f"sqlite:///{(tmp_path / 'paper.sqlite3').as_posix()}")
    SQLModel.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def _json(client, method, path, status=200, **kwargs):
    response = client.request(method, path, **kwargs)
    assert response.status_code == status, response.text
    return response.json()


@pytest.fixture
def teacher_client(client):
    admin = _json(client, "POST", "/api/v1/auth/register", json={
        "username": "admin", "password": "password123", "real_name": "系统管理员",
    })
    _json(client, "POST", "/api/v1/users/", 201, json={
        "username": "teacher", "password": "password123", "real_name": "张老师", "role": "teacher",
    }, headers={"Authorization": f"Bearer {admin['access_token']}"})
    teacher = _json(client, "POST", "/api/v1/auth/login", data={
        "username": "teacher", "password": "password123",
    })
    client.headers["Authorization"] = f"Bearer {teacher['access_token']}"
    return client


def _create_paper(client, **first_question_fields):
    paper_id = _json(client, "POST", "/api/v1/papers/", 201, json={
        "title": "分数练习卷", "description": "独立作答", "duration_minutes": 30,
    })["id"]
    paper_url = f"/api/v1/papers/{paper_id}"
    question_ids = [
        _json(client, "POST", "/api/v1/questions/", 201, json=question)["id"]
        for question in (
            {"stem": "原题面：比较两个分数", **first_question_fields},
            {"stem": "第二题：计算分数之和"},
            {"stem": "替补题：计算分数之差"},
        )
    ]
    paper_question_ids = [
        _json(client, "POST", f"{paper_url}/questions", 201, json={
            "question_id": question_id, "score": score,
        })["id"]
        for question_id, score in zip(question_ids[:2], [5, 7], strict=True)
    ]
    return paper_id, paper_url, question_ids, paper_question_ids


def _assignment_targets(client, paper_id):
    class_id = _json(client, "POST", "/api/v1/classes/", 201, json={
        "name": "七年级一班", "grade": 7, "semester": "fall",
    })["id"]
    student_id = _json(client, "POST", "/api/v1/students/", 201, json={
        "name": "小明", "student_no": "001", "grade": 7,
    })["id"]
    _json(client, "POST", f"/api/v1/classes/{class_id}/students/{student_id}")
    return {"title": "分数课后作业", "paper_id": paper_id, "class_ids": [class_id]}, student_id


def _template_rows(client, homework_url):
    response = client.get(f"{homework_url}/template")
    assert response.status_code == 200, response.text
    workbook = load_workbook(io.BytesIO(response.content), read_only=True)
    try:
        return list(workbook.active.values)
    finally:
        workbook.close()


def test_assigned_paper_copy_preserves_history_and_snapshot_media(teacher_client, test_engine, tmp_path, monkeypatch):
    client = teacher_client
    monkeypatch.setattr(settings, "media_root", str(tmp_path / "media"))
    image = io.BytesIO()
    Image.new("RGB", (4, 4), "blue").save(image, "PNG")
    media = _json(client, "POST", "/api/v1/media/upload", files={
        "file": ("fractions.png", image.getvalue(), "image/png"),
    })
    paper_id, paper_url, (bank_qid, _, replacement), (first, second) = _create_paper(
        client, options=["旧选项"], answer="旧答案", analysis="旧解析",
        sub_questions=[{"label": "(1)", "stem": "原结构化小问", "answer": "小问答案"}],
        answers=[{"blank_index": 2, "answer_text": "原多空答案"}],
        media_items=[{"media_id": media["id"], "usage_type": "stem", "caption": "历史题干配图"}],
    )
    assert _json(client, "GET", paper_url)["is_frozen"] is False
    assignment, student_id = _assignment_targets(client, paper_id)
    hw_id = _json(client, "POST", "/api/v1/homework/", 201, json=assignment)["id"]
    hw_url = f"/api/v1/homework/{hw_id}"
    original_paper = _json(client, "GET", paper_url)
    # 试卷依然是草稿状态（从未单独发布），但下发后不能微调。
    assert original_paper["status"] == "draft"
    assert original_paper["is_frozen"] is True
    assert client.put(f"{paper_url}/questions/{first}", json={"score": 10}).status_code == 409
    recorded = _json(client, "POST", f"{hw_url}/results", json={
        "student_id": student_id,
        "question_results": [{"paper_question_id": first, "score": 4}, {"paper_question_id": second, "score": 5}],
    })
    assert (recorded["total_score"], recorded["max_score"]) == (9, 12)
    assert [row["max_score"] for row in recorded["question_results"]] == [5, 7]

    # 模拟历史已截止作业：即使没有下发时间，状态仍保留冻结语义。
    with Session(test_engine) as session:
        homework = session.get(Homework, hw_id)
        homework.status = HomeworkStatus.CLOSED
        homework.assigned_at = None
        session.commit()
    original_homework = _json(client, "GET", hw_url)
    original_rows = _template_rows(client, hw_url)
    assert original_rows[0][3:5] == (f"第1题(5.0分) [ID:{first}]", f"第2题(7.0分) [ID:{second}]")
    for method, suffix, payload in (
        ("PUT", f"/questions/{first}", {"score": 10, "section": "新分区", "display_order": 2}),
        ("POST", f"/questions/{first}/replace", {"target_question_id": replacement}),
        ("DELETE", f"/questions/{second}", None),
        ("PUT", "/questions/reorder", {"items": [
            {"paper_question_id": first, "display_order": 2}, {"paper_question_id": second, "display_order": 1},
        ]}),
        ("POST", "/questions", {"question_id": replacement, "score": 3}),
    ):
        response = client.request(method, f"{paper_url}{suffix}", json=payload)
        assert response.status_code == 409, response.text

    # 修改题库并解除图片关联后再复制；副本必须保留试卷快照而非重新取题。
    _json(client, "PATCH", f"/api/v1/questions/{bank_qid}", json={
        "stem": "改写后的题库题面", "options": [], "answer": "新答案", "analysis": None,
        "sub_questions": [], "answers": [], "media_items": [],
    })
    draft_id = _json(client, "POST", f"{paper_url}/copy", 201)["id"]
    assert draft_id != paper_id
    draft_url = f"/api/v1/papers/{draft_id}"
    draft = _json(client, "GET", draft_url)
    assert draft["status"] == "draft"
    assert draft["is_frozen"] is False
    assert (draft["description"], draft["duration_minutes"], draft["total_score"]) == ("独立作答", 30, 12)
    clone_first, clone_second = (question["id"] for question in draft["questions"])
    assert {first, second}.isdisjoint({clone_first, clone_second})

    word = client.get(f"{draft_url}/export?format=word")
    assert word.status_code == 200, word.text
    document = docx.Document(io.BytesIO(word.content))
    word_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    for value in ("原题面", "旧选项", "旧答案", "旧解析", "原结构化小问", "原多空答案", "历史题干配图"):
        assert value in word_text
    assert "改写后的题库题面" not in word_text
    assert len(document.inline_shapes) == 1

    updated = _json(client, "PUT", f"{draft_url}/questions/{clone_second}", json={"score": 11, "display_order": 1})
    assert (updated["score"], updated["display_order"]) == (11, 1)
    replaced = _json(client, "POST", f"{draft_url}/questions/{clone_first}/replace", json={
        "target_question_id": replacement,
    })
    assert replaced["stem"] == "替补题：计算分数之差"
    assert _json(client, "GET", draft_url)["total_score"] == 16
    assert _json(client, "GET", paper_url) == original_paper
    assert _json(client, "GET", hw_url) == original_homework
    assert _template_rows(client, hw_url) == original_rows
    assert client.delete(f"/api/v1/media/{media['id']}").status_code == 400


def test_paper_edit_conflicts_with_concurrent_assignment(teacher_client, test_engine):
    client = teacher_client
    paper_id, paper_url, _, (first, _) = _create_paper(client)
    assignment, _ = _assignment_targets(client, paper_id)
    assignment_has_write_lock, edit_attempted_write, finish_assignment = Event(), Event(), Event()

    def hold_assignment(_connection, _cursor, statement, _parameters, _context, _executemany):
        if statement.upper().startswith("INSERT INTO HOMEWORK ("):
            assignment_has_write_lock.set()
            assert finish_assignment.wait(3), "下发事务等待编辑请求超时"

    def signal_edit(_connection, _cursor, statement, _parameters, _context, _executemany):
        if statement.upper().startswith("UPDATE PAPERS SET"):
            edit_attempted_write.set()

    event.listen(test_engine, "after_cursor_execute", hold_assignment)
    event.listen(test_engine, "before_cursor_execute", signal_edit)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            create = pool.submit(client.post, "/api/v1/homework/", json=assignment)
            try:
                assert assignment_has_write_lock.wait(3), "下发事务未写入作业"
                edit = pool.submit(client.put, f"{paper_url}/questions/{first}", json={"score": 99})
                assert edit_attempted_write.wait(3), "编辑请求未尝试写入"
            finally:
                finish_assignment.set()
            assigned = create.result(timeout=5)
            rejected = edit.result(timeout=5)
    finally:
        event.remove(test_engine, "after_cursor_execute", hold_assignment)
        event.remove(test_engine, "before_cursor_execute", signal_edit)

    assert assigned.status_code == 201, assigned.text
    assert rejected.status_code == 409, rejected.text
    homework = _json(client, "GET", f"/api/v1/homework/{assigned.json()['id']}")
    assert [(row["id"], row["score"]) for row in homework["paper_questions"]][0] == (first, 5)
