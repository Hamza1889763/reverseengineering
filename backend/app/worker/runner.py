"""Background analysis worker.

Runs in its own container (see docker-compose.yml) with no internet access. It only invokes static
analysers (JADX, Apktool) on the uploaded file; the uploaded binary itself is never executed.

    python -m app.worker.runner
"""
from __future__ import annotations

import hashlib
import secrets
import logging
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..config import get_settings
from ..db import SessionLocal, init_db
from ..models import AnalysisJob, Build, Project, Reconstruction, SourceFile, ToolRun
from ..services import libraries, storage

log = logging.getLogger("worker")
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
_stop = False


class JobLogger:
    """Writes progress/stage/log lines to the job row (throttled)."""

    def __init__(self, job_id):
        self.job_id = job_id
        self.lines: list[str] = []
        self._last = 0.0
        self._lock = threading.RLock()

    def __call__(self, msg: str, progress: int | None = None, stage: str | None = None, force=False):
        with self._lock:
            self._log(msg, progress, stage, force)

    def _log(self, msg: str, progress: int | None, stage: str | None, force: bool):
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        if msg:
            self.lines.append(f"[{stamp}] {msg}")
            log.info("%s %s", self.job_id, msg)
        now = time.monotonic()
        if not force and progress is None and stage is None and now - self._last < 2:
            return
        self._last = now
        vals: dict = {"log": "\n".join(self.lines[-2000:])}
        if progress is not None:
            vals["progress"] = max(0, min(100, progress))
        if stage is not None:
            vals["stage"] = stage
        with SessionLocal() as s:
            s.execute(update(AnalysisJob).where(AnalysisJob.id == self.job_id).values(**vals))
            s.commit()


def tool_version(cmd: list[str]) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return (out.stdout or out.stderr).strip().splitlines()[-1][:60]
    except Exception:
        return None


def run_tool(job_id, tool: str, args: list[str], jl: JobLogger, on_line=None, env: dict | None = None,
             redact: list[str] | None = None) -> int:
    """Run a static-analysis tool with a timeout, streaming its output. `redact` values never reach logs."""
    settings = get_settings()
    started = time.monotonic()
    tail_out: deque[str] = deque(maxlen=200)
    secrets_ = [r for r in (redact or []) if r]

    def scrub(text: str) -> str:
        for r in secrets_:
            text = text.replace(r, "********")
        return text

    shown_cmd = scrub(" ".join(args))
    jl(f"$ {shown_cmd}", force=True)
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors="replace", start_new_session=(os.name != "nt"), env=env)
    timer = threading.Timer(settings.tool_timeout_s, proc.kill)
    timer.start()
    try:
        assert proc.stdout
        for line in proc.stdout:
            line = scrub(line.rstrip())
            tail_out.append(line)
            if on_line:
                on_line(line)
        code = proc.wait()
    finally:
        timer.cancel()
    timed_out = time.monotonic() - started >= settings.tool_timeout_s
    with SessionLocal() as s:
        s.add(ToolRun(job_id=job_id, tool=tool, version=tool_version([args[0], "--version"]),
                      command=shown_cmd, exit_code=code,
                      duration_ms=int((time.monotonic() - started) * 1000),
                      stdout_tail="", stderr_tail="\n".join(tail_out)))
        s.commit()
    jl(f"{tool} exited with code {code}" + (" (timed out)" if timed_out else ""), force=True)
    return code


def parse_manifest(manifest: Path, apktool_yml: Path) -> dict:
    """Deterministic facts from Apktool's decoded manifest."""
    facts: dict = {}
    root = ET.parse(manifest).getroot()
    facts["package"] = root.get("package")
    a = lambda el, k: el.get(ANDROID_NS + k)  # noqa: E731
    facts["permissions"] = sorted({a(p, "name") for p in root.iter("uses-permission") if a(p, "name")})
    app = root.find("application")
    comps: dict[str, list] = {}
    if app is not None:
        facts["application_class"] = a(app, "name")
        facts["debuggable"] = a(app, "debuggable") == "true"
        facts["allow_backup"] = a(app, "allowBackup")
        for kind in ("activity", "activity-alias", "service", "receiver", "provider"):
            items = []
            for el in app.iter(kind):
                actions = [a(x, "name") for x in el.iter("action")]
                items.append({"name": a(el, "name"), "exported": a(el, "exported"),
                              "launcher": "android.intent.action.MAIN" in actions and any(
                                  a(c, "name") == "android.intent.category.LAUNCHER" for c in el.iter("category")),
                              "actions": actions})
            comps[kind] = items
    facts["components"] = comps
    if apktool_yml.exists():
        y = apktool_yml.read_text("utf-8", errors="replace")
        for key in ("minSdkVersion", "targetSdkVersion", "versionCode", "versionName"):
            m = re.search(rf"{key}:\s*'?([^'\n]+)'?", y)
            if m:
                facts[key] = m.group(1).strip()
    return facts


