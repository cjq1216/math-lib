"""学生列表与下发作业试卷选择器的分页契约。"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session

from app.models.class_ import Class, ClassStudent, ClassTeacher
from app.models.paper import Paper, PaperQuestion, PaperStatus
from app.models.question import Question
from app.models.student import Student


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    result = client.post(
        "/api/v1/auth/register",
        json={"username": "admin", "password": "password123", "real_name": "管理员"},
    )
    assert result.status_code == 200, result.text
    return {"Authorization": f"Bearer {result.json()['access_token']}"}


def test_students_page_101_with_scoped_totals_and_filters(
    client: TestClient, test_engine: Engine, admin_headers: dict[str, str]
) -> None:
    teacher = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={
            "username": "teacher",
            "password": "password123",
            "real_name": "教师",
            "role": "teacher",
        },
    )
    assert teacher.status_code == 201, teacher.text
    teacher_id = teacher.json()["id"]
    login = client.post(
        "/api/v1/auth/login", data={"username": "teacher", "password": "password123"}
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    with Session(test_engine) as session:
        own, shared, private = [
            Class(name=name, grade=7, semester="2026-Fall", head_teacher_id=head)
            for name, head in [("任教班", teacher_id), ("协作班", None), ("其他班", None)]
        ]
        active = [Student(student_no=f"S{i:03}", name=f"学生{i}", grade=7) for i in range(1, 102)]
        disabled = Student(student_no="S102", name="学生（已停用）", grade=7, is_active=False)
        other_grade = Student(student_no="S103", name="学生（八年级）", grade=8)
        hidden = Student(student_no="S104", name="学生（其他班）", grade=7)
        departed = Student(student_no="S105", name="学生（已离班）", grade=7)
        session.add_all([own, shared, private, *active, disabled, other_grade, hidden, departed])
        session.flush()
        session.add_all(
            ClassStudent(class_id=own.id, student_id=student.id)
            for student in [*active, disabled, other_grade]
        )
        session.add_all([
            ClassTeacher(class_id=shared.id, teacher_id=teacher_id),
            ClassStudent(class_id=shared.id, student_id=active[0].id),
            ClassStudent(class_id=private.id, student_id=hidden.id),
            ClassStudent(class_id=own.id, student_id=departed.id, left_at=datetime(2026, 1, 1)),
        ])
        session.commit()

    path = "/api/v1/students/"

    def page(**params: int | str) -> dict:
        result = client.get(path, headers=headers, params={"include_total": True, **params})
        assert result.status_code == 200, result.text
        return result.json()

    for skip in range(0, 101, 20):
        result = page(grade=7, is_active="true", limit=20, skip=skip)
        assert result["total"] == 101
        assert [student["student_no"] for student in result["items"]] == [
            f"S{i:03}" for i in range(skip + 1, min(skip + 20, 101) + 1)
        ]

    assert page(grade=7, is_active="all", keyword="学生")["total"] == 102
    disabled_page = page(grade=7, is_active="false")
    assert disabled_page["total"] == 1
    assert [student["student_no"] for student in disabled_page["items"]] == ["S102"]
    assert not disabled_page["items"][0]["is_active"]
    assert page(grade=7, is_active="all", keyword="S101")["items"][0]["name"] == "学生101"
    assert page(grade=7, is_active="all", keyword="S104") == {"items": [], "total": 0}
    assert page(grade=8, is_active="all")["items"][0]["student_no"] == "S103"

    legacy = client.get(path, headers=headers, params={"keyword": "S102"})
    assert legacy.status_code == 200, legacy.text
    assert legacy.json() == []


def test_papers_page_101_is_searchable_prefillable_and_assignable(
    client: TestClient, test_engine: Engine, admin_headers: dict[str, str]
) -> None:
    timestamp = datetime(2026, 1, 1)
    title = "期中练习·专用_101"
    with Session(test_engine) as session:
        target = Paper(title=title, status=PaperStatus.PUBLISHED, created_at=timestamp, question_count=1)
        class_ = Class(name="作业班", grade=7, semester="2026-Fall")
        student = Student(student_no="S1", name="学生", grade=7)
        question = Question(stem="计算 1+1。")
        session.add_all([target, class_, student, question])
        session.flush()
        paper_id, class_id = target.id, class_.id
        session.add_all([
            ClassStudent(class_id=class_id, student_id=student.id),
            PaperQuestion(paper_id=paper_id, question_id=question.id, stem_snapshot=question.stem),
            Paper(title="期中练习·专用X101", created_at=timestamp),
        ])
        session.add_all(Paper(title=f"期中练习·{i}", created_at=timestamp) for i in range(1, 100))
        session.commit()

    path = "/api/v1/papers/"

    def papers(**params: int | str | bool) -> dict | list:
        result = client.get(path, headers=admin_headers, params=params)
        assert result.status_code == 200, result.text
        return result.json()

    first_hundred = papers(limit=100)
    assert len(first_hundred) == 100
    assert all(paper["id"] != paper_id for paper in first_hundred)
    last_page = papers(skip=100, limit=20, include_total=True)
    assert last_page["total"] == 101
    assert [paper["id"] for paper in last_page["items"]] == [paper_id]
    assert papers(keyword="期中练习", status="published", include_total=True) == {
        "items": last_page["items"], "total": 1,
    }
    assert papers(keyword=" 专用_101 ", include_total=True) == {
        "items": last_page["items"], "total": 1,
    }
    assert papers(paper_id=paper_id, limit=1) == last_page["items"]
    assert papers(paper_id=paper_id + 1000, limit=1) == []

    homework = client.post(
        "/api/v1/homework/",
        headers=admin_headers,
        json={"title": f"{title} · 作业", "paper_id": paper_id, "class_ids": [class_id]},
    )
    assert homework.status_code == 201, homework.text
    detail = client.get(f"/api/v1/homework/{homework.json()['id']}", headers=admin_headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["paper_id"] == paper_id
