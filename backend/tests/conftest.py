import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.database import company
from app.main import app
from app.services.executor import ToolExecutor


@pytest.fixture(autouse=True)
def engine(tmp_path, monkeypatch):
    bind = create_engine("sqlite:///" + (tmp_path / "fixture.db").as_posix())
    monkeypatch.setattr(company, "engine", bind)
    company.initialize(bind)
    yield bind
    bind.dispose()


@pytest.fixture
def client(engine):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def executor(engine):
    return ToolExecutor(engine)


@pytest.fixture
def synthetic_executor(engine, monkeypatch):
    # Only this isolated test fixture substitutes the future authorization step.
    from app.services import executor
    monkeypatch.setattr(executor.gateway, "assess", lambda *args: ["isolated-handler-test"])
    return ToolExecutor(engine)