def index_files(project_id, origin: str, root: Path) -> int:
    rows = []
    for p in root.rglob("*"):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(root).as_posix()
        h = hashlib.sha256()
        with p.open("rb") as f:
            head = f.read(8192)
            h.update(head)
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        lang = storage.language_for(rel)
        is_text = storage.looks_text(head)
        if origin == "jadx" and rel.startswith("sources/"):
            fidelity = "decompiled"
        elif origin == "apktool" and (rel.endswith(".smali") or rel.endswith(".xml")):
            fidelity = "decompiled" if rel.endswith(".smali") else "decoded_resource"
        elif origin == "ilspy":
            fidelity = "decompiled" if rel.endswith(".cs") else "generated" if rel.endswith(".csproj") else "raw"
        elif origin == "ghidra":
            fidelity = "decompiled" if rel.endswith(".c") else "generated"
        elif origin == "reconstructed":
            fidelity = "generated"
        else:
            fidelity = "raw"
        rows.append(dict(project_id=project_id, origin=origin, path=rel, size=p.stat().st_size,
                         sha256=h.hexdigest(), language=lang if is_text else None, is_text=is_text,
                         fidelity=fidelity))
    with SessionLocal() as s:
        for i in range(0, len(rows), 2000):
            stmt = pg_insert(SourceFile.__table__).values(rows[i:i + 2000])
            s.execute(stmt.on_conflict_do_update(
                index_elements=["project_id", "origin", "path"],
                set_={k: stmt.excluded[k] for k in ("size", "sha256", "language", "is_text", "fidelity")}))
        s.commit()
    return len(rows)


def process_apk(job: AnalysisJob, project: Project) -> None:
    settings = get_settings()
    jl = JobLogger(job.id)
    pid = project.id
    apk = next(storage.upload_dir(pid).glob(f"{project.sha256}.*"))
    out_root = storage.project_dir(pid) / "extracted"
    if out_root.exists():  # re-analysis: originals are regenerated, user edits (modified/) are kept
        shutil.rmtree(out_root)
    with SessionLocal() as s:
        s.execute(delete(SourceFile).where(SourceFile.project_id == pid, SourceFile.is_modified.is_(False),
                                          SourceFile.origin != "reconstructed"))
        s.commit()
    out_root.mkdir(parents=True)

    # --- JADX: 5..60% ---
    jl("Decompiling DEX bytecode to Java with JADX", progress=5, stage="JADX: decompiling")
    pct_re = re.compile(r"progress:\s*(\d+)\s*of\s*(\d+)")

    def jadx_line(line: str):
        if m := pct_re.search(line):
            done, total = int(m.group(1)), max(1, int(m.group(2)))
            jl("", progress=5 + int(55 * done / total), stage=f"JADX: {done}/{total} classes")
        elif "ERROR" in line or "WARN" in line:
            jl(line[:400])

    jadx_out = out_root / "jadx"
    jadx_code = run_tool(job.id, "jadx", [settings.jadx_bin, "-d", str(jadx_out), "--show-bad-code",
                                           "-j", "4", str(apk)], jl, jadx_line)
    # JADX returns non-zero when some methods fail to decompile but still writes everything else.
    jadx_ok = jadx_out.exists() and any(jadx_out.rglob("*"))

    # --- Apktool: 60..85% ---
    jl("Decoding resources and smali with Apktool", progress=60, stage="Apktool: decoding")
    apktool_out = out_root / "apktool"
    apktool_code = run_tool(job.id, "apktool", [settings.apktool_bin, "d", "-f", "-o", str(apktool_out),
                                                str(apk)], jl, lambda l: jl(l[:400]) if l[:2] in ("I:", "W:", "S:") or "Exception" in l else None)
    apktool_ok = apktool_code == 0 and (apktool_out / "AndroidManifest.xml").exists()

    if not jadx_ok and not apktool_ok:
        raise RuntimeError("Both JADX and Apktool failed; see tool logs.")

    # --- index + facts: 85..100% ---
    jl("Indexing extracted files", progress=86, stage="Indexing files")
    counts = {}
    if jadx_ok:
        counts["jadx"] = index_files(pid, "jadx", jadx_out)
    if apktool_ok:
        counts["apktool"] = index_files(pid, "apktool", apktool_out)
    jl(f"Indexed files: {counts}", progress=95, stage="Extracting manifest facts")

    with SessionLocal() as s:
        p = s.get(Project, pid)
        facts = dict(p.facts or {})
        facts["file_counts"] = counts
        facts["tools"] = {"jadx": {"exit_code": jadx_code, "output": jadx_ok},
                          "apktool": {"exit_code": apktool_code, "output": apktool_ok}}
        if apktool_ok:
            try:
                facts["manifest"] = parse_manifest(apktool_out / "AndroidManifest.xml", apktool_out / "apktool.yml")
            except ET.ParseError as e:
                jl(f"Manifest parse failed: {e}")
        facts.update(library_facts(s, pid, project.app_type, facts))
        p.facts = facts
        p.status, p.error = "ready", None
        j = s.get(AnalysisJob, job.id)
        partial = not (jadx_ok and apktool_ok) or jadx_code != 0
        j.status = "partial" if partial else "succeeded"
        if partial:
            j.error = ("Some output is incomplete: " +
                       ", ".join(n for n, ok, c in (("JADX", jadx_ok, jadx_code), ("Apktool", apktool_ok, apktool_code))
                                 if not ok or c != 0) + " reported errors (see log).")
        j.progress, j.stage, j.finished_at = 100, "Done", datetime.now(timezone.utc)
        j.log = "\n".join(jl.lines[-2000:])
        s.commit()


