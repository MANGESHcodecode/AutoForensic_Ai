"""Provision isolated agents and authenticate the dashboard's test clients."""

from contextlib import contextmanager
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from web.auth import AgentStore


TEST_ORIGIN = "https://testserver"
AGENT_ID = "test-agent"
AGENT_EMAIL = "agent@example.test"


@contextmanager
def provision_test_agent(directory, *, allow_http=False):
    path = directory / "auth.sqlite3"
    password = secrets.token_urlsafe(24)
    with patch.dict("os.environ", {
        "AUTOFORENSIC_AUTH_DB": str(path),
        "AUTOFORENSIC_AUTH_SECRET": secrets.token_hex(32),
        "AUTOFORENSIC_AUTH_ALLOW_HTTP": "1" if allow_http else "0",
    }):
        AgentStore(path).create_agent(AGENT_EMAIL, AGENT_ID, password)
        yield password


@contextmanager
def dashboard_test_client():
    from web.app import app

    with TemporaryDirectory() as directory, provision_test_agent(Path(directory)) as password:
        with TestClient(app, base_url=TEST_ORIGIN, headers={"Origin": TEST_ORIGIN}) as client:
            response = client.post("/login", data={"identifier": AGENT_ID, "password": password}, follow_redirects=False)
            assert response.status_code == 303 and response.headers["location"] == "/"
            yield client


@pytest.fixture
def authenticated_client():
    with dashboard_test_client() as client:
        yield client
