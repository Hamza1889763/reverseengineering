"""End-to-end: upload APK -> worker runs real JADX + Apktool -> browse, search, edit, export.

Needs PostgreSQL (DATABASE_URL) and jadx/apktool on PATH; run inside the worker image:
    docker compose run --rm worker pytest -q tests
Set TEST_APK to the fixture APK (built with `apktool b tests/fixtures/hello`).
"""
import io
import os
import shutil
import zipfile
from pathlib import Path

import pytest

APK = os.environ.get("TEST_APK")
pytestmark = pytest.mark.skipif(
    not APK or not shutil.which("jadx") or not shutil.which("apktool"),
    reason="needs TEST_APK, jadx and apktool",
)


def test_full_apk_flow(client):
    from app.worker import runner

    # validation
    r = client.post("/api/projects", files={"file": ("x.apk", b"nope")}, data={"ownership_attested": "true"})
    assert r.status_code == 415
    r = client.post("/api/projects", files={"file": ("x.apk", open(APK, "rb"))},
                    data={"ownership_attested": "false"})
    assert r.status_code == 400

    r = client.post("/api/projects", files={"file": ("hello.apk", open(APK, "rb"))},
                    data={"ownership_attested": "true"})
    assert r.status_code == 201, r.text
    proj = r.json()
    pid = proj["id"]
    assert proj["status"] == "queued" and proj["app_type"] == "android_apk" and len(proj["sha256"]) == 64

    claimed = runner.claim_job()
    assert claimed and str(claimed[1].id) == pid
    runner.run_one(*claimed)

    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready", p
    assert p["job"]["progress"] == 100
    m = p["facts"]["manifest"]
    assert m["package"] == "com.example.hello"
    assert "android.permission.INTERNET" in m["permissions"]
    assert m["components"]["activity"][0]["launcher"] is True

    tree = client.get(f"/api/projects/{pid}/tree").json()
    paths = {(f["origin"], f["path"]): f for f in tree}
    calc = paths[("jadx", "sources/com/example/hello/Calculator.java")]
    assert ("apktool", "smali/com/example/hello/MainActivity.smali") in paths
    assert calc["fidelity"] == "decompiled"

    src = client.get(f"/api/projects/{pid}/files/{calc['id']}").json()["content"]
    assert "public static int add(int i, int i2)" in src
    assert "factorial" in src

    hits = client.get(f"/api/projects/{pid}/search", params={"q": "2 + 3 = "}).json()["results"]
    assert any(h["path"].endswith("MainActivity.java") for h in hits)

    # edit keeps original untouched
    new = src.replace("Calculator", "Calculator /* edited */", 1)
    assert client.put(f"/api/projects/{pid}/files/{calc['id']}", json={"content": new}).status_code == 200
    assert "edited" in client.get(f"/api/projects/{pid}/files/{calc['id']}").json()["content"]
    orig = client.get(f"/api/projects/{pid}/files/{calc['id']}", params={"version": "original"}).json()
    assert "edited" not in orig["content"]

    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export/modified").content))
    assert "jadx/sources/com/example/hello/Calculator.java" in z.namelist()
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export/extracted").content))
    assert "edited" not in z.read("jadx/sources/com/example/hello/Calculator.java").decode()

    assert client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "nope"}).status_code == 422
    assert client.delete(f"/api/projects/{pid}").status_code == 204