def parse_csproj(csproj: Path) -> dict:
    """Deterministic facts from the project file ILSpy generates from assembly metadata."""
    root = ET.parse(csproj).getroot()
    for el in root.iter():  # drop MSBuild namespace if present
        el.tag = el.tag.split("}", 1)[-1]
    first = lambda tag: next((e.text for e in root.iter(tag) if e.text), None)  # noqa: E731
    return {
        "assembly_name": first("AssemblyName"),
        "output_type": first("OutputType"),
        "target_framework": first("TargetFramework") or first("TargetFrameworkVersion"),
        "language_version": first("LangVersion"),
        "references": sorted({e.get("Include", "").split(",")[0] for e in root.iter("Reference") if e.get("Include")}),
        "package_references": sorted({f'{e.get("Include")} {e.get("Version") or ""}'.strip()
                                      for e in root.iter("PackageReference") if e.get("Include")}),
        "framework_references": sorted({e.get("Include") for e in root.iter("FrameworkReference") if e.get("Include")}),
    }


def library_facts(s, pid, app_type, facts: dict) -> dict:
    files = s.execute(select(SourceFile.origin, SourceFile.path).where(SourceFile.project_id == pid)).all()
    return libraries.detect(app_type, [tuple(r) for r in files], facts)


def _reset_extracted(pid) -> Path:
    out_root = storage.project_dir(pid) / "extracted"
    if out_root.exists():  # re-analysis: originals are regenerated, user edits (modified/) are kept
        shutil.rmtree(out_root)
    with SessionLocal() as s:
        s.execute(delete(SourceFile).where(SourceFile.project_id == pid, SourceFile.is_modified.is_(False),
                                          SourceFile.origin != "reconstructed"))
        s.commit()
    out_root.mkdir(parents=True)
    return out_root


GHIDRA_SCRIPTS = Path(__file__).parent / "ghidra_scripts"


def parse_ghidra_info(path: Path) -> dict:
    info: dict = {}
    if path.exists():
        for line in path.read_text("utf-8", errors="replace").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k.strip()] = v.strip()
    if "entry_points" in info:
        info["entry_points"] = [e for e in info["entry_points"].split(",") if e]
    return info


