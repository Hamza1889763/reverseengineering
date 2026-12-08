from __future__ import annotations

import logging
import re
import shutil
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import AnalysisJob, Build, Project, Reconstruction, User
from ..services import storage
from ..services.auth import current_user
from ..services.detect import UnsupportedFile, detect, hash_stream

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/projects", tags=["projects"], dependencies=[Depends(current_user)])

ALLOWED_EXT = {".apk", ".exe", ".dll"}
JOB_KIND = {"android_apk": "apk_decompile", "dotnet_pe": "dotnet_decompile", "native_pe": "native_decompile"}


def project_out(p: Project, job: AnalysisJob | None = None, tool_runs: bool = False) -> dict:
    out = {
        "id": str(p.id), "name": p.name, "original_filename": p.original_filename,
        "file_size": p.file_size, "md5": p.md5, "sha1": p.sha1, "sha256": p.sha256,
        "file_format": p.file_format, "app_type": p.app_type, "architecture": p.architecture,
        "status": p.status, "error": p.error, "facts": p.facts,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "job": None,
    }
    if job:
        out["job"] = {
            "id": str(job.id), "kind": job.kind, "status": job.status, "progress": job.progress,
            "stage": job.stage, "error": job.error,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        }
        if tool_runs:
            out["job"]["log"] = job.log[-20000:]
            out["job"]["tool_runs"] = [
                {"tool": t.tool, "version": t.version, "command": t.command, "exit_code": t.exit_code,
                 "duration_ms": t.duration_ms, "stderr_tail": t.stderr_tail[-4000:]}
                for t in job.tool_runs
            ]
    return out


ANALYSIS_KINDS = ("apk_decompile", "dotnet_decompile", "native_decompile")


def latest_job(db: Session, pid) -> AnalysisJob | None:
    """Latest *analysis* job (rebuild jobs are reported separately under /builds)."""
    return db.scalars(select(AnalysisJob).where(AnalysisJob.project_id == pid,
                                                AnalysisJob.kind.in_(ANALYSIS_KINDS))
                      .order_by(AnalysisJob.created_at.desc()).limit(1)).first()


def get_project(db: Session, pid: uuid.UUID) -> Project:
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def require_owner(pid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Project:
    """Every route that takes a project id goes through this. 404 (not 403) so ids don't leak."""
    p = db.get(Project, pid)
    if not p or p.owner_id != user.id:
        raise HTTPException(404, "Project not found")
    return p


@router.post("", status_code=201)
async def upload(
    file: UploadFile = File(...),
    ownership_attested: bool = Form(...),
    name: str | None = Form(None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not ownership_attested:
        raise HTTPException(400, "You must confirm you own or are authorised to analyse this software.")
    fname = file.filename or "upload"
    ext = ("." + fname.rsplit(".", 1)[-1].lower()) if "." in fname else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(415, f"Unsupported extension '{ext}'. Allowed: .apk, .exe, .dll")

    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    pid = uuid.uuid4()
    updir = storage.upload_dir(pid)
    updir.mkdir(parents=True, exist_ok=True)
    tmp = updir / "incoming.part"
    size = 0
    try:
        with tmp.open("wb") as out:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
                out.write(chunk)
        if size == 0:
            raise HTTPException(400, "Empty file")
        try:
            det = detect(tmp)
        except UnsupportedFile as e:
            raise HTTPException(415, str(e)) from e
        if det.file_format == "apk" and ext != ".apk" or det.file_format == "pe" and ext == ".apk":
            raise HTTPException(415, f"Extension {ext} does not match detected format {det.file_format}")
        with tmp.open("rb") as f:
            hashes = hash_stream(f)
        final = updir / f"{hashes['sha256']}{ext}"
        tmp.rename(final)
    except BaseException:
        shutil.rmtree(storage.project_dir(pid), ignore_errors=True)
        raise

    safe_name = re.sub(r"[^\w.\- ]", "_", name or fname)[:200]
    p = Project(
        id=pid, owner_id=user.id, name=safe_name, original_filename=fname[:500], file_size=size, **hashes,
        file_format=det.file_format, app_type=det.app_type, architecture=det.architecture,
        facts={"detection": det.facts}, ownership_attested_at=datetime.now(timezone.utc),
    )
    db.add(p)
    job = None
    if kind := JOB_KIND.get(det.app_type):
        p.status = "queued"
        job = AnalysisJob(project_id=pid, kind=kind, stage="Waiting for worker")
        db.add(job)
    else:
        p.status = "unsupported"
        p.error = f"No analysis engine for {det.app_type}; hashes and header facts are available."
    db.commit()
    log.info("project %s uploaded (%s, %d bytes)", pid, det.app_type, size)
    return project_out(p, job)


@router.get("")
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    projects = db.scalars(select(Project).where(Project.owner_id == user.id)
                          .order_by(Project.created_at.desc())).all()
    return [project_out(p, latest_job(db, p.id)) for p in projects]


@router.get("/{pid}")
def get_one(pid: uuid.UUID, p: Project = Depends(require_owner), db: Session = Depends(get_db)):
    return project_out(p, latest_job(db, pid), tool_runs=True)


@router.post("/{pid}/reanalyze", status_code=202)
def reanalyze(pid: uuid.UUID, p: Project = Depends(require_owner), db: Session = Depends(get_db)):
    kind = JOB_KIND.get(p.app_type)
    if not kind:
        raise HTTPException(501, "Analysis engine for this file type is not implemented yet.")
    j = latest_job(db, pid)
    if j and j.status in ("queued", "running"):
        raise HTTPException(409, "Analysis already in progress")
    if db.scalar(select(Build.id).where(Build.project_id == pid, Build.status.in_(("queued", "running"))).limit(1)):
        raise HTTPException(409, "A rebuild is in progress; wait for it to finish")
    p.status, p.error = "queued", None
    job = AnalysisJob(project_id=pid, kind=kind, stage="Waiting for worker")
    db.add(job)
    db.commit()
    return project_out(p, job)


@router.delete("/{pid}", status_code=204)
def delete(pid: uuid.UUID, p: Project = Depends(require_owner), db: Session = Depends(get_db)):
    j = latest_job(db, pid)
    if j and j.status == "running":
        raise HTTPException(409, "Cannot delete while analysis is running")
    if db.scalar(select(Build.id).where(Build.project_id == pid, Build.status == "running").limit(1)):
        raise HTTPException(409, "Cannot delete while a rebuild is running")
    if db.scalar(select(Reconstruction.id).where(Reconstruction.project_id == pid,
                                                 Reconstruction.status.in_(("running", "cancelling"))).limit(1)):
        raise HTTPException(409, "Cannot delete while an AI reconstruction is running; cancel it first")
    db.delete(p)
    db.commit()
    shutil.rmtree(storage.project_dir(pid), ignore_errors=True)
