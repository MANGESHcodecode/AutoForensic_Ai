from contextlib import closing
import secrets

from fastapi.testclient import TestClient
import pytest

from tests.auth_helpers import AGENT_EMAIL, AGENT_ID, TEST_ORIGIN, provision_test_agent
from web import auth
from web.app import app


@pytest.fixture
def agent(tmp_path):
    with provision_test_agent(tmp_path) as password:
        with TestClient(app, base_url=TEST_ORIGIN, follow_redirects=False) as client:
            yield client, password


def login(client, password, identifier=AGENT_ID):
    return client.post(
        "/login", headers={"Origin": TEST_ORIGIN}, data={"identifier": identifier, "password": password}
    )


def test_login_page_assets_and_protected_routes(agent):
    client, _ = agent
    dashboard = client.get("/")
    assert dashboard.status_code == 303 and dashboard.headers["location"] == "/login"
    page = client.get("/login")
    assert page.status_code == 200 and "Welcome Back" in page.text
    assert page.headers["cache-control"] == "no-store"
    for asset in auth.PUBLIC_ASSETS:
        assert client.get(asset).status_code == 200
    for method, path in (
        ("GET", "/api/vehicle-claims"), ("POST", "/api/vehicle-claim/create"),
        ("GET", "/static/artifacts/claim.jpg"), ("GET", "/static/css/../artifacts/claim.jpg"),
    ):
        assert client.request(method, path).status_code == 401
    assert client.get("/docs").status_code == 303


@pytest.mark.parametrize("identifier", [AGENT_ID.upper(), f" {AGENT_EMAIL.upper()} "])
def test_login_and_dashboard(agent, identifier):
    client, password = agent
    signed_in = login(client, password, identifier)
    assert signed_in.status_code == 303 and signed_in.headers["location"] == "/"
    cookie = signed_in.headers["set-cookie"]
    assert cookie.startswith("__Host-autoforensic-agent=")
    assert all(attribute in cookie for attribute in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    dashboard = client.get("/")
    assert dashboard.status_code == 200 and "btnRegisterClaim" in dashboard.text
    assert client.get("/api/vehicle-claims").status_code == 200
    assert client.get("/login").headers["location"] == "/"


def test_invalid_credentials_are_generic_and_empty_fields_are_validated(agent):
    client, _ = agent
    wrong_password = secrets.token_urlsafe(24)
    known = login(client, wrong_password)
    unknown = login(client, wrong_password, '<not-an-agent>')
    assert known.status_code == unknown.status_code == 401
    message = "The email address, agent ID, or password is incorrect."
    assert message in known.text and message in unknown.text
    assert "&lt;not-an-agent&gt;" in unknown.text and "<not-an-agent>" not in unknown.text
    assert wrong_password not in known.text
    for identifier, password in [(" ", wrong_password), (AGENT_ID, "")]:
        empty = login(client, password, identifier)
        assert empty.status_code == 400
        assert "Enter your email address or agent ID and password." in empty.text


def test_csrf_and_logout_invalidate_the_server_session(agent):
    client, password = agent
    data = {"identifier": AGENT_ID, "password": password}
    assert client.post("/login", data=data).status_code == 403
    assert client.post("/login", data=data, headers={"Origin": "https://unrelated.test"}).status_code == 403
    assert login(client, password).status_code == 303
    name = "__Host-autoforensic-agent"
    token = client.cookies[name]
    assert client.get("/logout").status_code == 405
    assert client.post("/logout").status_code == 403
    assert client.delete("/api/registry/records", headers={"Origin": "https://unrelated.test"}).status_code == 403
    assert client.get("/api/vehicle-claims", headers={"Origin": "https://unrelated.test"}).status_code == 403
    assert client.get("/api/vehicle-claims").status_code == 200
    logged_out = client.post("/logout", headers={"Referer": f"{TEST_ORIGIN}/"})
    assert logged_out.status_code == 303 and logged_out.headers["location"] == "/login"
    assert name not in client.cookies
    assert client.get("/api/vehicle-claims", headers={"Cookie": f"{name}={token}"}).status_code == 401


def test_new_login_rotates_token_and_sessions_expire(agent):
    client, password = agent
    name = "__Host-autoforensic-agent"
    login(client, password)
    old_token = client.cookies[name]
    login(client, password)
    assert client.cookies[name] != old_token
    assert client.get("/api/vehicle-claims", headers={"Cookie": f"{name}={old_token}"}).status_code == 401
    with closing(app.state.agent_store.connect()) as db, db:
        db.execute("UPDATE sessions SET expires_at = 0")
    assert client.get("/api/vehicle-claims").status_code == 401


def test_rate_limit_and_window_reset(agent, monkeypatch):
    client, password = agent
    monkeypatch.setattr(auth, "ATTEMPT_LIMIT", 2)
    wrong_password = secrets.token_urlsafe(24)
    assert login(client, wrong_password).status_code == 401
    assert login(client, wrong_password, "another-agent").status_code == 401
    limited = login(client, password)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
    with closing(app.state.agent_store.connect()) as db, db:
        db.execute("UPDATE login_limits SET expires_at = 0")
    assert login(client, password).status_code == 303


def test_credentials_and_tokens_are_not_stored_in_plaintext(agent):
    client, password = agent
    login(client, password)
    token = client.cookies["__Host-autoforensic-agent"]
    database = app.state.agent_store.path.read_bytes()
    assert password.encode() not in database
    assert token.encode() not in database


def test_missing_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv("AUTOFORENSIC_AUTH_SECRET", raising=False)
    with TestClient(app, base_url=TEST_ORIGIN, follow_redirects=False) as client:
        assert client.get("/").headers["location"] == "/login"
        assert client.get("/login").status_code == 503
        assert client.get("/api/vehicle-claims").status_code == 503