def process_native(job: AnalysisJob, project: Project) -> None:
    """Native PE -> Ghidra headless auto-analysis + DecompileAll.java (pseudo-C per function)."""
    settings = get_settings()
    jl = JobLogger(job.id)
    pid = project.id
    binary = next(storage.upload_dir(pid).glob(f"{project.sha256}.*"))
    out = _reset_extracted(pid) / "ghidra"
    out.mkdir()
    # Ghidra project database is scratch data: keep it on the data volume (can be large), delete afterwards.
    work = storage.project_dir(pid) / "work"
    shutil.rmtree(work, ignore_errors=True)
    (work / "proj").mkdir(parents=True)
    stem = re.sub(r"[^\w.\-]", "_", Path(project.original_filename).stem)[:100] or "binary"
    named = work / f"{stem}{binary.suffix}"
    shutil.copyfile(binary, named)

    jl("Ghidra: importing and running auto-analysis (this is the slow part)", progress=5,
       stage="Ghidra: auto-analysis")
    state = {"done": None, "total": None}
    prog_re = re.compile(r"DECOMPILE_PROGRESS (\d+)/(\d+)")

    def on_line(line: str):
        if m := prog_re.search(line):
            i, n = int(m.group(1)), max(1, int(m.group(2)))
            jl("", progress=40 + int(50 * i / n), stage=f"Ghidra: decompiled {i}/{n} functions")
        elif "DECOMPILE_TOTAL" in line:
            state["total"] = line.rsplit("DECOMPILE_TOTAL", 1)[1].split()[0]
            jl(f"Analysis finished; decompiling {state['total']} functions", progress=40,
               stage="Ghidra: decompiling")
        elif "DECOMPILE_DONE" in line:
            state["done"] = line.split("DECOMPILE_DONE", 1)[1].split("(")[0].strip()
            jl(f"Decompilation finished: {state['done']}")
        elif "ERROR" in line or "Exception" in line or "WARN" in line and "Analysis" in line:
            jl(line[:400])

    try:
        code = run_tool(job.id, "ghidra", [
            settings.ghidra_headless, str(work / "proj"), "re", "-import", str(named),
            "-scriptPath", str(GHIDRA_SCRIPTS),
            "-postScript", "DecompileAll.java", str(out), str(settings.ghidra_func_timeout_s),
            str(settings.ghidra_max_functions),
            "-deleteProject", "-analysisTimeoutPerFile", str(settings.ghidra_analysis_timeout_s),
            "-max-cpu", "4",
        ], jl, on_line)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    c_files = list((out / "functions").glob("*.c")) if (out / "functions").exists() else []
    if not state["done"] or not c_files:
        raise RuntimeError(f"Ghidra did not produce decompiled functions (exit code {code}); see log.")

    jl("Indexing extracted files", progress=92, stage="Indexing files")
    count = index_files(pid, "ghidra", out)
    stats = dict(kv.split("=", 1) for kv in state["done"].split() if "=" in kv)

    with SessionLocal() as s:
        p = s.get(Project, pid)
        facts = dict(p.facts or {})
        facts["file_counts"] = {"ghidra": count}
        facts.update(library_facts(s, pid, project.app_type, facts))
        facts["tools"] = {"ghidra": {"exit_code": code, "output": True}}
        facts["ghidra"] = {**parse_ghidra_info(out / "program_info.txt"),
                           "decompiled_ok": int(stats.get("ok", 0)), "decompile_failed": int(stats.get("failed", 0)),
                           "skipped_over_limit": int(stats.get("skipped", 0)), "strings": int(stats.get("strings", 0))}
        p.facts = facts
        p.status, p.error = "ready", None
        j = s.get(AnalysisJob, job.id)
        partial = code != 0 or int(stats.get("failed", 0)) > 0 or int(stats.get("skipped", 0)) > 0
        j.status = "partial" if partial else "succeeded"
        if partial:
            j.error = (f"{stats.get('failed', 0)} function(s) failed to decompile, "
                       f"{stats.get('skipped', 0)} skipped over the limit (Ghidra exit code {code}).")
        j.progress, j.stage, j.finished_at = 100, "Done", datetime.now(timezone.utc)
        j.log = "\n".join(jl.lines[-2000:])
        s.commit()


def process_dotnet(job: AnalysisJob, project: Project) -> None:
    settings = get_settings()
    jl = JobLogger(job.id)
    pid = project.id
    binary = next(storage.upload_dir(pid).glob(f"{project.sha256}.*"))
    out = _reset_extracted(pid) / "ilspy"
    out.mkdir()

    # ILSpy names the project after the input file; give it a copy under the original (sanitised) name.
    stem = re.sub(r"[^\w.\-]", "_", Path(project.original_filename).stem)[:100] or "assembly"
    work = Path(tempfile.mkdtemp(prefix="ilspy-"))
    named = work / f"{stem}{binary.suffix}"
    shutil.copyfile(binary, named)

    jl("Decompiling .NET IL to C# with ILSpy", progress=10, stage="ILSpy: decompiling")
    try:
        code = run_tool(job.id, "ilspy", [settings.ilspy_bin, "-p", "--nested-directories", "-o", str(out),
                                          str(named)], jl, lambda l: jl(l[:400]) if l.strip() else None)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    cs_files = list(out.rglob("*.cs"))
    if not cs_files:
        raise RuntimeError(f"ILSpy produced no C# files (exit code {code}); see tool log.")

    jl("Indexing extracted files", progress=80, stage="Indexing files")
    count = index_files(pid, "ilspy", out)

    with SessionLocal() as s:
        p = s.get(Project, pid)
        facts = dict(p.facts or {})
        facts["file_counts"] = {"ilspy": count}
        facts["tools"] = {"ilspy": {"exit_code": code, "output": True}}
        csproj = next(out.rglob("*.csproj"), None)
        if csproj:
            try:
                facts["assembly"] = parse_csproj(csproj)
            except ET.ParseError as e:
                jl(f"Project file parse failed: {e}")
        facts.update(library_facts(s, pid, project.app_type, facts))
        p.facts = facts
        p.status, p.error = "ready", None
        j = s.get(AnalysisJob, job.id)
        j.status = "succeeded" if code == 0 else "partial"
        if code != 0:
            j.error = f"ILSpy exited with code {code}; some members may be missing (see log)."
        j.progress, j.stage, j.finished_at = 100, "Done", datetime.now(timezone.utc)
        j.log = "\n".join(jl.lines[-2000:])
        s.commit()


