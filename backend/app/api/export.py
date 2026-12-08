from __future__ import annotations

import uuid
import zipfile
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Build, SourceFile
from ..services import report, storage
from .projects import get_project, require_owner

# every route here requires the signed-in user to own {pid}
router = APIRouter(prefix="/api/projects/{pid}", tags=["export"], dependencies=[Depends(require_owner)])

NOTICE = """This archive was produced by RE Studio (AI Reverse Engineering Platform).
Decompiled sources (jadx/, apktool/, ilspy/, ghidra/) are an APPROXIMATION of the original program generated
by decompilers. They are not the exact original source code and may not compile without manual fixes.
reconstructed/ (if present) is a NEW program written by AI from that decompiled code; review it before use.
"""


@router.get("/export/{kind}")
def export(pid: uuid.UUID,
           kind: Literal["upload", "extracted", "workspace", "modified", "reconstructed", "package"],
           db: Session = Depends(get_db)):
    """
    upload        - the original uploaded binary
    extracted     - untouched decompiler output
    workspace     - decompiler output with the user's edits applied
    modified      - only the files the user edited
    reconstructed - the AI-reconstructed project with the user's edits
    package       - everything to hand over: report, edited decompiled code, reconstructed project, latest builds
    """
    p = get_project(db, pid)
    if kind == "upload":
        files = list(storage.upload_dir(pid).glob(f"{p.sha256}.*"))
        if not files:
            raise HTTPException(404, "Original upload missing")
        return FileResponse(files[0], filename=p.original_filename, media_type="application/octet-stream")
    if p.status != "ready":
        raise HTTPException(409, "Analysis has not finished")

    out_dir = storage.exports_dir(pid)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{kind}.zip"
    q = select(SourceFile).where(SourceFile.project_id == pid)
    if kind == "modified":
        q = q.where(SourceFile.is_modified.is_(True))
    elif kind == "reconstructed":
        q = q.where(SourceFile.origin == "reconstructed")
    elif kind == "extracted":
        q = q.where(SourceFile.origin != "reconstructed")
    rows = db.scalars(q.order_by(SourceFile.origin, SourceFile.path)).all()
    if kind == "modified" and not rows:
        raise HTTPException(404, "No modified files yet")
    if kind == "reconstructed" and not rows:
        raise HTTPException(404, "No AI reconstruction yet")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README_NOTICE.txt", NOTICE)
        for f in rows:
            orig = storage.safe_join(storage.extracted_dir(pid, f.origin), f.path)
            mod = storage.safe_join(storage.modified_dir(pid, f.origin), f.path)
            src = mod if (kind != "extracted" and f.is_modified and mod.exists()) else orig
            if not src.exists():
                continue
            if kind == "reconstructed":
                z.write(src, f.path)
            elif kind == "package":
                z.write(src, (f"reconstructed/{f.path}" if f.origin == "reconstructed" else f"decompiled/{f.origin}/{f.path}"))
            else:
                z.write(src, f"{f.origin}/{f.path}")
        if kind == "package":
            doc = report.build_report(db, p)
            z.writestr("REPORT.md", doc.markdown())
            z.writestr("REPORT.html", doc.html(f"Analysis report: {p.name}"))
            seen = set()
            for b in db.scalars(select(Build).where(Build.project_id == pid, Build.status == "succeeded")
                                .order_by(Build.created_at.desc())):
                art = storage.builds_dir(pid) / str(b.id) / (b.artifact_name or "")
                if b.kind not in seen and b.artifact_name and art.exists():
                    seen.add(b.kind)
                    z.write(art, f"builds/{b.artifact_name}")
    base = p.name.rsplit(".", 1)[0]
    return FileResponse(out, filename=f"{base}-{kind}.zip", media_type="application/zip")


