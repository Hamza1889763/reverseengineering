import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import ai, auth, builds, export, files, projects, reconstruct
from .config import get_settings
from .db import init_db
from .services.ai import provider as ai_provider
from .worker.reconstruct import LANGUAGES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="AI Reverse Engineering Platform", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (auth.router, projects.router, files.router, ai.router, export.router, builds.router, reconstruct.router):
    app.include_router(r)


@app.on_event("startup")
def _startup() -> None:
    get_settings().storage_root.mkdir(parents=True, exist_ok=True)
    init_db()


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/capabilities")
def capabilities():
    """What is actually implemented, so the UI never shows fake features."""
    return {
        "upload": ["apk", "exe", "dll"],
        "decompile": {"android_apk": ["jadx", "apktool"], "dotnet_pe": ["ilspy"], "native_pe": ["ghidra"]},
        "ai_explain": True,
        "reconstruct": {"languages": LANGUAGES, "ai_configured": ai_provider() is not None, "ai_provider": ai_provider()},
        "rebuild": {"android_apk": ["apktool", "uber-apk-signer"], "dotnet_pe": ["dotnet build"]},
        "report": ["html", "md"],
        "export": ["upload", "extracted", "workspace", "modified", "reconstructed", "package"],
    }
