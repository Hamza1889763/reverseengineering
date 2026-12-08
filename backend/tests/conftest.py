import os
import uuid

import pytest

# Tests use their own database so they never touch real accounts/projects.
# Must run before anything imports app.config / app.db.
_base = os.environ.get("DATABASE_URL", "postgresql+psycopg://re:re@localhost:5432/re")
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", _base.rsplit("/", 1)[0] + "/re_test")
os.environ["DATABASE_URL"] = TEST_DB_URL


def _ensure_test_db() -> None:
    import psycopg
    admin_url = TEST_DB_URL.replace("postgresql+psycopg://", "postgresql://").rsplit("/", 1)[0] + "/postgres"
    name = TEST_DB_URL.rsplit("/", 1)[1]
    with psycopg.connect(admin_url, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(f'CREATE DATABASE "{name}"')


try:
    _ensure_test_db()
except Exception:  # no database available: DB-backed tests will fail/skip on their own
    pass

from fastapi.testclient import TestClient  # noqa: E402

PASSWORD = "correct horse battery"


def new_user_client() -> TestClient:
    """A TestClient signed in as a brand-new user (cookie kept by the client)."""
    from app.main import app
    c = TestClient(app)
    c.__enter__()
    email = f"t-{uuid.uuid4().hex[:10]}@example.test"
    r = c.post("/api/auth/register", json={"email": email, "name": "Test User", "password": PASSWORD})
    assert r.status_code == 201, r.text
    c.email = email  # type: ignore[attr-defined]
    return c


@pytest.fixture(scope="module")
def client():
    c = new_user_client()
    yield c
    c.__exit__(None, None, None)
