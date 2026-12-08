from __future__ import annotations

import hashlib
import json
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Explanation, SourceFile
from ..services import ai
from .files import _file, read_current
from .projects import get_project, require_owner

# every route here requires the signed-in user to own {pid}
router = APIRouter(prefix="/api/projects/{pid}", tags=["ai"], dependencies=[Depends(require_owner)])


class ExplainBody(BaseModel):
    scope: Literal["project", "folder", "file", "selection"]
    file_id: uuid.UUID | None = None
    folder: str | None = None  # "origin:path/prefix"
    start_line: int | None = None
    end_line: int | None = None
    refresh: bool = False


def _cached(db, pid, scope, target, digest):
    return db.scalars(select(Explanation).where(
        Explanation.project_id == pid, Explanation.scope == scope, Explanation.target == target,
        Explanation.content_sha256 == digest).order_by(Explanation.created_at.desc()).limit(1)).first()


@router.post("/explain")
async def explain(pid: uuid.UUID, body: ExplainBody, db: Session = Depends(get_db)):
    p = get_project(db, pid)
    if p.status != "ready":
        raise HTTPException(409, "Analysis has not finished for this project.")
    file_id = None

    if body.scope in ("file", "selection"):
        if not body.file_id:
            raise HTTPException(400, "file_id required")
        f = _file(db, pid, body.file_id)
        if not f.is_text:
            raise HTTPException(400, "Binary files cannot be explained")
        text, modified = read_current(f)
        file_id = f.id
        kind = "user-modified decompiled" if modified else f.fidelity
        if body.scope == "selection":
            lines = text.splitlines()
            s, e = body.start_line or 1, body.end_line or len(lines)
            if not (1 <= s <= e <= len(lines)):
                raise HTTPException(400, "Invalid line range")
            snippet = "\n".join(lines[s - 1:e])
            target = f"{f.origin}:{f.path}#L{s}-L{e}"
            task = (f"Explain lines {s}-{e} of `{f.path}` ({kind} output from {f.origin}) block by block. "
                    "Line numbers in the material are the real file line numbers.")
            material = ai.number_lines(snippet, s)
        else:
            target = f"{f.origin}:{f.path}"
            task = (f"Explain the file `{f.path}` ({kind} output from {f.origin}): its purpose, every "
                    "class/method/function in `symbols`, and its dependencies.")
            material = ai.number_lines(text)

    elif body.scope == "folder":
        if not body.folder or ":" not in body.folder:
            raise HTTPException(400, "folder must be 'origin:path'")
        origin, prefix = body.folder.split(":", 1)
        prefix = prefix.strip("/")
        files = db.scalars(select(SourceFile).where(
            SourceFile.project_id == pid, SourceFile.origin == origin,
            SourceFile.path.startswith(prefix + "/" if prefix else "")).order_by(SourceFile.path)).all()
        if not files:
            raise HTTPException(404, "Folder empty or not found")
        target = body.folder
        parts = [f"Folder `{prefix or '/'}` ({origin}) contains {len(files)} files."]
        budget = 120_000
        for f in files:
            parts.append(f"- {f.path} ({f.size} bytes, {f.language or 'binary'})")
        for f in files:
            if not f.is_text or budget <= 0:
                continue
            head = "\n".join(read_current(f)[0].splitlines()[:60])
            budget -= len(head)
            parts.append(f"\n### {f.path} (first 60 lines)\n{head}")
        task = ("Explain what this folder is responsible for and what each file in it does. Only the first "
                "60 lines of each file are included, so mark anything beyond that as inference. Line numbers "
                "are not available for this scope: use [] for lines.")
        material = "\n".join(parts)

    else:  # project
        target = "project"
        files = db.scalars(select(SourceFile).where(SourceFile.project_id == pid)).all()
        dirs: dict[str, int] = {}
        for f in files:
            d = f.origin + ":" + "/".join(f.path.split("/")[:4])
            dirs[d] = dirs.get(d, 0) + 1
        top = sorted(dirs.items(), key=lambda kv: -kv[1])[:150]
        manifest = next((f for f in files if f.origin == "apktool" and f.path == "AndroidManifest.xml"), None)
        material = "VERIFIED FACTS (extracted deterministically by the platform):\n" + json.dumps(p.facts, indent=1)
        material += "\n\nDIRECTORY SUMMARY (path prefix: file count):\n" + "\n".join(f"{d}: {n}" for d, n in top)
        if manifest:
            material += "\n\nAndroidManifest.xml (decoded by Apktool):\n" + read_current(manifest)[0][:60_000]
        task = ("Give an overview of the whole application: what it does, its main components and "
                "architecture, third-party libraries, permissions and their likely use. Observations about "
                "the manifest should cite its line numbers; facts from VERIFIED FACTS may use [].")

    digest = hashlib.sha256((task + material).encode()).hexdigest()
    if not body.refresh and (hit := _cached(db, pid, body.scope, target, digest)):
        return {"cached": True, "model": hit.model, "target": target, **hit.result}

    try:
        result = await run_in_threadpool(ai.explain, task, material)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except ValueError as e:
        raise HTTPException(413, str(e)) from e
    model = result.pop("_model", "")
    db.add(Explanation(project_id=pid, file_id=file_id, scope=body.scope, target=target,
                       content_sha256=digest, model=model, result=result))
    db.commit()
    return {"cached": False, "model": model, "target": target, **result}
