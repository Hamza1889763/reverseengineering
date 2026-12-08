"""Library detection, analysis report, full package export, AI reconstruction pipeline and .NET rebuild.

The reconstruction tests replace the Claude call with a stub (no API key in tests), so they check the
pipeline (planning, path safety, writing, indexing, editing, export, replace, cancel), not the model's output.
"""
import io
import os
import shutil
import zipfile
from pathlib import Path

import pytest

from conftest import new_user_client

FX = Path(__file__).parent / "fixtures"
APK = os.environ.get("TEST_APK")
DLL = FX / "Hello.dll"
needs_apk = pytest.mark.skipif(not APK or not shutil.which("jadx") or not shutil.which("apktool"),
                               reason="needs TEST_APK, jadx and apktool")


def _ready_apk(client):
    from app.worker import runner
    r = client.post("/api/projects", files={"file": ("hello.apk", open(APK, "rb"))}, data={"ownership_attested": "true"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    runner.run_one(*runner.claim_job(runner.DEFAULT_KINDS))
    assert client.get(f"/api/projects/{pid}").json()["status"] == "ready"
    return pid


def test_library_detection_unit():
    from app.services import libraries
    r = libraries.detect("android_apk", [
        ("jadx", "sources/com/acme/app/Main.java"), ("apktool", "smali/com/acme/app/Main.smali"),
        ("jadx", "sources/okhttp3/OkHttpClient.java"), ("jadx", "sources/androidx/core/A.java"),
        ("apktool", "lib/arm64-v8a/libflutter.so"),
    ], {"manifest": {"package": "com.acme.app"}})
    names = {x["name"] for x in r["libraries"]}
    assert {"OkHttp", "AndroidX (Jetpack)", "Flutter engine"} <= names
    assert r["app_packages"] == [{"package": "com.acme.app", "classes": 1, "matches_manifest": True}]
    assert libraries.is_library_path("jadx", "sources/kotlin/Unit.java") == "Kotlin standard library"
    assert libraries.is_library_path("jadx", "sources/com/acme/app/Main.java") is None


@needs_apk
def test_report_and_package(client):
    pid = _ready_apk(client)
    p = client.get(f"/api/projects/{pid}").json()
    assert "libraries" in p["facts"]
    assert p["facts"]["app_packages"][0]["package"].startswith("com.example")

    html = client.get(f"/api/projects/{pid}/report").text
    assert "<!DOCTYPE html>" in html and p["sha256"] in html and "android.permission.INTERNET" in html
    assert "Not generated" in html  # no AI overview yet, and none is invented
    md = client.get(f"/api/projects/{pid}/report", params={"format": "md", "download": "true"})
    assert md.headers["content-disposition"].endswith('report.md"')
    assert "# Analysis report" in md.text and "com.example.hello" in md.text

    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export/package").content))
    names = z.namelist()
    assert {"README_NOTICE.txt", "REPORT.md", "REPORT.html"} <= set(names)
    assert "decompiled/jadx/sources/com/example/hello/Calculator.java" in names
    assert client.get(f"/api/projects/{pid}/export/reconstructed").status_code == 404

    assert new_user_client().get(f"/api/projects/{pid}/report").status_code == 404
    assert client.delete(f"/api/projects/{pid}").status_code == 204


def _fake_ai(calls):
    def call_json(system, prompt, schema, **kw):
        calls.append(prompt)
        if "files" in schema["properties"]:  # plan
            return ({"overview": "A calculator demo.", "target_stack": "Python 3.12, no dependencies",
                     "files": [
                         {"path": "app/main.py", "purpose": "Entry point", "sources": ["jadx/sources/com/example/hello/MainActivity.java", "jadx/does/not/exist.java"]},
                         {"path": "app/calculator.py", "purpose": "Arithmetic", "sources": ["jadx/sources/com/example/hello/Calculator.java"]},
                         {"path": "../escape.py", "purpose": "must be dropped", "sources": []},
                         {"path": "/abs/x.py", "purpose": "leading slash is stripped", "sources": []},
                         {"path": "app/main.py", "purpose": "duplicate is dropped", "sources": []},
                     ],
                     "build_instructions": "python -m app.main", "assumptions": ["UI replaced by CLI"],
                     "not_reconstructed": ["Android UI"]}, "stub-model")
        name = prompt.split("Write the complete content of: ", 1)[1].split("\n", 1)[0]
        return {"content": f"# AI-reconstructed: {name}\nprint('2 + 3 =', 2 + 3)\n", "notes": [f"note for {name}"]}, "stub-model"
    return call_json


@needs_apk
def test_reconstruction_pipeline(client, monkeypatch):
    from app.services import ai
    from app.worker import runner
    pid = _ready_apk(client)
    calls: list[str] = []
    monkeypatch.setattr(ai, "call_json", _fake_ai(calls))

    assert client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "cobol"}).status_code == 422
    r = client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "python", "instructions": "CLI only"})
    assert r.status_code == 202, r.text
    assert client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "python"}).status_code == 409
    # the decompiler worker never takes AI jobs
    assert runner.claim_job(runner.DEFAULT_KINDS) is None
    claimed = runner.claim_job(runner.AI_KINDS)
    assert claimed and claimed[0].kind == "reconstruct"
    runner.run_one(*claimed)

    rec = client.get(f"/api/projects/{pid}/reconstructions").json()[0]
    assert rec["status"] == "succeeded", rec
    assert [f["path"] for f in rec["files"]] == ["app/main.py", "app/calculator.py", "abs/x.py"]
    assert rec["files"][0]["sources"] == ["jadx/sources/com/example/hello/MainActivity.java"]  # unknown path dropped
    assert rec["files_done"] == 3 and rec["model"] == "stub-model"
    # library code never sent; user preferences and decompiled code were
    assert all("sources/androidx/" not in c for c in calls)
    assert "CLI only" in calls[0] and "class Calculator" in "".join(calls)
    # project status untouched
    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready" and p["job"]["kind"] == "apk_decompile"

    tree = [f for f in client.get(f"/api/projects/{pid}/tree").json() if f["origin"] == "reconstructed"]
    paths = {f["path"]: f for f in tree}
    assert set(paths) == {"app/main.py", "app/calculator.py", "abs/x.py", "RECONSTRUCTION_NOTES.md"}
    assert all(f["fidelity"] == "generated" for f in tree)
    fid = paths["app/main.py"]["id"]
    assert client.put(f"/api/projects/{pid}/files/{fid}", json={"content": "print('edited by me')\n"}).status_code == 200

    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export/reconstructed").content))
    assert z.read("app/main.py").decode() == "print('edited by me')\n"
    notes = z.read("RECONSTRUCTION_NOTES.md").decode()
    assert "generated by AI" in notes and "note for app/calculator.py" in notes and "UI replaced by CLI" in notes
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export/package").content))
    assert "reconstructed/app/main.py" in z.namelist()
    assert "python" in z.read("REPORT.md").decode()

    # re-analysis keeps the reconstruction
    assert client.post(f"/api/projects/{pid}/reanalyze").status_code == 202
    runner.run_one(*runner.claim_job(runner.DEFAULT_KINDS))
    tree = [f for f in client.get(f"/api/projects/{pid}/tree").json() if f["origin"] == "reconstructed"]
    assert len(tree) == 4

    # replacing requires explicit consent, then wipes the old output and its edits
    assert client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "go"}).status_code == 409
    assert client.post(f"/api/projects/{pid}/reconstructions",
                       json={"target_language": "go", "replace_existing": True}).status_code == 202
    runner.run_one(*runner.claim_job(runner.AI_KINDS))
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export/reconstructed").content))
    assert "edited by me" not in z.read("app/main.py").decode()

    other = new_user_client()
    assert other.get(f"/api/projects/{pid}/reconstructions").status_code == 404
    assert other.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "go"}).status_code == 404
    assert client.delete(f"/api/projects/{pid}").status_code == 204


