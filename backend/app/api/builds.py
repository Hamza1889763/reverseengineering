from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AnalysisJob, Build, Project, SourceFile
from ..services import storage
from .projects import require_owner

# every route here requires the signed-in user to own {pid}
router = APIRouter(prefix="/api/projects/{pid}", tags=["builds"], dependencies=[Depends(require_owner)])


def build_out(b: Build, job: AnalysisJob | None) -> dict:
    return {
        "id": str(b.id), "kind": b.kind, "status": b.status, "error": b.error,
        "included_edits": b.included_edits, "excluded_edits": b.excluded_edits,
        "artifact_name": b.artifact_name, "artifact_size": b.artifact_size, "artifact_sha256": b.artifact_sha256,
        "signer": b.signer,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "finished_at": b.finished_at.isoformat() if b.finished_at else None,
        "progress": job.progress if job else None, "stage": job.stage if job else None,
        "log": (job.log or "")[-8000:] if job and b.status == "failed" else None,
    }


# app type -> (job kind, build kind, origin whose edits are compiled in)
REBUILD = {"android_apk": ("apk_rebuild", "apk", "apktool"), "dotnet_pe": ("dotnet_rebuild", "dotnet", "ilspy")}


@router.post("/rebuild", status_code=202)
def rebuild(pid: uuid.UUID, p: Project = Depends(require_owner), db: Session = Depends(get_db)):
    if p.app_type not in REBUILD:
        raise HTTPException(501, "Native code decompiled by Ghidra is pseudo-C and cannot be compiled back into "
                                 "an executable. Use AI reconstruction to get a buildable project instead.")
    job_kind, build_kind, origin = REBUILD[p.app_type]
    if p.status != "ready":
        raise HTTPException(409, "Analysis has not finished for this project.")
    if origin == "apktool" and not (storage.extracted_dir(pid, "apktool") / "apktool.yml").exists():
        raise HTTPException(409, "Apktool output is missing; re-run the analysis before rebuilding.")
    if origin == "ilspy" and not any(storage.extracted_dir(pid, "ilspy").rglob("*.csproj")):
        raise HTTPException(409, "The ILSpy project file is missing; re-run the analysis before rebuilding.")
    running = db.scalar(select(Build).where(Build.project_id == pid, Build.status.in_(("queued", "running"))))
    if running:
        raise HTTPException(409, "A rebuild is already in progress.")
    # e.g. edits to JADX's Java output are for reading only: it cannot be compiled back into the APK.
    excluded = db.scalars(select(SourceFile.path).where(
        SourceFile.project_id == pid, SourceFile.is_modified.is_(True),
        SourceFile.origin.not_in((origin, "reconstructed")))).all()
    included = db.scalar(select(SourceFile.id).where(
        SourceFile.project_id == pid, SourceFile.is_modified.is_(True), SourceFile.origin == origin).limit(1))
    job = AnalysisJob(project_id=pid, kind=job_kind, stage="Waiting for worker")
    db.add(job)
    db.flush()
    b = Build(project_id=pid, job_id=job.id, kind=build_kind, excluded_edits=list(excluded))
    db.add(b)
    db.commit()
    out = build_out(b, job)
    out["has_included_edits"] = included is not None
    return out


@router.get("/builds")
def list_builds(pid: uuid.UUID, db: Session = Depends(get_db)):
    builds = db.scalars(select(Build).where(Build.project_id == pid).order_by(Build.created_at.desc())).all()
    jobs = {j.id: j for j in db.scalars(select(AnalysisJob).where(
        AnalysisJob.id.in_([b.job_id for b in builds])))} if builds else {}
    return [build_out(b, jobs.get(b.job_id)) for b in builds]


@router.get("/builds/{bid}/download")
def download_build(pid: uuid.UUID, bid: uuid.UUID, db: Session = Depends(get_db)):
    b = db.get(Build, bid)
    if not b or b.project_id != pid or b.status != "succeeded" or not b.artifact_name:
        raise HTTPException(404, "Build not found")
    path = storage.safe_join(storage.builds_dir(pid), f"{b.id}/{b.artifact_name}")
    if not path.exists():
        raise HTTPException(404, "Build file is missing")
    media = "application/vnd.android.package-archive" if path.suffix == ".apk" else "application/zip"
    return FileResponse(path, filename=b.artifact_name, media_type=media)
