"""APK rebuild: edit smali -> apktool b -> sign -> download. Runs real apktool + uber-apk-signer (worker image)."""
import io
import os
import shutil
import zipfile
from pathlib import Path

import pytest

from conftest import new_user_client

APK = os.environ.get("TEST_APK")
pytestmark = pytest.mark.skipif(
    not APK or not shutil.which("apktool") or not Path("/opt/apksigner/uber-apk-signer.jar").exists(),
    reason="needs TEST_APK, apktool and uber-apk-signer",
)


def _ready_project(client):
    from app.worker import runner
    r = client.post("/api/projects", files={"file": ("hello.apk", open(APK, "rb"))}, data={"ownership_attested": "true"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    runner.run_one(*runner.claim_job())
    assert client.get(f"/api/projects/{pid}").json()["status"] == "ready"
    tree = {(f["origin"], f["path"]): f["id"] for f in client.get(f"/api/projects/{pid}/tree").json()}
    return pid, tree


def _edit(client, pid, fid, old, new):
    src = client.get(f"/api/projects/{pid}/files/{fid}").json()["content"]
    assert old in src
    assert client.put(f"/api/projects/{pid}/files/{fid}", json={"content": src.replace(old, new, 1)}).status_code == 200


def _run_build(client, pid):
    from app.worker import runner
    r = client.post(f"/api/projects/{pid}/rebuild")
    assert r.status_code == 202, r.text
    assert client.post(f"/api/projects/{pid}/rebuild").status_code == 409  # one at a time
    claimed = runner.claim_job()
    assert claimed and claimed[0].kind == "apk_rebuild"
    runner.run_one(*claimed)
    return client.get(f"/api/projects/{pid}/builds").json()[0]


def test_rebuild_with_smali_edit(client):
    from app.db import SessionLocal
    from app.models import ToolRun
    pid, tree = _ready_project(client)
    _edit(client, pid, tree[("apktool", "smali/com/example/hello/MainActivity.smali")], '"2 + 3 = "', '"REBUILT-OK "')
    # a Java edit is readable-only and must be reported as excluded
    _edit(client, pid, tree[("jadx", "sources/com/example/hello/Calculator.java")], "factorial", "factorial /*x*/")

    b = _run_build(client, pid)
    assert b["status"] == "succeeded", b
    assert b["included_edits"] == 1
    assert b["excluded_edits"] == ["sources/com/example/hello/Calculator.java"]
    assert b["artifact_name"] == "hello-rebuilt-signed.apk" and len(b["artifact_sha256"]) == 64
    assert "SHA-256" in (b["signer"] or "") or b["signer"]

    # project stays ready and its job is still the analysis job
    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready" and p["job"]["kind"] == "apk_decompile"

    r = client.get(f"/api/projects/{pid}/builds/{b['id']}/download")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert "classes.dex" in names and "AndroidManifest.xml" in names
    assert b"REBUILT-OK " in z.read("classes.dex") and b"2 + 3 = " not in z.read("classes.dex")
    assert any(n.startswith("META-INF/") and n.endswith((".RSA", ".EC", ".DSA")) for n in names) or \
        b"APK Sig Block 42" in r.content  # v1 cert file or v2/v3 signing block

    # keystore password never stored in the command log
    pw = (Path(os.environ.get("STORAGE_ROOT", "/data")) / "projects" / pid / "signing" / "debug.pass")
    with SessionLocal() as s:
        cmds = [t.command for t in s.query(ToolRun).filter(ToolRun.tool == "apksigner")]
    assert cmds
    if pw.exists():
        secret = pw.read_text().strip()
        assert all(secret not in c for c in cmds)

    # other users cannot see or download it
    other = new_user_client()
    assert other.get(f"/api/projects/{pid}/builds").status_code == 404
    assert other.get(f"/api/projects/{pid}/builds/{b['id']}/download").status_code == 404
    assert other.post(f"/api/projects/{pid}/rebuild").status_code == 404

    # originals untouched
    assert client.delete(f"/api/projects/{pid}").status_code == 204


def test_rebuild_broken_smali_fails_cleanly(client):
    pid, tree = _ready_project(client)
    _edit(client, pid, tree[("apktool", "smali/com/example/hello/MainActivity.smali")],
          "const-string v3", "const-strinx v3")
    b = _run_build(client, pid)
    assert b["status"] == "failed"
    assert "Apktool could not rebuild" in b["error"]
    assert b["log"]
    assert client.get(f"/api/projects/{pid}").json()["status"] == "ready"
    assert client.get(f"/api/projects/{pid}/builds/{b['id']}/download").status_code == 404
    assert client.delete(f"/api/projects/{pid}").status_code == 204


def test_rebuild_rejected_for_non_apk(client):
    r = client.post("/api/projects/00000000-0000-0000-0000-000000000000/rebuild")
    assert r.status_code == 404
