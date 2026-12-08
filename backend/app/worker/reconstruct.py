"""AI reconstruction: re-implement the analysed program in another language with Claude.

Runs in the `ai-worker` service (has internet, no decompilers). Two phases:
  1. plan  - one call sees the app's facts, file list and key files, and designs the target project
  2. write - one call per planned file, given the decompiled sources the plan mapped to it
Output goes to storage reconstructed/ and is indexed as origin "reconstructed" (fidelity "generated"), so it can
be browsed, explained, edited and exported like any other code. It is a new program inspired by the original's
observed behaviour, never a recovery of the original source.
"""
from __future__ import annotations

import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath

from sqlalchemy import delete, select

from ..config import get_settings
from ..db import SessionLocal
from ..models import AnalysisJob, Project, Reconstruction, SourceFile
from ..services import ai, libraries, storage

LANGUAGES = {
    "python": "Python 3", "java": "Java", "kotlin": "Kotlin", "csharp": "C#", "typescript": "TypeScript",
    "javascript": "JavaScript", "go": "Go", "rust": "Rust", "cpp": "C++", "c": "C", "swift": "Swift",
    "dart": "Dart / Flutter", "php": "PHP",
}

SYSTEM = """You are a senior software engineer re-implementing a program in another language for a developer \
who owns it or is authorised to study it. You are given output from decompilers (JADX/Apktool for Android, \
ILSpy for .NET, Ghidra pseudo-C for native code). That output is an APPROXIMATION: names may be obfuscated and \
control flow restructured.

Write a clean, idiomatic, working program in the target language that reproduces the behaviour the decompiled \
code shows. Rules:
- Re-implement; do not transliterate decompiler artefacts (synthetic names, goto-style flow, register variables). \
Choose meaningful names where the behaviour makes the purpose clear.
- Third-party libraries in the original: use the target ecosystem's idiomatic equivalent, or leave a clearly \
marked TODO when no equivalent exists. Never reproduce library internals.
- Never invent features the code does not show. When behaviour depends on code you were not given (servers, \
native code, missing classes), write a small, clearly marked stub and say so in the notes.
- Do not include credentials, API keys or secrets found in the material; replace them with configuration lookups.
- Every file starts with a short header comment saying it was AI-reconstructed from decompiled code and must be \
reviewed before use."""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "overview": {"type": "string", "description": "What the program does, as understood from the material"},
        "target_stack": {"type": "string", "description": "Language version, framework and libraries chosen"},
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path in the new project"},
                    "purpose": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"},
                                "description": "Paths (exactly as listed) of the decompiled files this file is based on"},
                },
                "required": ["path", "purpose", "sources"],
                "additionalProperties": False,
            },
        },
        "build_instructions": {"type": "string"},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "not_reconstructed": {"type": "array", "items": {"type": "string"},
                              "description": "Parts of the original deliberately left out and why"},
    },
    "required": ["overview", "target_stack", "files", "build_instructions", "assumptions", "not_reconstructed"],
    "additionalProperties": False,
}

FILE_SCHEMA = {
    "type": "object",
    "properties": {
        "content": {"type": "string", "description": "The complete file content"},
        "notes": {"type": "array", "items": {"type": "string"},
                  "description": "Stubs, TODOs, assumptions and differences from the original"},
    },
    "required": ["content", "notes"],
    "additionalProperties": False,
}


@dataclass
class Src:
    key: str  # "<origin>/<path>", as shown to the model
    origin: str
    path: str
    size: int
    rank: int  # lower = more important


class Cancelled(Exception):
    pass


def _native_skip(name: str) -> bool:
    n = name.lower()
    return (n.startswith(("_", "thunk", "ordinal_", "operator", "std::", "__")) or "@" in n
            or n in ("entry_crt", "pre_c_initialization", "post_pc_initialization"))


