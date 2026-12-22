"""Health endpoint tests. Tests using real_settings need the Docker database running."""

import json
import socket

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app

SECRET = "super-secret-value"


@pytest.fixture
def real_settings() -> Settings:
    return Settings()


@pytest.fixture
def unreachable_settings() -> Settings:
    """Settings pointing at a local port where nothing is listening."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return Settings(
        postgres_user="secret-user",
        postgres_password=SecretStr(SECRET),
        postgres_db="secret-db",
        postgres_host="127.0.0.1",
        postgres_port=port,
    )


def test_live_works_without_database(unreachable_settings: Settings) -> None:
    with TestClient(create_app(unreachable_settings)) as client:
        response = client.get("/api/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_with_database(real_settings: Settings) -> None:
    with TestClient(create_app(real_settings)) as client:
        response = client.get("/api/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_ready_without_database(
    unreachable_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    with TestClient(create_app(unreachable_settings)) as client:
        response = client.get("/api/health/ready")
    assert response.status_code == 503
    # The exact body proves that no host, user or error text is exposed.
    assert response.json() == {"status": "unavailable", "database": "unavailable"}
    logs = capsys.readouterr().out
    assert "database check failed" in logs
    assert SECRET not in logs


def test_wrong_password_is_not_leaked(
    real_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = real_settings.model_copy(update={"postgres_password": SecretStr(SECRET)})
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable"}
    logs = capsys.readouterr().out
    assert "password authentication failed" in logs
    assert SECRET not in logs


def test_request_id_is_returned_and_logged(
    unreachable_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    with TestClient(create_app(unreachable_settings)) as client:
        response = client.get("/api/health/live", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"
    entries = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    finished = next(e for e in entries if e["message"] == "request finished")
    assert finished["request_id"] == "abc-123"
    assert finished["path"] == "/api/health/live"
    assert finished["status"] == 200


def test_unsafe_request_id_is_replaced(unreachable_settings: Settings) -> None:
    with TestClient(create_app(unreachable_settings)) as client:
        response = client.get("/api/health/live", headers={"X-Request-ID": "bad id {}"})
    assert len(response.headers["X-Request-ID"]) == 32
