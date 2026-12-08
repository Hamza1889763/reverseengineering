"""End-to-end for Windows binaries: managed .NET -> ILSpy; native EXE -> import facts only.

Fixtures are built from tests/fixtures/dotnet_hello (see README). Runs inside the worker image.
"""
import shutil
from pathlib import Path

import pytest

FX = Path(__file__).parent / "fixtures"
DLL, EXE = FX / "Hello.dll", FX / "Hello.exe"


def test_native_exe_detection():
    """The .NET apphost Hello.exe is a native x64 PE: check the import table parse."""
    if not EXE.exists():
        pytest.skip("Hello.exe fixture not built")
    from app.services.detect import detect
    d = detect(EXE)
    assert d.app_type == "native_pe" and d.architecture == "x86_64"
    imports = {k.lower(): v for k, v in d.facts["imports"].items()}
    assert "kernel32.dll" in imports and len(imports["kernel32.dll"]) > 5
    assert all(isinstance(f, str) and f for f in imports["kernel32.dll"])
    assert ".text" in [s["name"] for s in d.facts["sections"]]


@pytest.mark.skipif(not DLL.exists() or not shutil.which("ilspycmd"), reason="needs Hello.dll and ilspycmd")
def test_dotnet_flow(client):
    from app.worker import runner

    r = client.post("/api/projects", files={"file": ("Hello.dll", DLL.open("rb"))},
                    data={"ownership_attested": "true"})
    assert r.status_code == 201, r.text
    proj = r.json()
    pid = proj["id"]
    assert proj["app_type"] == "dotnet_pe" and proj["status"] == "queued"
    assert proj["job"]["kind"] == "dotnet_decompile"

    claimed = runner.claim_job()
    assert claimed and str(claimed[1].id) == pid
    runner.run_one(*claimed)

    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready", p
    assert p["facts"]["assembly"]["assembly_name"] == "Hello"

    tree = client.get(f"/api/projects/{pid}/tree").json()
    assert any(f["path"] == "Hello.csproj" for f in tree), [f["path"] for f in tree]
    cs = [f for f in tree if f["origin"] == "ilspy" and f["path"].endswith("InvoiceCalculator.cs")]
    assert cs and cs[0]["fidelity"] == "decompiled" and cs[0]["language"] == "csharp"
    src = client.get(f"/api/projects/{pid}/files/{cs[0]['id']}").json()["content"]
    assert "class InvoiceCalculator" in src and "TotalWithTax" in src and "namespace Hello.Billing" in src

    hits = client.get(f"/api/projects/{pid}/search", params={"q": "TotalWithTax"}).json()["results"]
    assert len(hits) >= 2  # definition + call in Program

    assert client.delete(f"/api/projects/{pid}").status_code == 204


@pytest.mark.skipif(not EXE.exists() or not shutil.which("analyzeHeadless"),
                    reason="needs Hello.exe and Ghidra")
def test_native_exe_ghidra_flow(client):
    from app.worker import runner

    r = client.post("/api/projects", files={"file": ("Hello.exe", EXE.open("rb"))},
                    data={"ownership_attested": "true"})
    assert r.status_code == 201, r.text
    p = r.json()
    pid = p["id"]
    assert p["app_type"] == "native_pe" and p["status"] == "queued"
    assert p["job"]["kind"] == "native_decompile"

    claimed = runner.claim_job()
    assert claimed and str(claimed[1].id) == pid
    runner.run_one(*claimed)

    p = client.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready", (p["error"], p["job"]["error"], p["job"]["log"][-3000:])
    gh = p["facts"]["ghidra"]
    assert gh["decompiled_ok"] > 10, gh
    assert "x86" in gh["language"] and gh["compiler"]
    assert gh["name"].startswith("Hello")  # imported under the original file name, not the hash

    tree = client.get(f"/api/projects/{pid}/tree").json()
    paths = {f["path"]: f for f in tree if f["origin"] == "ghidra"}
    assert {"functions_index.tsv", "strings.tsv", "program_info.txt"} <= set(paths)
    c_files = [f for f in paths.values() if f["path"].startswith("functions/") and f["path"].endswith(".c")]
    assert len(c_files) == gh["decompiled_ok"] + gh["decompile_failed"]
    assert all(f["fidelity"] == "decompiled" and f["language"] == "c" for f in c_files)

    # entry point function has real decompiled C in it
    entry = next(f for f in c_files if "entry" in f["path"])
    src = client.get(f"/api/projects/{pid}/files/{entry['id']}").json()["content"]
    assert "NOT the original source" in src and "{" in src and "}" in src

    # imported API names from the PE import table show up in the pseudo-C somewhere
    hits = client.get(f"/api/projects/{pid}/search", params={"q": "GetProcAddress"}).json()["results"]
    assert hits, "expected kernel32 imports to be referenced in decompiled code"

    assert client.delete(f"/api/projects/{pid}").status_code == 204