ANALYSIS_KINDS = ("apk_decompile", "dotnet_decompile", "native_decompile")
BUILD_KINDS = ("apk_rebuild", "dotnet_rebuild")
AI_KINDS = ("reconstruct",)
# The isolated decompiler worker takes analysis + builds; the ai-worker (internet, no tools) takes AI jobs.
DEFAULT_KINDS = ANALYSIS_KINDS + BUILD_KINDS


def worker_kinds() -> tuple[str, ...]:
    raw = get_settings().worker_kinds.strip()
    return tuple(k.strip() for k in raw.split(",") if k.strip()) if raw else DEFAULT_KINDS


def _side_table(kind: str):
    return Build if kind in BUILD_KINDS else Reconstruction if kind in AI_KINDS else None


def claim_job(kinds: tuple[str, ...] | None = None) -> tuple[AnalysisJob, Project] | None:
    kinds = kinds or worker_kinds()
    with SessionLocal() as s:
        job = s.scalars(select(AnalysisJob).where(AnalysisJob.status == "queued", AnalysisJob.kind.in_(kinds))
                        .order_by(AnalysisJob.created_at).with_for_update(skip_locked=True).limit(1)).first()
        if not job:
            return None
        job.status, job.worker_id, job.started_at = "running", WORKER_ID, datetime.now(timezone.utc)
        project = s.get(Project, job.project_id)
        if job.kind in ANALYSIS_KINDS:
            project.status = "analyzing"
        else:  # builds / reconstructions don't change the project's analysis status
            table = _side_table(job.kind)
            s.execute(update(table).where(table.job_id == job.id, table.status == "queued").values(status="running"))
        s.commit()
        return job, project


def recover_stale() -> None:
    """Jobs left 'running' by a crashed worker on this host are failed so users can retry."""
    with SessionLocal() as s:
        for j in s.scalars(select(AnalysisJob).where(AnalysisJob.status == "running",
                                                     AnalysisJob.worker_id.like(f"{socket.gethostname()}:%"))):
            j.status, j.error = "failed", "Worker restarted during this job; please run it again."
            if table := _side_table(j.kind):
                s.execute(update(table).where(table.job_id == j.id).values(status="failed", error=j.error))
            else:
                s.get(Project, j.project_id).status = "failed"
        s.commit()


def run_one(job: AnalysisJob, project: Project) -> None:
    try:
        if job.kind == "apk_decompile":
            process_apk(job, project)
        elif job.kind == "dotnet_decompile":
            process_dotnet(job, project)
        elif job.kind == "native_decompile":
            process_native(job, project)
        elif job.kind == "apk_rebuild":
            process_apk_rebuild(job, project)
        elif job.kind == "dotnet_rebuild":
            process_dotnet_rebuild(job, project)
        elif job.kind == "reconstruct":
            from .reconstruct import process_reconstruct
            process_reconstruct(job, project, JobLogger(job.id), index_files)
        else:
            raise RuntimeError(f"Unknown job kind {job.kind}")
    except Exception as e:
        from .reconstruct import Cancelled
        if isinstance(e, Cancelled):
            now = datetime.now(timezone.utc)
            with SessionLocal() as s:
                s.execute(update(Reconstruction).where(Reconstruction.job_id == job.id).values(
                    status="cancelled", finished_at=now))
                j = s.get(AnalysisJob, job.id)
                j.status, j.error, j.finished_at = "failed", "Cancelled by user", now
                s.commit()
            return
        log.exception("job %s failed", job.id)
        msg = str(e)[:4000]
        with SessionLocal() as s:
            j = s.get(AnalysisJob, job.id)
            j.status, j.error, j.finished_at = "failed", msg, datetime.now(timezone.utc)
            if table := _side_table(job.kind):  # a failed build/reconstruction leaves the project untouched
                s.execute(update(table).where(table.job_id == job.id).values(
                    status="failed", error=msg, finished_at=datetime.now(timezone.utc)))
            else:
                p = s.get(Project, project.id)
                p.status, p.error = "failed", msg
            s.commit()


# ---------------------------------------------------------------- APK rebuild

SIGN_ALIAS = "re-studio"


