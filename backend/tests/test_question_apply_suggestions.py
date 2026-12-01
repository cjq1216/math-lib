"""教师确认已有题目打标建议的事务、校验和追加语义。"""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.audit_log import AuditLog


def _json(client, method, path, status=200, **kwargs):
    response = client.request(method, path, **kwargs)
    assert response.status_code == status, response.text
    return response.json()


@pytest.fixture
def teacher_client(client):
    admin = _json(client, "POST", "/api/v1/auth/register", json={
        "username": "admin", "password": "password123", "real_name": "系统管理员",
    })
    teacher = _json(client, "POST", "/api/v1/users/", 201, json={
        "username": "teacher", "password": "password123", "real_name": "数学教师", "role": "teacher",
    }, headers={"Authorization": f"Bearer {admin['access_token']}"})
    login = _json(client, "POST", "/api/v1/auth/login", data={
        "username": "teacher", "password": "password123",
    })
    client.headers["Authorization"] = f"Bearer {login['access_token']}"
    return client, teacher["id"]


def _knowledge_id(client, code):
    return _json(client, "POST", "/api/v1/knowledge/", 201, json={
        "code": code, "name": code, "grade": 7,
    })["id"]


def _question_url(client, **fields):
    question_id = _json(client, "POST", "/api/v1/questions/", 201, json={
        "stem": "解方程 $x+1=0$", "question_type": "fill", "difficulty": 2,
        "answer": "$x=-1$", "analysis": "移项", **fields,
    })["id"]
    return f"/api/v1/questions/{question_id}"


def _apply_events(engine, question_id):
    with Session(engine) as session:
        return session.exec(select(AuditLog).where(
            AuditLog.action == "apply_suggestions", AuditLog.resource_id == question_id,
        ).order_by(AuditLog.id)).all()


def test_apply_selected_suggestions_appends_without_replacing_existing_work(teacher_client, test_engine):
    client, teacher_id = teacher_client
    primary = _knowledge_id(client, "方程基础")
    secondary = _knowledge_id(client, "移项")
    suggested = _knowledge_id(client, "等式性质")
    question_url = _question_url(
        client, tags=["  人工标签  ", "课堂"], knowledge_points=[
            {"kp_id": primary, "is_primary": True, "weight": 0.7},
            {"kp_id": secondary, "is_primary": False, "weight": 0.4},
        ],
    )
    before = _json(client, "GET", question_url)
    apply_url = f"{question_url}/apply-suggestions"
    selected = {
        "question_type": "solution",
        "tags": ["人工标签", " 等式 ", "课堂", "基础", "等式"],
        "knowledge_point_ids": [suggested, primary, suggested],
    }
    assert _json(client, "POST", apply_url, json=selected) == {"id": before["id"]}
    assert _json(client, "POST", apply_url, json=selected) == {"id": before["id"]}
    assert _json(client, "POST", apply_url, json={}) == {"id": before["id"]}

    after = _json(client, "GET", question_url)
    assert after == {
        **before,
        "question_type": "solution",
        "tags": ["  人工标签  ", "课堂", "等式", "基础"],
        "knowledge_points": [
            before["knowledge_points"][0],
            {"kp_id": suggested, "is_primary": False, "weight": 1.0},
            before["knowledge_points"][1],
        ],
    }

    _json(client, "POST", apply_url, json={"difficulty": 4, "tags": [], "knowledge_point_ids": []})
    assert _json(client, "GET", question_url) == {**after, "difficulty": 4}

    first, second = _apply_events(test_engine, before["id"])
    assert first.user_id == second.user_id == teacher_id
    assert first.resource_type == second.resource_type == "question"
    assert first.changes == {
        "question_type": "solution", "added_tags": ["等式", "基础"],
        "added_knowledge_point_ids": [suggested],
    }
    assert second.changes == {"difficulty": 4}


def test_apply_rejects_invalid_suggestions_before_any_mutation(teacher_client, test_engine):
    client, _ = teacher_client
    enabled = _knowledge_id(client, "有理数")
    disabled = _knowledge_id(client, "停用知识点")
    _json(client, "DELETE", f"/api/v1/knowledge/{disabled}")
    question_url = _question_url(client, tags=["人工标签"])
    before = _json(client, "GET", question_url)
    apply_url = f"{question_url}/apply-suggestions"
    payload = {"question_type": "solution", "difficulty": 5, "tags": ["新标签"], "knowledge_point_ids": [enabled]}

    for invalid in (
        {"question_type": "unsupported"}, {"question_type": None}, {"difficulty": 6},
        {"difficulty": True}, {"tags": [" "]}, {"knowledge_point_ids": [True]},
        {"knowledge_point_ids": [0]}, {"knowledge_point_ids": [enabled, disabled, 99_999]},
        {"created_by": 1},
    ):
        _json(client, "POST", apply_url, 422, json=payload | invalid)
    assert _json(client, "GET", question_url) == before
    assert not _apply_events(test_engine, before["id"])

    _json(client, "POST", "/api/v1/questions/99999/apply-suggestions", 404, json=payload)
    _json(client, "DELETE", question_url)
    _json(client, "POST", apply_url, 404, json=payload)


def test_apply_rolls_back_if_audit_insert_fails(teacher_client, test_engine):
    client, _ = teacher_client
    kp_id = _knowledge_id(client, "等式")
    question_url = _question_url(client, tags=["人工标签"])
    before = _json(client, "GET", question_url)
    with test_engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER reject_apply_audit BEFORE INSERT ON audit_log
            WHEN NEW.action = 'apply_suggestions'
            BEGIN SELECT RAISE(ABORT, 'apply audit blocked'); END;
        """)

    with pytest.raises(IntegrityError, match="apply audit blocked"):
        client.post(f"{question_url}/apply-suggestions", json={
            "question_type": "solution", "difficulty": 5, "tags": ["新标签"], "knowledge_point_ids": [kp_id],
        })

    assert _json(client, "GET", question_url) == before
    assert not _apply_events(test_engine, before["id"])