def select_sources(project: Project) -> list[Src]:
    """Application code worth re-implementing, most important first. Library code is left out."""
    pid = project.id
    facts = project.facts or {}
    with SessionLocal() as s:
        rows = s.execute(select(SourceFile.origin, SourceFile.path, SourceFile.size).where(
            SourceFile.project_id == pid, SourceFile.is_text.is_(True),
            SourceFile.origin != "reconstructed")).all()
    out: list[Src] = []
    launcher = {c["name"] for c in ((facts.get("manifest") or {}).get("components") or {}).get("activity", [])
                if c.get("launcher")}
    app_cls = (facts.get("manifest") or {}).get("application_class")
    entry = {(n or "").replace(".", "/") for n in launcher | {app_cls}}
    has_jadx = any(o == "jadx" for o, _, _ in rows)
    for origin, path, size in rows:
        rank = None
        if project.app_type == "android_apk":
            if libraries.is_library_path(origin, path):
                continue
            if origin == "jadx" and path.startswith("sources/") and path.endswith((".java", ".kt")):
                cls = path[len("sources/"):].rsplit(".", 1)[0]
                if re.search(r"(^|/)(R|BuildConfig)(\$\w+)?$", cls):
                    continue
                rank = 0 if cls in entry else 2
            elif origin == "apktool" and path == "AndroidManifest.xml":
                rank = 0
            elif origin == "apktool" and re.match(r"res/(layout|menu|navigation|xml)[^/]*/.+\.xml$", path):
                rank = 3
            elif origin == "apktool" and path in ("res/values/strings.xml", "res/values/colors.xml"):
                rank = 3
            elif origin == "apktool" and not has_jadx and path.endswith(".smali"):
                rank = 2
        elif project.app_type == "dotnet_pe":
            if path.endswith((".cs", ".xaml")):
                rank = 4 if path.endswith("AssemblyInfo.cs") else 0 if re.search(r"(^|/)(Program|App|Main\w*)\.(cs|xaml)$", path) else 2
            elif path.endswith(".csproj"):
                rank = 1
        elif project.app_type == "native_pe":
            if path.startswith("functions/") and path.endswith(".c"):
                name = path[len("functions/"):].split("_", 1)[-1][:-2]
                if _native_skip(name):
                    continue
                rank = 0 if name.lower() in ("main", "wmain", "winmain", "wwinmain", "entry") else 2
            elif path in ("program_info.txt", "strings.tsv", "functions_index.tsv"):
                rank = 1
        if rank is not None:
            out.append(Src(f"{origin}/{path}", origin, path, size, rank))
    out.sort(key=lambda x: (x.rank, x.path))
    return out


def read_current(pid, src: Src, limit: int) -> str:
    """The user's edited version if there is one, else the original extraction."""
    mod = storage.safe_join(storage.modified_dir(pid, src.origin), src.path)
    path = mod if mod.exists() else storage.safe_join(storage.extracted_dir(pid, src.origin), src.path)
    with path.open("rb") as f:
        data = f.read(limit + 1)
    text = data[:limit].decode("utf-8", errors="replace")
    return text + ("\n…[truncated]" if len(data) > limit else "")


def facts_summary(project: Project) -> str:
    f = project.facts or {}
    m = f.get("manifest") or {}
    lines = [f"File: {project.original_filename} ({project.app_type}, {project.architecture})"]
    if m:
        lines += [f"Package: {m.get('package')}  version {m.get('versionName')}  minSdk {m.get('minSdkVersion')}",
                  f"Permissions: {', '.join(m.get('permissions') or [])}"]
    if a := f.get("assembly"):
        lines.append(f"Assembly: {a.get('assembly_name')} {a.get('output_type')} {a.get('target_framework')}; "
                     f"references: {', '.join(a.get('references') or [])}")
    if g := f.get("ghidra"):
        lines.append(f"Native: compiler {g.get('compiler')}, entry points {', '.join(g.get('entry_points') or [])}")
    if libs := f.get("libraries"):
        lines.append("Libraries detected (do not re-implement; use idiomatic equivalents): " +
                     ", ".join(f"{x['name']} ({x['category']})" for x in libs[:40]))
    return "\n".join(lines)


