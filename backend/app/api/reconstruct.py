from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AnalysisJob, Project, Reconstruction, SourceFile
from ..services import report
from ..worker.reconstruct import LANGUAGES
from .projects import require_owner

router = APIRouter(prefix="/api/projects/{pid}", tags=["reconstruct"], dependencies=[Depends(require_owner)])


class ReconstructIn(BaseModel):
    target_language: str
    instructions: str = Field("", max_length=4000)
    replace_existing: bool = False  # starting a new reconstruction discards the previous one and its edits


def rec_out(r: Reconstruction, job: AnalysisJob | None) -> dict:
    plan = r.plan or {}
    return {
        "id": str(r.id), "target_language": r.target_language, "language_label": LANGUAGES.get(r.target_language),
        "instructions": r.instructions, "status": r.status, "error": r.error, "model": r.model,
        "files_total": r.files_total, "files_done": r.files_done, "files_failed": r.files_failed or [],
        "overview": plan.get("overview"), "target_stack": plan.get("target_stack"),
        "build_instructions": plan.get("build_instructions"), "assumptions": plan.get("assumptions") or [],
        "not_reconstructed": plan.get("not_reconstructed") or [],
        "files": [{"path": f["path"], "purpose": f["purpose"], "sources": f["sources"]} for f in plan.get("files", [])],
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "progress": job.progress if job else None, "stage": job.stage if job else None,
    }


@router.post("/reconstructions", status_code=202)
def start(pid: uuid.UUID, body: ReconstructIn, p: Project = Depends(require_owner), db: Session = Depends(get_db)):
    if body.target_language not in LANGUAGES:
        raise HTTPException(422, f"Unsupported language. Choose one of: {', '.join(LANGUAGES)}")
    if p.status != "ready":
        raise HTTPException(409, "Analysis has not finished for this project.")
    if db.scalar(select(Reconstruction.id).where(Reconstruction.project_id == pid,
                                                 Reconstruction.status.in_(("queued", "running", "cancelling"))).limit(1)):
        raise HTTPException(409, "A reconstruction is already in progress.")
    has_existing = db.scalar(select(SourceFile.id).where(SourceFile.project_id == pid,
                                                         SourceFile.origin == "reconstructed").limit(1))
    if has_existing and not body.replace_existing:
        raise HTTPException(409, "This project already has a reconstruction. Starting a new one replaces it and any "
                                 "edits you made to it (export it first to keep a copy).")
    job = AnalysisJob(project_id=pid, kind="reconstruct", stage="Waiting for AI worker")
    db.add(job)
    db.flush()
    r = Reconstruction(project_id=pid, job_id=job.id, target_language=body.target_language,
                       instructions=body.instructions.strip() or None)
    db.add(r)
    db.commit()
    return rec_out(r, job)


@router.get("/reconstructions")
def list_recs(pid: uuid.UUID, db: Session = Depends(get_db)):
    recs = db.scalars(select(Reconstruction).where(Reconstruction.project_id == pid)
                      .order_by(Reconstruction.created_at.desc())).all()
    jobs = {j.id: j for j in db.scalars(select(AnalysisJob).where(
        AnalysisJob.id.in_([r.job_id for r in recs])))} if recs else {}
    return [rec_out(r, jobs.get(r.job_id)) for r in recs]


@router.post("/reconstructions/{rid}/cancel")
def cancel(pid: uuid.UUID, rid: uuid.UUID, db: Session = Depends(get_db)):
    r = db.get(Reconstruction, rid)
    if not r or r.project_id != pid:
        raise HTTPException(404, "Reconstruction not found")
    if r.status == "queued":  # not picked up yet: cancel outright
        r.status = "cancelled"
        job = db.get(AnalysisJob, r.job_id)
        job.status, job.error = "failed", "Cancelled by user"
    elif r.status == "running":
        r.status = "cancelling"  # the AI worker stops before its next file
    else:
        raise HTTPException(409, f"Reconstruction is already {r.status}.")
    db.commit()
    return {"status": r.status}


@router.get("/report")
def get_report(pid: uuid.UUID, format: Literal["html", "md"] = "html", download: bool = False,
               p: Project = Depends(require_owner), db: Session = Depends(get_db)):
    doc = report.build_report(db, p)
    base = p.name.rsplit(".", 1)[0]
    headers = {"Content-Disposition": f'attachment; filename="{base}-report.{format}"'} if download else {}
    if format == "md":
        return PlainTextResponse(doc.markdown(), media_type="text/markdown; charset=utf-8", headers=headers)
    return HTMLResponse(doc.html(f"Analysis report: {p.name}"), headers=headers)