@needs_apk
def test_reconstruction_without_api_key_fails_cleanly(client, monkeypatch):
    from app.worker import runner
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    pid = _ready_apk(client)
    rid = client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "kotlin"}).json()["id"]
    runner.run_one(*runner.claim_job(runner.AI_KINDS))
    rec = client.get(f"/api/projects/{pid}/reconstructions").json()[0]
    assert rec["id"] == rid and rec["status"] == "failed"
    assert "credentials" in rec["error"].lower() or "api" in rec["error"].lower()
    assert client.get(f"/api/projects/{pid}").json()["status"] == "ready"

    # cancel a queued one
    rid = client.post(f"/api/projects/{pid}/reconstructions", json={"target_language": "rust"}).json()["id"]
    assert client.post(f"/api/projects/{pid}/reconstructions/{rid}/cancel").json()["status"] == "cancelled"
    assert runner.claim_job(runner.AI_KINDS) is None
    assert client.delete(f"/api/projects/{pid}").status_code == 204


def test_retarget_framework():
    from app.worker.runner import retarget_framework as rt
    assert rt("net472") == "net48" and rt("v4.0") == "net48" and rt("net40") == "net48"
    assert rt("net6.0") == "net8.0" and rt("net6.0-windows") == "net8.0-windows" and rt("netcoreapp3.1") == "net8.0"
    assert rt("net8.0") == "net8.0" and rt("netstandard1.3") == "netstandard2.0" and rt("netstandard2.1") == "netstandard2.1"


