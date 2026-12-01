"""Backend test fixtures。"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import app.api.v1.llm as llm_module
from app import models as _models  # noqa: F401
from app.core import database
from app.core.database import get_session
from app.main import app


@pytest.fixture
def test_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(test_engine):
    def override_get_session():
        with Session(test_engine, expire_on_commit=False) as session:
            yield session

    # BackgroundTasks 工作函数直连 SessionLocal（生产语义如此），
    # 测试中必须一并指向测试引擎，否则任务线程访问真实文件库。
    test_session_local = sessionmaker(
        test_engine, class_=Session, expire_on_commit=False
    )
    original_database_local = database.SessionLocal
    original_llm_local = llm_module.SessionLocal
    database.SessionLocal = test_session_local
    llm_module.SessionLocal = test_session_local

    app.dependency_overrides[get_session] = override_get_session
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        app.dependency_overrides.clear()
        database.SessionLocal = original_database_local
        llm_module.SessionLocal = original_llm_local
