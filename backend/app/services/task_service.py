"""
后台任务管理服务

替代同步 LLM 调用：
- 教师点"切题" → 创建 task → 立即返回 task_id
- 后台协程跑 LLM → 更新 task 状态
- 前端轮询查 task 状态

当前使用 FastAPI BackgroundTasks 执行，任务记录持久化在数据库中。
"""

import traceback
from typing import Any, Callable

from loguru import logger
from sqlalchemy import update
from sqlmodel import Session, select

from app.core.datetime_utils import utc_now
from app.models.background_task import BackgroundTask, TaskStatus, TaskType
from app.models.user import User
from app.services.audit_service import add_audit_event


def create_task(
    session: Session,
    task_type: TaskType,
    payload: dict[str, Any] | None = None,
    resource_type: str | None = None,
    resource_id: int | None = None,
    created_by: int | None = None,
    idempotency_key: str | None = None,
) -> BackgroundTask:
    """向当前事务添加待处理任务，由调用方与业务数据一起提交。"""
    task = BackgroundTask(
        task_type=task_type,
        status=TaskStatus.PENDING,
        payload=payload,
        resource_type=resource_type,
        resource_id=resource_id,
        created_by=created_by,
        idempotency_key=idempotency_key,
    )
    session.add(task)
    session.flush()
    return task


def start_task(session: Session, task_id: int) -> None:
    """标记任务开始执行"""
    task = session.get(BackgroundTask, task_id)
    if not task:
        return
    task.status = TaskStatus.RUNNING
    task.started_at = utc_now()
    session.add(task)
    session.commit()
    logger.info(f"[BackgroundTask #{task_id}] ({task.task_type.value}) 开始执行")

def update_progress(
    session: Session,
    task_id: int,
    progress: int,
    message: str | None = None,
) -> None:
    """更新任务进度（0-100）"""
    task = session.get(BackgroundTask, task_id)
    if not task:
        return
    task.progress = min(100, max(0, progress))
    if message:
        task.progress_message = message[:500]  # 截断防超长
    session.add(task)
    session.commit()


def finish_task(
    session: Session,
    task_id: int,
    result: dict[str, Any] | None = None,
    partial: bool = False,
) -> None:
    """标记任务成功完成（可指定是否为部分成功）"""
    task = session.get(BackgroundTask, task_id)
    if not task:
        return
    task.status = TaskStatus.PARTIAL_SUCCESS if partial else TaskStatus.SUCCESS
    task.progress = 100
    task.result = result or {}
    task.finished_at = utc_now()
    session.add(task)
    session.commit()
    logger.info(f"[BackgroundTask #{task_id}] ({task.task_type.value}) 执行完成: {task.status.value}")


def fail_task(
    session: Session,
    task_id: int,
    error: Exception,
) -> None:
    """标记任务失败"""
    task = session.get(BackgroundTask, task_id)
    if not task:
        return
    task.status = TaskStatus.FAILED
    task.error_message = str(error)[:2000]
    task.error_traceback = traceback.format_exc()[:5000]
    task.finished_at = utc_now()
    session.add(task)
    actor = session.get(User, task.created_by) if task.created_by else None
    add_audit_event(
        session,
        action="background_failed",
        resource_type="background_task",
        actor=actor,
        resource_id=task.id,
        changes={"task_type": task.task_type.value, "error_type": type(error).__name__},
    )
    session.commit()
    logger.error(
        f"[BackgroundTask #{task_id}] ({task.task_type.value}) 任务失败: {error} | "
        f"错误类型: {type(error).__name__}"
    )

def cancel_task(
    session: Session,
    task_id: int,
) -> None:
    """标记任务取消"""
    task = session.get(BackgroundTask, task_id)
    if not task or task.status in (TaskStatus.SUCCESS, TaskStatus.PARTIAL_SUCCESS, TaskStatus.FAILED):
        return
    task.status = TaskStatus.CANCELLED
    task.finished_at = utc_now()
    session.add(task)
    session.commit()


def recover_orphaned_tasks(session: Session) -> int:
    """将无法从持久化参数恢复的遗留任务标记为中断。"""

    stale_tasks = session.exec(
        select(BackgroundTask).where(
            BackgroundTask.status.in_([TaskStatus.RUNNING, TaskStatus.PENDING]),
            BackgroundTask.task_type != TaskType.EMBED_IMPORTED_QUESTIONS,
        )
    ).all()
    count = len(stale_tasks)
    for t in stale_tasks:
        t.status = TaskStatus.FAILED
        t.error_message = "服务重启导致任务中断，请重新提交。"
        t.finished_at = utc_now()
        session.add(t)
    if count > 0:
        session.commit()
    return count


def recover_import_embedding_tasks(session: Session) -> list[int]:
    """将中断的入库向量任务放回队列，并返回待运行任务的 ID。"""
    session.exec(
        update(BackgroundTask)
        .where(
            BackgroundTask.task_type == TaskType.EMBED_IMPORTED_QUESTIONS,
            BackgroundTask.status == TaskStatus.RUNNING,
        )
        .values(status=TaskStatus.PENDING, started_at=None, progress=0, progress_message=None)
    )
    task_ids = session.exec(
        select(BackgroundTask.id)
        .where(
            BackgroundTask.task_type == TaskType.EMBED_IMPORTED_QUESTIONS,
            BackgroundTask.status == TaskStatus.PENDING,
        )
        .order_by(BackgroundTask.id)
    ).all()
    session.commit()
    return list(task_ids)


def schedule_task(
    background_tasks,
    session: Session,
    task_type: TaskType,
    func: Callable,
    payload: dict[str, Any] | None = None,
    resource_type: str | None = None,
    resource_id: int | None = None,
    created_by: int | None = None,
    **func_kwargs,
) -> BackgroundTask:
    """登记由自身维护状态的后台函数；调用方须提交任务事务。"""
    task = create_task(
        session=session,
        task_type=task_type,
        payload=payload,
        resource_type=resource_type,
        resource_id=resource_id,
        created_by=created_by,
    )

    background_tasks.add_task(func, task.id, **func_kwargs)

    return task