@pytest.mark.skipif(not DLL.exists() or not shutil.which("ilspycmd") or not Path("/opt/nuget-offline").exists(),
                    reason="needs Hello.dll, ilspycmd and the offline NuGet cache")
def test_dotnet_rebuild(client):
    from app.worker import runner
    r = client.post("/api/projects", files={"file": ("Hello.dll", DLL.open("rb"))}, data={"ownership_attested": "true"})
    pid = r.json()["id"]
    runner.run_one(*runner.claim_job(runner.DEFAULT_KINDS))
    tree = {f["path"]: f["id"] for f in client.get(f"/api/projects/{pid}/tree").json() if f["origin"] == "ilspy"}
    prog = next(fid for path, fid in tree.items() if path.endswith("Program.cs"))
    src = client.get(f"/api/projects/{pid}/files/{prog}").json()["content"]
    assert "Total: " in src
    client.put(f"/api/projects/{pid}/files/{prog}", json={"content": src.replace("Total: ", "Grand total: ", 1)})

    assert client.post(f"/api/projects/{pid}/rebuild").status_code == 202
    claimed = runner.claim_job(runner.DEFAULT_KINDS)
    assert claimed[0].kind == "dotnet_rebuild"
    runner.run_one(*claimed)
    b = client.get(f"/api/projects/{pid}/builds").json()[0]
    assert b["status"] == "succeeded", (b.get("error"), b.get("log"))
    assert b["kind"] == "dotnet" and b["included_edits"] == 1 and b["artifact_name"] == "Hello-rebuilt.zip"
    dl = client.get(f"/api/projects/{pid}/builds/{b['id']}/download")
    assert dl.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(dl.content))
    assert "Hello.dll" in z.namelist() and "README_REBUILD.txt" in z.namelist()
    assert "Grand total: ".encode("utf-16-le") in z.read("Hello.dll")
    assert "Hello.exe" in z.namelist()  # Windows apphost from the offline cache

    # a compile error fails the build with the compiler's message; project stays ready
    client.put(f"/api/projects/{pid}/files/{prog}", json={"content": src.replace("Total: ", "Total: \" + undefinedThing + \"", 1)})
    client.post(f"/api/projects/{pid}/rebuild")
    runner.run_one(*runner.claim_job(runner.DEFAULT_KINDS))
    b = client.get(f"/api/projects/{pid}/builds").json()[0]
    assert b["status"] == "failed" and "CS0103" in b["error"], b["error"]
    assert client.get(f"/api/projects/{pid}").json()["status"] == "ready"
    assert client.delete(f"/api/projects/{pid}").status_code == 204


@pytest.mark.skipif(not (FX / "Hello.exe").exists(), reason="needs Hello.exe")
def test_native_rebuild_refused_honestly(client):
    r = client.post("/api/projects", files={"file": ("Hello.exe", (FX / "Hello.exe").open("rb"))},
                    data={"ownership_attested": "true"})
    pid = r.json()["id"]
    res = client.post(f"/api/projects/{pid}/rebuild")
    assert res.status_code == 501 and "pseudo-C" in res.json()["detail"]
    from app.db import SessionLocal
    from app.models import AnalysisJob
    with SessionLocal() as s:  # drop the queued Ghidra job so other tests' workers don't run it
        s.query(AnalysisJob).filter(AnalysisJob.project_id == pid).delete()
        s.commit()
    assert client.delete(f"/api/projects/{pid}").status_code == 204