def ensure_debug_keystore(pid, jl: JobLogger) -> tuple[Path, str]:
    """Per-project debug signing key, created once and reused so rebuilt APKs can update each other."""
    settings = get_settings()
    d = storage.signing_dir(pid)
    ks, pw_file = d / "debug.p12", d / "debug.pass"
    if ks.exists() and pw_file.exists():
        return ks, pw_file.read_text().strip()
    d.mkdir(parents=True, exist_ok=True)
    password = secrets.token_urlsafe(24)
    jl("Creating a debug signing key for this project", force=True)
    r = subprocess.run([settings.keytool_bin, "-genkeypair", "-keystore", str(ks), "-storetype", "PKCS12",
                        "-storepass", password, "-keypass", password, "-alias", SIGN_ALIAS, "-keyalg", "RSA",
                        "-keysize", "2048", "-validity", "10000",
                        "-dname", "CN=RE Studio Debug Key, O=RE Studio"],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"keytool failed: {(r.stderr or r.stdout)[-500:]}")
    pw_file.write_text(password)
    os.chmod(pw_file, 0o600)
    os.chmod(ks, 0o600)
    return ks, password


def keystore_fingerprint(ks: Path, password: str) -> str:
    r = subprocess.run([get_settings().keytool_bin, "-list", "-v", "-keystore", str(ks), "-storepass", password,
                        "-alias", SIGN_ALIAS], capture_output=True, text=True, timeout=60)
    owner = re.search(r"Owner:\s*(.+)", r.stdout)
    sha = re.search(r"SHA256:\s*([0-9A-F:]+)", r.stdout)
    return f"{owner.group(1).strip() if owner else '?'} | SHA-256 {sha.group(1) if sha else '?'}"


