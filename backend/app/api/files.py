from __future__ import annotations

import hashlib
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import FileEdit, SourceFile
from ..services import storage
from .projects import get_project, require_owner

# every route here requires the signed-in user to own {pid}
router = APIRouter(prefix="/api/projects/{pid}", tags=["files"], dependencies=[Depends(require_owner)])

MAX_VIEW_BYTES = 5 * 1024 * 1024


def _file(db: Session, pid: uuid.UUID, fid: uuid.UUID) -> SourceFile:
    f = db.get(SourceFile, fid)
    if not f or f.project_id != pid:
        raise HTTPException(404, "File not found")
    return f


def original_path(f: SourceFile):
    return storage.safe_join(storage.extracted_dir(f.project_id, f.origin), f.path)


def modified_path(f: SourceFile):
    return storage.safe_join(storage.modified_dir(f.project_id, f.origin), f.path)


def read_current(f: SourceFile) -> tuple[str, bool]:
    """Return (text, is_modified)."""
    mp = modified_path(f)
    if f.is_modified and mp.exists():
        return mp.read_text("utf-8"), True
    return original_path(f).read_text("utf-8", errors="replace"), False


@router.get("/tree")
def tree(pid: uuid.UUID, db: Session = Depends(get_db)):
    get_project(db, pid)
    rows = db.execute(
        select(SourceFile.id, SourceFile.origin, SourceFile.path, SourceFile.size, SourceFile.language,
               SourceFile.is_text, SourceFile.fidelity, SourceFile.is_modified)
        .where(SourceFile.project_id == pid).order_by(SourceFile.origin, SourceFile.path)
    ).all()
    return [
        {"id": str(r.id), "origin": r.origin, "path": r.path, "size": r.size, "language": r.language,
         "is_text": r.is_text, "fidelity": r.fidelity, "is_modified": r.is_modified}
        for r in rows
    ]


@router.get("/files/{fid}")
def get_file(pid: uuid.UUID, fid: uuid.UUID, version: str = Query("current", pattern="^(current|original)$"),
             db: Session = Depends(get_db)):
    f = _file(db, pid, fid)
    base = {"id": str(f.id), "origin": f.origin, "path": f.path, "size": f.size, "language": f.language,
            "fidelity": f.fidelity, "is_text": f.is_text, "is_modified": f.is_modified, "sha256": f.sha256}
    if not f.is_text:
        return {**base, "content": None, "note": "Binary file: not shown in the editor."}
    if f.size > MAX_VIEW_BYTES:
        return {**base, "content": None, "note": f"File larger than {MAX_VIEW_BYTES // 2**20} MB."}
    if version == "original":
        text, mod = original_path(f).read_text("utf-8", errors="replace"), False
    else:
        text, mod = read_current(f)
    return {**base, "content": text, "showing_modified": mod}


class SaveBody(BaseModel):
    content: str
    note: str | None = None


@router.put("/files/{fid}")
def save_file(pid: uuid.UUID, fid: uuid.UUID, body: SaveBody, db: Session = Depends(get_db)):
    f = _file(db, pid, fid)
    if not f.is_text:
        raise HTTPException(400, "Binary files cannot be edited")
    if len(body.content.encode()) > MAX_VIEW_BYTES:
        raise HTTPException(413, "Content too large")
    mp = modified_path(f)
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(body.content, "utf-8")
    digest = hashlib.sha256(body.content.encode()).hexdigest()
    db.add(FileEdit(file_id=f.id, content_sha256=digest, content=body.content, note=body.note))
    f.is_modified = True
    db.commit()
    return {"ok": True, "sha256": digest}


@router.post("/files/{fid}/revert")
def revert_file(pid: uuid.UUID, fid: uuid.UUID, db: Session = Depends(get_db)):
    f = _file(db, pid, fid)
    mp = modified_path(f)
    if mp.exists():
        mp.unlink()
    f.is_modified = False
    db.commit()
    return {"ok": True}


@router.get("/files/{fid}/history")
def history(pid: uuid.UUID, fid: uuid.UUID, db: Session = Depends(get_db)):
    _file(db, pid, fid)
    edits = db.scalars(select(FileEdit).where(FileEdit.file_id == fid).order_by(FileEdit.created_at.desc())).all()
    return [{"id": str(e.id), "sha256": e.content_sha256, "note": e.note,
             "created_at": e.created_at.isoformat()} for e in edits]


@router.get("/search")
def search(pid: uuid.UUID, q: str = Query(..., min_length=2, max_length=200), regex: bool = False,
           case: bool = False, origin: str | None = None, limit: int = Query(300, le=2000),
           db: Session = Depends(get_db)):
    get_project(db, pid)
    flags = 0 if case else re.IGNORECASE
    try:
        pat = re.compile(q if regex else re.escape(q), flags)
    except re.error as e:
        raise HTTPException(400, f"Invalid regex: {e}") from e
    stmt = select(SourceFile).where(SourceFile.project_id == pid, SourceFile.is_text.is_(True),
                                    SourceFile.size <= MAX_VIEW_BYTES)
    if origin:
        stmt = stmt.where(SourceFile.origin == origin)
    results, files_scanned = [], 0
    for f in db.scalars(stmt.order_by(SourceFile.origin, SourceFile.path)):
        files_scanned += 1
        name_hit = pat.search(f.path)
        try:
            text, _ = read_current(f)
        except OSError:
            continue
        hits = []
        for i, line in enumerate(text.splitlines(), 1):
            if pat.search(line):
                hits.append({"line": i, "text": line.strip()[:300]})
                if len(hits) >= 20:
                    break
        if hits or name_hit:
            results.append({"id": str(f.id), "origin": f.origin, "path": f.path, "matches": hits})
            if len(results) >= limit:
                break
    return {"results": results, "files_scanned": files_scanned, "truncated": len(results) >= limit}
