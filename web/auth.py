"""Local insurance-agent authentication and account provisioning."""

import argparse
from contextlib import asynccontextmanager, closing
from getpass import getpass
import hashlib
import hmac
from html import escape
import os
from pathlib import Path
import re
import secrets
import sqlite3
from string import Template
import time
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool


WEB_DIR = Path(__file__).resolve().parent
PUBLIC_ASSETS = {"/static/css/login.css", "/static/js/login.js"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
SESSION_AGE = 8 * 60 * 60
ATTEMPT_LIMIT = 8
ATTEMPT_WINDOW = 5 * 60
FORM_LIMIT = 16 * 1024
NO_STORE = {"Cache-Control": "no-store"}
LOGIN_HEADERS = {
    **NO_STORE,
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
}


def _database_path() -> Path:
    return Path(os.environ.get("AUTOFORENSIC_AUTH_DB") or WEB_DIR / "data" / "auth.sqlite3")


def _password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)


class AgentStore:
    def __init__(self, path: Path, secret: bytes = b""):
        self.path = path
        self.secret = secret
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS agents (
                    agent_id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    digest BLOB PRIMARY KEY,
                    agent_id TEXT NOT NULL REFERENCES agents(agent_id) ON DELETE CASCADE,
                    expires_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_limits (
                    address TEXT PRIMARY KEY,
                    expires_at INTEGER NOT NULL,
                    attempts INTEGER NOT NULL
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def create_agent(self, email: str, agent_id: str, password: str) -> None:
        email, agent_id = email.strip().casefold(), agent_id.strip().casefold()
        if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", agent_id):
            raise ValueError("Use 1–64 letters, digits, dots, underscores or hyphens for the agent ID.")
        if not 12 <= len(password) <= 1024 or not password.strip():
            raise ValueError("Use a password between 12 and 1024 characters.")

        salt = secrets.token_bytes(16)
        digest = _password_hash(password, salt)
        try:
            with closing(self.connect()) as db, db:
                db.execute("INSERT INTO agents VALUES (?, ?, ?, ?)", (agent_id, email, salt, digest))
        except sqlite3.IntegrityError as exc:
            raise ValueError("That email address or agent ID is already registered.") from exc

    def reserve_attempt(self, address: str) -> int:
        """Reserve before hashing to enforce the limit for concurrent requests."""
        now = int(time.time())
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM login_limits WHERE expires_at <= ?", (now,))
            row = db.execute(
                "SELECT attempts, expires_at FROM login_limits WHERE address = ?", (address,)
            ).fetchone()
            if row and row[0] >= ATTEMPT_LIMIT:
                return row[1] - now
            db.execute(
                "INSERT INTO login_limits VALUES (?, ?, 1) "
                "ON CONFLICT(address) DO UPDATE SET attempts = attempts + 1",
                (address, now + ATTEMPT_WINDOW),
            )
        return 0

    def verify_agent(self, identifier: str, password: str) -> str | None:
        column = "email" if "@" in identifier else "agent_id"
        with closing(self.connect()) as db:
            row = db.execute(
                f"SELECT agent_id, salt, password_hash FROM agents WHERE {column} = ?",
                (identifier.casefold(),),
            ).fetchone()
        # Do the same password work for unknown accounts.
        if row is None:
            _password_hash(password, bytes(16))
            return None
        agent_id, salt, digest = row
        return agent_id if hmac.compare_digest(_password_hash(password, salt), digest) else None

    def _session_digest(self, token: str) -> bytes:
        return hmac.digest(self.secret, token.encode("utf-8"), "sha256")

    def create_session(self, agent_id: str, previous_token: str | None) -> str:
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            if previous_token:
                db.execute("DELETE FROM sessions WHERE digest = ?", (self._session_digest(previous_token),))
            db.execute(
                "INSERT INTO sessions VALUES (?, ?, ?)", (self._session_digest(token), agent_id, now + SESSION_AGE)
            )
        return token

    def has_session(self, token: str) -> bool:
        with closing(self.connect()) as db:
            return db.execute(
                "SELECT 1 FROM sessions WHERE digest = ? AND expires_at > ?",
                (self._session_digest(token), int(time.time())),
            ).fetchone() is not None

    def revoke_session(self, token: str) -> None:
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE digest = ?", (self._session_digest(token),))


@asynccontextmanager
async def agent_auth_lifespan(app: FastAPI):
    secret = os.environ.get("AUTOFORENSIC_AUTH_SECRET", "")
    if secret and not re.fullmatch(r"[\da-fA-F]{64}", secret, flags=re.ASCII):
        raise RuntimeError("AUTOFORENSIC_AUTH_SECRET must be a randomly generated 64-character hex value.")
    app.state.agent_store = AgentStore(_database_path(), bytes.fromhex(secret)) if secret else None
    app.state.agent_allow_http = os.environ.get("AUTOFORENSIC_AUTH_ALLOW_HTTP") == "1"
    try:
        yield
    finally:
        app.state.agent_store = None


def _cookie_name(request: Request) -> str:
    if request.url.scheme == "https":
        return "__Host-autoforensic-agent"
    return "autoforensic-local-agent"


def _same_origin(request: Request, source: str) -> bool:
    try:
        url = urlsplit(source)
        target = urlsplit(str(request.url))
        if url.username is not None or url.password is not None:
            return False
        if url.scheme != target.scheme or url.hostname != target.hostname:
            return False
        default_port = 443 if target.scheme == "https" else 80
        source_port = default_port if url.port is None else url.port
        target_port = default_port if target.port is None else target.port
        return source_port == target_port
    except ValueError:
        return False


def _login_page(status: int = 200, error: str = "", identifier: str = "") -> HTMLResponse:
    template = Template((WEB_DIR / "templates" / "login.html").read_text(encoding="utf-8"))
    return HTMLResponse(
        template.substitute(error=escape(error), identifier=escape(identifier), error_hidden="" if error else "hidden"),
        status_code=status,
        headers=LOGIN_HEADERS,
    )


def _unavailable(request: Request, message: str, status: int):
    if request.url.path == "/login":
        return _login_page(status, message)
    if request.url.path == "/":
        return RedirectResponse("/login", status_code=303, headers=NO_STORE)
    return JSONResponse({"detail": message}, status_code=status, headers=NO_STORE)


def register_agent_auth(app: FastAPI) -> None:
    @app.middleware("http")
    async def require_agent(request: Request, call_next):
        path = request.url.path
        if path in PUBLIC_ASSETS and request.method in {"GET", "HEAD"}:
            return await call_next(request)

        store = getattr(app.state, "agent_store", None)
        if store is None:
            return _unavailable(request, "Agent sign-in is not configured. Contact your administrator.", 503)

        local_http = app.state.agent_allow_http and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
        if request.url.scheme != "https" and not local_http:
            return _unavailable(request, "Agent sign-in requires a secure HTTPS connection.", 403)

        request.state.agent_token = request.cookies.get(_cookie_name(request))
        request.state.agent_authenticated = bool(request.state.agent_token) and await run_in_threadpool(
            store.has_session, request.state.agent_token
        )
        if path != "/login" and not request.state.agent_authenticated:
            if path == "/logout" or not path.startswith(("/api/", "/static/")):
                return RedirectResponse("/login", status_code=303, headers=NO_STORE)
            return JSONResponse({"detail": "Authentication required."}, status_code=401, headers=NO_STORE)

        # Check writes (including sign-in and sign-out) and block authenticated cross-origin reads.
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin is None:
            origin = request.headers.get("referer", "")
        if origin is not None and not _same_origin(request, origin):
            if path == "/login":
                return _login_page(403, "This sign-in request could not be verified. Reload the page and try again.")
            return JSONResponse({"detail": "Request origin not allowed."}, status_code=403, headers=NO_STORE)

        response = await call_next(request)
        response.headers.update(NO_STORE)
        return response

    @app.get("/login", response_class=HTMLResponse, include_in_schema=False)
    async def login_form(request: Request):
        if request.state.agent_authenticated:
            return RedirectResponse("/", status_code=303)
        return _login_page()

    @app.post("/login", response_class=HTMLResponse, include_in_schema=False)
    async def login(request: Request):
        if request.headers.get("content-type", "").partition(";")[0].lower() != "application/x-www-form-urlencoded":
            return _login_page(415, "Submit the sign-in form to continue.")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > FORM_LIMIT:
                return _login_page(413, "The sign-in form is too large.")
            body.extend(chunk)
        try:
            fields = parse_qs(body.decode("utf-8"), keep_blank_values=True, errors="strict", max_num_fields=4)
        except ValueError:
            return _login_page(400, "The sign-in form could not be read.")
        identifier = fields.get("identifier", [""])[0].strip()
        password = fields.get("password", [""])[0]
        if not identifier or not password:
            return _login_page(400, "Enter your email address or agent ID and password.", identifier[:254])
        if len(identifier) > 254 or len(password) > 1024:
            return _login_page(400, "The email address, agent ID, or password is too long.", identifier[:254])

        store = app.state.agent_store
        address = request.client.host if request.client else "unknown"
        retry_after = await run_in_threadpool(store.reserve_attempt, address)
        if retry_after:
            response = _login_page(429, "Too many sign-in attempts. Wait a few minutes and try again.", identifier)
            response.headers["Retry-After"] = str(retry_after)
            return response
        agent_id = await run_in_threadpool(store.verify_agent, identifier, password)
        if agent_id is None:
            return _login_page(401, "The email address, agent ID, or password is incorrect.", identifier)

        token = await run_in_threadpool(store.create_session, agent_id, request.state.agent_token)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(
            _cookie_name(request), token, max_age=SESSION_AGE, httponly=True,
            secure=request.url.scheme == "https", samesite="lax",
        )
        return response

    @app.post("/logout", include_in_schema=False)
    async def logout(request: Request):
        await run_in_threadpool(app.state.agent_store.revoke_session, request.state.agent_token)
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(
            _cookie_name(request), httponly=True, secure=request.url.scheme == "https", samesite="lax",
        )
        return response


def main():
    parser = argparse.ArgumentParser(description="Provision a local AutoForensic AI insurance agent.")
    parser.add_argument("command", choices=["create-agent"])
    parser.parse_args()
    email = input("Agent email address: ")
    agent_id = input("Agent ID: ")
    password = getpass("Password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    try:
        AgentStore(_database_path()).create_agent(email, agent_id, password)
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.error(str(exc))
    print("Insurance agent account created.")


if __name__ == "__main__":
    main()
