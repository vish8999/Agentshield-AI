from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_project():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"name": "AgentShield AI", "version": "0.1.0", "status": "running"}


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_system_status():
    response = client.get("/api/system/status")
    assert response.status_code == 200
    assert response.json() == {
        "backend": "running", "ai_agent": "not_implemented",
        "security_gateway": "not_implemented", "database": "connected",
        "tool_registry": "ready", "approval_workflow": "not_implemented",
    }
