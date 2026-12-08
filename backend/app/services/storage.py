"""Filesystem layout. Originals (upload/, extracted/) are never modified after the worker writes them."""
from __future__ import annotations

import uuid
from pathlib import Path, PurePosixPath

from ..config import get_settings

ORIGINS = ("jadx", "apktool", "ilspy", "ghidra", "reconstructed")


def project_dir(pid: uuid.UUID | str) -> Path:
    return get_settings().storage_root.resolve() / "projects" / str(pid)


def upload_dir(pid) -> Path:
    return project_dir(pid) / "upload"


def extracted_dir(pid, origin: str) -> Path:
    if origin == "reconstructed":  # AI output lives outside extracted/ so re-analysis never wipes it
        return project_dir(pid) / "reconstructed"
    return project_dir(pid) / "extracted" / origin


def modified_dir(pid, origin: str) -> Path:
    return project_dir(pid) / "modified" / origin


def builds_dir(pid) -> Path:
    return project_dir(pid) / "builds"


def signing_dir(pid) -> Path:
    return project_dir(pid) / "signing"


def exports_dir(pid) -> Path:
    return project_dir(pid) / "exports"


def safe_join(root: Path, rel: str) -> Path:
    """Join a user-supplied relative path, refusing traversal outside root."""
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError("invalid path")
    full = (root / Path(*p.parts)).resolve()
    if root.resolve() not in full.parents and full != root.resolve():
        raise ValueError("invalid path")
    return full


LANG_BY_EXT = {
    ".java": "java", ".kt": "kotlin", ".smali": "smali", ".xml": "xml", ".json": "json",
    ".js": "javascript", ".html": "html", ".css": "css", ".txt": "plaintext", ".properties": "ini",
    ".yml": "yaml", ".yaml": "yaml", ".pro": "plaintext", ".cs": "csharp", ".c": "c", ".cpp": "cpp",
    ".h": "c", ".md": "markdown", ".gradle": "groovy", ".csproj": "xml", ".tsv": "plaintext", ".resx": "xml", ".config": "xml", ".MF": "plaintext", ".SF": "plaintext",
}


def language_for(path: str) -> str | None:
    return LANG_BY_EXT.get(PurePosixPath(path).suffix) or LANG_BY_EXT.get(
        PurePosixPath(path).suffix.lower())


def looks_text(sample: bytes) -> bool:
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError as e:
        # tolerate a multibyte char cut at the sample boundary
        return e.start >= len(sample) - 4
