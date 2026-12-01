"""Verify atomic draft imports and resumable background embedding without a provider."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session, select

from app import main
from app.api.v1 import llm as llm_module
from app.models.audit_log import AuditLog
from app.models.background_task import BackgroundTask, TaskStatus, TaskType
from app.models.question import Question
from app.models.question_embedding import QuestionEmbedding

COMMIT_URL = "/api/v1/llm/commit-drafts"
TASKS_URL = "/api/v1/llm/tasks"


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={"username": "import-admin", "password": "AdminPassword123", "real_name": "导入管理员"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_teacher(client: TestClient, admin_headers: dict[str, str], username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={"username": username, "password": "TeacherPassword123", "real_name": username, "role": "teacher"},
    )
    assert response.status_code == 201, response.text
    response = client.post("/api/v1/auth/login", data={"username": username, "password": "TeacherPassword123"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _drafts(*stems: str) -> dict:
    return {"questions": [{"stem": stem, "question_type": "solution", "answer": "1"} for stem in stems]}


def test_draft_commit_sends_response_before_embedding_and_replays_same_batch(
    client, test_engine, admin_headers, monkeypatch,
):
    response_sent: asyncio.Event
    tasks_at_response: list[tuple[int, TaskStatus, list[int]]] = []
    calls: list[str] = []

    async def observe_response(scope, receive, send):
        nonlocal response_sent
        response_sent = asyncio.Event()

        async def observe_send(message):
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                with Session(test_engine) as session:
                    task = session.exec(select(BackgroundTask)).one()
                    ids = list(session.exec(select(Question.id).order_by(Question.id)))
                    tasks_at_response.append((task.id, task.status, ids))
                await send(message)
                response_sent.set()
            else:
                await send(message)

        await client.app(scope, receive, observe_send)

    async def embedding_waits_for_http(text: str) -> list[float]:
        await asyncio.wait_for(response_sent.wait(), timeout=1)
        calls.append(text)
        return [1.0, 0.0]

    monkeypatch.setattr(llm_module, "embed_text", embedding_waits_for_http)
    payload = _drafts("解一元一次方程。")
    response = TestClient(observe_response).post(COMMIT_URL, headers=admin_headers, json=payload)
    assert response.status_code == 200, response.text
    committed = response.json()
    task_id = committed["embedding_task_id"]
    question_id, = committed["question_ids"]
    persisted_task_id, status, saved_ids = tasks_at_response[0]
    assert persisted_task_id == task_id
    assert status in (TaskStatus.PENDING, TaskStatus.RUNNING)
    assert saved_ids == [question_id]
    assert len(calls) == 1

    replay = client.post(COMMIT_URL, headers=admin_headers, json={**payload, "source_id": None})
    assert replay.status_code == 200, replay.text
    assert replay.json() == committed
    assert len(calls) == 1
    with Session(test_engine) as session:
        assert session.exec(select(Question.id)).all() == [question_id]
        assert session.exec(select(BackgroundTask.id)).all() == [task_id]
        assert session.get(QuestionEmbedding, question_id).embedding == [1.0, 0.0]
        assert len(session.exec(select(AuditLog).where(AuditLog.action == "commit_split_drafts")).all()) == 1


def test_draft_commit_rolls_back_questions_and_task_when_audit_insert_fails(
    client, test_engine, admin_headers, monkeypatch,
):
    async def embed_offline(_text: str) -> list[float]:
        return [1.0, 0.0]

    def fail_audit(_mapper, _connection, audit: AuditLog) -> None:
        if audit.action == "commit_split_drafts":
            raise RuntimeError("audit insert failed")

    monkeypatch.setattr(llm_module, "embed_text", embed_offline)
    payload = _drafts("第一道待入库题", "第二道待入库题")
    event.listen(AuditLog, "before_insert", fail_audit)
    try:
        with pytest.raises(RuntimeError, match="audit insert failed"):
            client.post(COMMIT_URL, headers=admin_headers, json=payload)
    finally:
        event.remove(AuditLog, "before_insert", fail_audit)

    with Session(test_engine) as session:
        assert session.exec(select(Question.id)).all() == []
        assert session.exec(select(BackgroundTask.id)).all() == []

    retry = client.post(COMMIT_URL, headers=admin_headers, json=payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["created_count"] == 2


def test_partial_import_embedding_retries_only_missing_vectors_and_checks_owner(
    client, test_engine, admin_headers, monkeypatch,
):
    owner_headers = _create_teacher(client, admin_headers, "owner")
    other_headers = _create_teacher(client, admin_headers, "other")
    owner_headers["Idempotency-Key"] = "split-123"
    calls: list[str] = []
    provider_available = False

    async def embed_maybe(text: str) -> list[float] | None:
        calls.append(text.split()[0])
        return [1.0, 0.0] if provider_available or text.startswith("成功题") else None

    monkeypatch.setattr(llm_module, "embed_text", embed_maybe)
    response = client.post(COMMIT_URL, headers=owner_headers, json=_drafts("成功题", "失败题"))
    assert response.status_code == 200, response.text
    task_id = response.json()["embedding_task_id"]
    success_id, failed_id = response.json()["question_ids"]
    task_url = f"{TASKS_URL}/{task_id}"
    task = client.get(task_url, headers=owner_headers).json()
    assert task["status"] == "partial_success"
    assert task["result"]["failed_question_ids"] == [failed_id]
    assert task["result"]["stored_count"] == 1
    assert client.get(f"/api/v1/questions/{failed_id}", headers=owner_headers).status_code == 200

    conflict = client.post(COMMIT_URL, headers=owner_headers, json=_drafts("改动已提交的批次"))
    assert conflict.status_code == 409, conflict.text
    assert client.get(task_url, headers=other_headers).status_code == 403
    assert client.post(f"{task_url}/retry", headers=other_headers).status_code == 403

    provider_available = True
    retry = client.post(f"{task_url}/retry", headers=owner_headers)
    assert retry.status_code == 200, retry.text
    assert retry.json()["task_id"] == task_id
    task = client.get(task_url, headers=owner_headers).json()
    assert task["status"] == "success"
    assert task["result"]["stored_count"] == 2
    assert calls == ["成功题", "失败题", "失败题"]
    with Session(test_engine) as session:
        assert session.exec(select(Question.id).order_by(Question.id)).all() == [success_id, failed_id]
        assert session.exec(select(BackgroundTask.id)).all() == [task_id]


@pytest.mark.asyncio
async def test_lifespan_recovers_interrupted_import_tasks_from_stored_question_ids(
    client, test_engine, admin_headers, monkeypatch,
):
    async def embed_before_shutdown(text: str) -> list[float] | None:
        return [1.0, 0.0] if text.startswith("已有向量") else None

    monkeypatch.setattr(llm_module, "embed_text", embed_before_shutdown)
    response = client.post(COMMIT_URL, headers=admin_headers, json=_drafts("已有向量", "仍缺向量"))
    assert response.status_code == 200, response.text
    task_id = response.json()["embedding_task_id"]
    _, missing_id = response.json()["question_ids"]
    with Session(test_engine) as session:
        task = session.get(BackgroundTask, task_id)
        assert task.task_type == TaskType.EMBED_IMPORTED_QUESTIONS
        task.status = TaskStatus.RUNNING
        task.finished_at = None
        task.result = None
        session.commit()

    calls: list[str] = []
    resumed = asyncio.Event()

    async def embed_after_restart(text: str) -> list[float]:
        calls.append(text.split()[0])
        resumed.set()
        return [0.0, 1.0]

    monkeypatch.setattr(llm_module, "embed_text", embed_after_restart)
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setattr(main, "_ensure_data_dirs", lambda: None)
    monkeypatch.setattr(main, "_setup_logging", lambda: None)
    async with main.lifespan(client.app):
        await asyncio.wait_for(resumed.wait(), timeout=1)

    assert calls == ["仍缺向量"]
    with Session(test_engine) as session:
        task = session.get(BackgroundTask, task_id)
        assert task.status == TaskStatus.SUCCESS
        assert task.result["stored_count"] == 2
        assert session.get(QuestionEmbedding, missing_id).embedding == [0.0, 1.0]


def test_failed_embedding_does_not_repeat_import_or_retry_implicitly(client, admin_headers, monkeypatch):
    calls: list[str] = []

    async def unavailable(text: str) -> None:
        calls.append(text)
        raise RuntimeError("simulated embedding failure")

    monkeypatch.setattr(llm_module, "embed_text", unavailable)
    payload = _drafts("向量服务不可用时也可入库")
    response = client.post(COMMIT_URL, headers=admin_headers, json=payload)
    assert response.status_code == 200, response.text
    task_url = f"{TASKS_URL}/{response.json()['embedding_task_id']}"
    task = client.get(task_url, headers=admin_headers).json()
    assert task["status"] == "failed"
    assert task["result"]["failed_question_ids"] == response.json()["question_ids"]

    replay = client.post(COMMIT_URL, headers=admin_headers, json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json() == response.json()
    assert len(calls) == 1

    async def available(_text: str) -> list[float]:
        return [1.0, 0.0]

    monkeypatch.setattr(llm_module, "embed_text", available)
    retry = client.post(f"{task_url}/retry", headers=admin_headers)
    assert retry.status_code == 200, retry.text
    assert client.get(task_url, headers=admin_headers).json()["status"] == "success"