def _safe_rel(path: str) -> str | None:
    p = PurePosixPath(path.strip().lstrip("/").replace("\\", "/"))
    if not p.parts or ".." in p.parts or p.is_absolute() or len(str(p)) > 300:
        return None
    if p.parts[0] in (".git",) or str(p) == "RECONSTRUCTION_NOTES.md":
        return None
    return str(p)


def _check_cancel(rid):
    with SessionLocal() as s:
        if s.get(Reconstruction, rid).status == "cancelling":
            raise Cancelled()


def process_reconstruct(job: AnalysisJob, project: Project, jl, index_files) -> None:
    settings = get_settings()
    pid = project.id
    with SessionLocal() as s:
        rec = s.scalars(select(Reconstruction).where(Reconstruction.job_id == job.id)).one()
        rid, lang, instructions = rec.id, rec.target_language, rec.instructions or ""
    lang_label = LANGUAGES.get(lang, lang)

    # fresh output area: previous reconstruction and its edits are replaced
    with SessionLocal() as s:
        s.execute(delete(SourceFile).where(SourceFile.project_id == pid, SourceFile.origin == "reconstructed"))
        s.commit()
    out = storage.extracted_dir(pid, "reconstructed")
    shutil.rmtree(out, ignore_errors=True)
    shutil.rmtree(storage.modified_dir(pid, "reconstructed"), ignore_errors=True)
    out.mkdir(parents=True)

    sources = select_sources(project)
    if not sources:
        raise RuntimeError("No application code was found to reconstruct (everything matched known libraries).")
    by_key = {x.key: x for x in sources}
    jl(f"{len(sources)} application file(s) selected (library code left out)", progress=3,
       stage="Planning the new project")

    # ---- phase 1: plan
    listing = "\n".join(f"{x.key}  ({x.size} bytes)" for x in sources[:3000])
    budget = settings.recon_plan_chars
    key_parts = []
    for x in sources:
        if budget <= 0:
            break
        text = read_current(pid, x, min(budget, 40_000))
        key_parts.append(f'<file path="{x.key}">\n{text}\n</file>')
        budget -= len(text)
    prefs = f"\n\nUser's preferences for the new project (follow them where they do not conflict with the rules):\n{instructions}" if instructions.strip() else ""
    prompt = (f"Target language: {lang_label}{prefs}\n\nVerified facts:\n{facts_summary(project)}\n\n"
              f"Application files available (path, size):\n{listing}\n\n"
              f"Contents of the most important files:\n" + "\n".join(key_parts) +
              f"\n\nDesign the new {lang_label} project. Include the project/build file(s) the ecosystem expects "
              f"and a README.md. At most {settings.recon_max_files} files. Map each file to the decompiled "
              "files it re-implements, using the paths exactly as listed.")
    plan, model = ai.call_json(SYSTEM, prompt, PLAN_SCHEMA, max_tokens=32000, effort="high", what="The plan")

    files, seen = [], set()
    for f in plan.get("files", []):
        rel = _safe_rel(f.get("path", ""))
        if not rel or rel.lower() in seen:
            continue
        seen.add(rel.lower())
        files.append({"path": rel, "purpose": f.get("purpose", ""),
                      "sources": [k for k in f.get("sources", []) if k in by_key]})
    files = files[:settings.recon_max_files]
    if not files:
        raise RuntimeError("The model returned an empty plan; try again or narrow the instructions.")
    plan["files"] = files
    with SessionLocal() as s:
        r = s.get(Reconstruction, rid)
        r.plan, r.files_total, r.model = plan, len(files), model
        s.commit()
    jl(f"Plan: {len(files)} file(s) in {plan.get('target_stack')}", progress=10,
       stage=f"Writing files 0/{len(files)}")

    # ---- phase 2: write files
    outline = "\n".join(f"- {f['path']}: {f['purpose']}" for f in files)
    lock = threading.Lock()
    state = {"done": 0, "failed": [], "notes": {}}

    def write_one(f):
        _check_cancel(rid)
        budget = settings.recon_file_chars
        parts = []
        for k in f["sources"]:
            if budget <= 0:
                parts.append(f'<file path="{k}">[omitted: input budget reached]</file>')
                continue
            text = read_current(pid, by_key[k], budget)
            parts.append(f'<file path="{k}">\n{text}\n</file>')
            budget -= len(text)
        p = (f"Target language: {lang_label}{prefs}\n\nProject overview: {plan.get('overview')}\n"
             f"Stack: {plan.get('target_stack')}\n\nAll files in the new project:\n{outline}\n\n"
             f"Write the complete content of: {f['path']}\nPurpose: {f['purpose']}\n\n"
             f"Verified facts:\n{facts_summary(project)}\n\nDecompiled material it is based on:\n" +
             ("\n".join(parts) if parts else "(none: this file is project scaffolding)"))
        try:
            res, _ = ai.call_json(SYSTEM, p, FILE_SCHEMA, max_tokens=64000, effort="medium",
                                  what=f"File {f['path']}")
            dest = storage.safe_join(out, f["path"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(res["content"], "utf-8", newline="")
            with lock:
                state["notes"][f["path"]] = res.get("notes", [])
        except ai.AIUnavailable as e:
            if "credentials" in str(e) or "rejected the credentials" in str(e):
                raise
            with lock:
                state["failed"].append(f"{f['path']}: {e}")
        with lock:
            state["done"] += 1
            n = state["done"]
        jl(f"  {f['path']} ({'ok' if f['path'] in state['notes'] else 'failed'})",
           progress=10 + int(85 * n / len(files)), stage=f"Writing files {n}/{len(files)}")
        with SessionLocal() as s:
            r = s.get(Reconstruction, rid)
            r.files_done, r.files_failed = n, list(state["failed"])
            s.commit()

    with ThreadPoolExecutor(max_workers=max(1, ai.max_parallel())) as ex:
        for fut in [ex.submit(write_one, f) for f in files]:
            fut.result()  # re-raises credential errors / cancellation

    # ---- notes file (generated by us from the plan, not by the model)
    md = [f"# AI reconstruction in {lang_label}", "",
          f"> This project was **generated by AI** ({model}) from decompiled code. It is a new implementation of the "
          "behaviour observed in the original program, not its original source code. Review, build and test it "
          "before relying on it.", "",
          f"- Original file: {project.original_filename} (SHA-256 {project.sha256})",
          f"- Model: {model}", f"- Generated: {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}", "",
          "## Overview", plan.get("overview", ""), "", "## Stack", plan.get("target_stack", ""), "",
          "## Build", plan.get("build_instructions", ""), "", "## Assumptions",
          *[f"- {a}" for a in plan.get("assumptions", [])], "", "## Not reconstructed",
          *[f"- {a}" for a in plan.get("not_reconstructed", [])], "", "## Files"]
    for f in files:
        md.append(f"### {f['path']}")
        md.append(f["purpose"])
        if f["sources"]:
            md.append("Based on: " + ", ".join(f"`{k}`" for k in f["sources"]))
        md += [f"- {n}" for n in state["notes"].get(f["path"], [])]
        md.append("")
    if state["failed"]:
        md += ["## Files that could not be generated", *[f"- {x}" for x in state["failed"]]]
    (out / "RECONSTRUCTION_NOTES.md").write_text("\n".join(md), "utf-8", newline="")

    count = index_files(pid, "reconstructed", out)
    now = datetime.now(timezone.utc)
    with SessionLocal() as s:
        r = s.get(Reconstruction, rid)
        r.status = "partial" if state["failed"] else "succeeded"
        r.files_done, r.files_failed, r.finished_at = state["done"], state["failed"], now
        j = s.get(AnalysisJob, job.id)
        j.status, j.progress, j.stage, j.finished_at = r.status, 100, "Done", now
        j.log = "\n".join(jl.lines[-2000:])
        s.commit()
    jl(f"Indexed {count} file(s)", force=True)