def process_apk_rebuild(job: AnalysisJob, project: Project) -> None:
    """Apktool output (smali + resources) + the user's edits to those files -> apktool b -> zipalign + sign."""
    settings = get_settings()
    jl = JobLogger(job.id)
    pid = project.id
    with SessionLocal() as s:
        build = s.scalars(select(Build).where(Build.job_id == job.id)).one()
        modified = s.scalars(select(SourceFile).where(SourceFile.project_id == pid, SourceFile.origin == "apktool",
                                                      SourceFile.is_modified.is_(True))).all()
    src_orig = storage.extracted_dir(pid, "apktool")
    if not (src_orig / "apktool.yml").exists():
        raise RuntimeError("Apktool output is missing, so this APK cannot be rebuilt. Re-run the analysis.")

    work = storage.project_dir(pid) / "work" / f"rebuild-{build.id}"
    shutil.rmtree(work, ignore_errors=True)
    src, tmp, signed_dir = work / "src", work / "tmp", work / "signed"
    tmp.mkdir(parents=True)
    signed_dir.mkdir()
    try:
        jl("Preparing sources: original Apktool output + your edits", progress=5, stage="Preparing sources")
        shutil.copytree(src_orig, src, symlinks=False)
        applied = 0
        for f in modified:
            mp = storage.safe_join(storage.modified_dir(pid, "apktool"), f.path)
            if mp.exists():
                dest = storage.safe_join(src, f.path)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(mp, dest)
                applied += 1
                jl(f"  applied edit: {f.path}")
        jl(f"{applied} edited file(s) applied", progress=15, stage="Rebuilding with Apktool")

        # apktool extracts and runs aapt2; point its temp dir at the (exec-allowed) data volume, not /tmp
        env = {**os.environ, "APKTOOL_JAVA_OPTS": f"-Djava.io.tmpdir={tmp}"}
        errors: list[str] = []

        def on_build_line(line: str):
            if re.search(r"\.smali\[\d+,\d+\]|error|Exception|S:|W:", line, re.I):
                errors.append(line.strip())
                jl(line[:400])
            elif line.startswith("I:"):
                jl(line[:200])

        unsigned = work / "unsigned.apk"
        code = run_tool(job.id, "apktool", [settings.apktool_bin, "b", str(src), "-o", str(unsigned)], jl,
                        on_build_line, env=env)
        if code != 0 or not unsigned.exists():
            detail = "\n".join(e for e in errors if not e.startswith("W:"))[-1500:] or "see the build log"
            raise RuntimeError(f"Apktool could not rebuild the APK. Usually an edit has a syntax error.\n{detail}")

        jl("Aligning and signing", progress=70, stage="Signing APK")
        ks, password = ensure_debug_keystore(pid, jl)
        code = run_tool(job.id, "apksigner", [
            "java", f"-Djava.io.tmpdir={tmp}", "-jar", settings.apk_signer_jar, "-a", str(unsigned),
            "-o", str(signed_dir), "--ks", str(ks), "--ksAlias", SIGN_ALIAS, "--ksPass", password,
            "--ksKeyPass", password, "--allowResign",
        ], jl, lambda l: jl(l[:300]) if l.strip() else None, redact=[password])
        outputs = sorted(signed_dir.glob("*.apk"))
        if code != 0 or not outputs:
            raise RuntimeError(f"Signing failed (exit code {code}); see the build log.")

        stem = re.sub(r"[^\w.\-]", "_", Path(project.original_filename).stem)[:100] or "app"
        out_dir = storage.builds_dir(pid) / str(build.id)
        out_dir.mkdir(parents=True, exist_ok=True)
        final = out_dir / f"{stem}-rebuilt-signed.apk"
        shutil.move(str(outputs[0]), final)
        digest = hashlib.sha256(final.read_bytes()).hexdigest()
        signer = keystore_fingerprint(ks, password)
        jl(f"Built {final.name} ({final.stat().st_size} bytes), sha256 {digest}", force=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    now = datetime.now(timezone.utc)
    with SessionLocal() as s:
        b = s.get(Build, build.id)
        b.status, b.finished_at, b.included_edits = "succeeded", now, applied
        b.artifact_name, b.artifact_size, b.artifact_sha256, b.signer = final.name, final.stat().st_size, digest, signer
        j = s.get(AnalysisJob, job.id)
        j.status, j.progress, j.stage, j.finished_at = "succeeded", 100, "Done", now
        j.log = "\n".join(jl.lines[-2000:])
        s.commit()


# ---------------------------------------------------------------- .NET rebuild

NUGET_CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources><clear /></packageSources>
  <fallbackPackageFolders><add key="offline" value="{fallback}" /></fallbackPackageFolders>
</configuration>
"""


def retarget_framework(tf: str) -> str:
    """Map a target framework onto one whose reference packs are available offline in the worker image."""
    t = tf.strip().lower()
    suffix = "-windows" if "-windows" in t else ""
    base = t.split("-", 1)[0]
    if re.fullmatch(r"net(4\d*|35|20|40)", base) or base.startswith("v4") or base.startswith("v3") or base.startswith("v2"):
        return "net48"
    if re.fullmatch(r"netcoreapp\d\.\d|net[5-7]\.0", base):
        return "net8.0" + suffix
    if re.fullmatch(r"netstandard1\.\d", base):
        return "netstandard2.0"
    return tf


# Attributes the C# compiler emits itself; ILSpy sometimes prints them and the compiler then rejects them (CS8335).
RESERVED_ATTR = re.compile(
    r"^\s*\[(assembly|module):\s*(System\.Runtime\.CompilerServices\.)?"
    r"(RefSafetyRules|NullablePublicOnly|Nullable|NullableContext|IsReadOnly|IsByRefLike|IsUnmanaged|"
    r"EmbeddedAttribute|ScopedRef|RequiresLocation|ParamCollection)(Attribute)?\s*(\(.*\))?\s*\]\s*$",
    re.M)


def fix_decompiler_artifacts(src: Path, jl) -> int:
    """Remove compiler-reserved attributes ILSpy printed (logged, so the user sees every change)."""
    fixed = 0
    for cs in src.rglob("*.cs"):
        text = cs.read_text("utf-8", errors="replace")
        new, n = RESERVED_ATTR.subn("", text)
        if n:
            cs.write_text(new, "utf-8", newline="")
            fixed += n
            jl(f"  removed {n} compiler-reserved attribute(s) printed by the decompiler in {cs.relative_to(src).as_posix()}")
    return fixed


def process_dotnet_rebuild(job: AnalysisJob, project: Project) -> None:
    """ILSpy C# project + the user's edits -> dotnet build (offline) -> zip of the build output."""
    settings = get_settings()
    jl = JobLogger(job.id)
    pid = project.id
    with SessionLocal() as s:
        build = s.scalars(select(Build).where(Build.job_id == job.id)).one()
        modified = s.scalars(select(SourceFile).where(SourceFile.project_id == pid, SourceFile.origin == "ilspy",
                                                      SourceFile.is_modified.is_(True))).all()
    src_orig = storage.extracted_dir(pid, "ilspy")
    if not any(src_orig.rglob("*.csproj")):
        raise RuntimeError("The ILSpy project file is missing, so this assembly cannot be rebuilt. Re-run the analysis.")

    work = storage.project_dir(pid) / "work" / f"rebuild-{build.id}"
    shutil.rmtree(work, ignore_errors=True)
    src, out, home = work / "src", work / "out", work / "home"
    home.mkdir(parents=True)
    try:
        jl("Preparing sources: ILSpy C# project + your edits", progress=5, stage="Preparing sources")
        shutil.copytree(src_orig, src, symlinks=False)
        applied = 0
        for f in modified:
            mp = storage.safe_join(storage.modified_dir(pid, "ilspy"), f.path)
            if mp.exists():
                dest = storage.safe_join(src, f.path)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(mp, dest)
                applied += 1
                jl(f"  applied edit: {f.path}")
        fix_decompiler_artifacts(src, jl)
        csproj = sorted(src.rglob("*.csproj"), key=lambda p: len(p.parts))[0]
        text = csproj.read_text("utf-8", errors="replace")
        if "Sdk=" not in text:
            raise RuntimeError("ILSpy produced an old-style (non-SDK) project file, which cannot be built offline.")
        tf_m = re.search(r"<TargetFramework>([^<]+)</TargetFramework>", text)
        tf = tf_m.group(1) if tf_m else None
        if tf and (new := retarget_framework(tf)) != tf:
            text = text.replace(tf_m.group(0), f"<TargetFramework>{new}</TargetFramework>")
            jl(f"Target framework {tf} retargeted to {new} (the reference assemblies available offline)", force=True)
            tf = new
        csproj.write_text(text, "utf-8", newline="")
        (src / "NuGet.Config").write_text(NUGET_CONFIG.format(fallback=settings.nuget_offline_dir), "utf-8")
        jl(f"{applied} edited file(s) applied; building {csproj.relative_to(src).as_posix()} ({tf})",
           progress=15, stage="Building with dotnet")

        out_type = (re.search(r"<OutputType>([^<]+)</OutputType>", text) or [None, "Library"])[1].lower()
        args = [settings.dotnet_bin, "build", str(csproj), "-c", "Release", "-o", str(out), "-nologo",
                "-v", "minimal", "-nodeReuse:false", "-p:UseSharedCompilation=false",
                "-p:EnableWindowsTargeting=true", "-p:TreatWarningsAsErrors=false", "-p:GenerateDocumentationFile=false"]
        if out_type in ("exe", "winexe") and tf and tf.startswith("net8.0"):
            # AnyCPU assemblies also say x86 in the PE header; ILSpy writes PlatformTarget only when it matters
            rid = "win-x86" if re.search(r"<PlatformTarget>\s*x86\s*<", text, re.I) else "win-x64"
            args += [f"-p:RuntimeIdentifier={rid}", "-p:SelfContained=false"]
        env = {**os.environ, "DOTNET_CLI_HOME": str(home), "NUGET_PACKAGES": str(work / "nuget"),
               "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1", "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
               "MSBUILDDISABLENODEREUSE": "1", "TMPDIR": str(home)}
        errors: list[str] = []

        def on_line(line: str):
            if re.search(r": error [A-Z]+\d+", line):
                errors.append(line.strip())
                jl(line[:500])
            elif re.search(r"warning|->", line):
                jl(line[:300])

        code = run_tool(job.id, "dotnet", args, jl, on_line, env=env)
        built = [p for p in out.rglob("*") if p.is_file()] if out.exists() else []
        if code != 0 or not built:
            uniq = list(dict.fromkeys(re.sub(r"\s*\[[^\]]*\.csproj[^\]]*\]$", "", e) for e in errors))
            detail = "\n".join(uniq[:15]) or "see the build log"
            raise RuntimeError("dotnet could not build the decompiled project. Decompiled C# often needs manual "
                               f"fixes, or a referenced DLL is missing.\n{detail}")

        jl("Packaging build output", progress=85, stage="Packaging")
        stem = re.sub(r"[^\w.\-]", "_", Path(project.original_filename).stem)[:100] or "assembly"
        out_dir = storage.builds_dir(pid) / str(build.id)
        out_dir.mkdir(parents=True, exist_ok=True)
        final = out_dir / f"{stem}-rebuilt.zip"
        import zipfile
        with zipfile.ZipFile(final, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("README_REBUILD.txt",
                       "Rebuilt by RE Studio from ILSpy-decompiled C# plus your edits (dotnet build, Release).\n"
                       "It is NOT byte-identical to the original and is not strong-name or Authenticode signed.\n"
                       f"Original: {project.original_filename} (SHA-256 {project.sha256})\nTarget framework: {tf}\n")
            for p in sorted(built):
                z.write(p, p.relative_to(out).as_posix())
        digest = hashlib.sha256(final.read_bytes()).hexdigest()
        jl(f"Built {final.name} ({final.stat().st_size} bytes, {len(built)} files), sha256 {digest}", force=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    now = datetime.now(timezone.utc)
    with SessionLocal() as s:
        b = s.get(Build, build.id)
        b.status, b.finished_at, b.included_edits = "succeeded", now, applied
        b.artifact_name, b.artifact_size, b.artifact_sha256 = final.name, final.stat().st_size, digest
        b.signer = "unsigned (no strong-name or Authenticode signature)"
        j = s.get(AnalysisJob, job.id)
        j.status, j.progress, j.stage, j.finished_at = "succeeded", 100, "Done", now
        j.log = "\n".join(jl.lines[-2000:])
        s.commit()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    def _sig(*_):
        global _stop
        _stop = True
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    init_db()
    recover_stale()
    log.info("worker %s started; job kinds: %s", WORKER_ID, ", ".join(worker_kinds()))
    while not _stop:
        claimed = claim_job()
        if claimed:
            run_one(*claimed)
        else:
            time.sleep(get_settings().worker_poll_s)


if __name__ == "__main__":
    main()
