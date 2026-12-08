"""Accounts, sessions and per-user project isolation. Needs PostgreSQL (run inside the worker image)."""
import uuid
import zipfile
import io

from fastapi.testclient import TestClient

from conftest import PASSWORD, new_user_client


def anon() -> TestClient:
    from app.main import app
    return TestClient(app)


def tiny_apk() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", b"\x03\x00")
        z.writestr("classes.dex", b"dex\n035\x00")
    return buf.getvalue()


def test_requires_login():
    c = anon()
    for method, url in [("get", "/api/projects"), ("get", f"/api/projects/{uuid.uuid4()}"),
                        ("get", f"/api/projects/{uuid.uuid4()}/tree"), ("get", "/api/auth/me"),
                        ("get", f"/api/projects/{uuid.uuid4()}/export/upload")]:
        assert getattr(c, method)(url).status_code == 401, url
    r = c.post("/api/projects", files={"file": ("a.apk", tiny_apk())}, data={"ownership_attested": "true"})
    assert r.status_code == 401


def test_register_login_logout():
    c = new_user_client()
    me = c.get("/api/auth/me").json()
    assert me["email"] == c.email and "password" not in str(me).lower()
    # duplicate email (case-insensitive)
    r = anon().post("/api/auth/register", json={"email": c.email.upper(), "name": "x", "password": PASSWORD})
    assert r.status_code == 409
    # weak password
    r = anon().post("/api/auth/register", json={"email": "w@example.test", "name": "x", "password": "short"})
    assert r.status_code == 422

    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401

    a = anon()
    assert a.post("/api/auth/login", json={"email": c.email, "password": "wrong password!"}).status_code == 401
    assert a.post("/api/auth/login", json={"email": "nobody@example.test", "password": PASSWORD}).status_code == 401
    r = a.post("/api/auth/login", json={"email": c.email, "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert a.get("/api/auth/me").status_code == 200


def test_lockout_after_failed_logins():
    c = new_user_client()
    a = anon()
    for _ in range(8):
        a.post("/api/auth/login", json={"email": c.email, "password": "wrong password!"})
    r = a.post("/api/auth/login", json={"email": c.email, "password": PASSWORD})
    assert r.status_code == 429  # even the right password is refused while locked


def test_logout_all_and_password_change_revoke_sessions():
    c1 = new_user_client()
    c2 = anon()
    assert c2.post("/api/auth/login", json={"email": c1.email, "password": PASSWORD}).status_code == 200
    r = c1.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "another long pass"})
    assert r.status_code == 200
    assert c1.get("/api/auth/me").status_code == 200   # current device gets a fresh cookie
    assert c2.get("/api/auth/me").status_code == 401   # other device signed out
    assert c1.post("/api/auth/logout-all").status_code == 204
    assert c1.get("/api/auth/me").status_code == 401


def test_tampered_cookie_rejected():
    c = new_user_client()
    import base64
    import json
    token = c.cookies.get("re_session")
    header, payload, sig = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["sub"] = str(uuid.uuid4())  # try to impersonate someone else, keeping the old signature
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    c.cookies.clear()
    c.cookies.set("re_session", f"{header}.{forged}.{sig}")
    assert c.get("/api/auth/me").status_code == 401
    c.cookies.clear()
    c.cookies.set("re_session", token)
    assert c.get("/api/auth/me").status_code == 200


def test_users_cannot_see_each_others_projects():
    alice, bob = new_user_client(), new_user_client()
    r = alice.post("/api/projects", files={"file": ("a.apk", tiny_apk())}, data={"ownership_attested": "true"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]

    assert [p["id"] for p in alice.get("/api/projects").json()] == [pid]
    assert bob.get("/api/projects").json() == []
    for method, url in [
        ("get", f"/api/projects/{pid}"), ("get", f"/api/projects/{pid}/tree"),
        ("get", f"/api/projects/{pid}/search?q=abc"), ("get", f"/api/projects/{pid}/export/upload"),
        ("get", f"/api/projects/{pid}/files/{uuid.uuid4()}"), ("post", f"/api/projects/{pid}/reanalyze"),
        ("delete", f"/api/projects/{pid}"),
    ]:
        assert getattr(bob, method)(url).status_code == 404, url
    r = bob.post(f"/api/projects/{pid}/explain", json={"scope": "project"})
    assert r.status_code == 404
    r = bob.put(f"/api/projects/{pid}/files/{uuid.uuid4()}", json={"content": "x"})
    assert r.status_code == 404

    assert alice.get(f"/api/projects/{pid}").status_code == 200
    # don't leave a queued job for the worker-based tests to pick up
    assert alice.get(f"/api/projects/{pid}/export/upload").status_code == 200
    from app.db import SessionLocal
    from app.models import AnalysisJob
    with SessionLocal() as s:
        s.query(AnalysisJob).filter(AnalysisJob.project_id == uuid.UUID(pid)).delete()
        s.commit()
    assert alice.delete(f"/api/projects/{pid}").status_code == 204
