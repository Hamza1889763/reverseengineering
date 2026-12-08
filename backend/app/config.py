from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://re:re@localhost:5432/re"
    storage_root: Path = Path("./data")
    max_upload_mb: int = 500
    cors_origins: str = "http://localhost:5173"

    # auth
    secret_key: str = ""  # signs session cookies; set in .env for real deployments
    session_hours: int = 72
    cookie_secure: bool = False  # set true when served over HTTPS
    allow_registration: bool = True
    max_failed_logins: int = 8
    lockout_minutes: int = 15

    # worker
    jadx_bin: str = "jadx"
    apktool_bin: str = "apktool"
    ilspy_bin: str = "ilspycmd"
    apk_signer_jar: str = "/opt/apksigner/uber-apk-signer.jar"
    keytool_bin: str = "keytool"
    ghidra_headless: str = "analyzeHeadless"
    ghidra_func_timeout_s: int = 60
    ghidra_max_functions: int = 20000
    ghidra_analysis_timeout_s: int = 1500
    tool_timeout_s: int = 1800
    worker_poll_s: float = 2.0
    worker_kinds: str = ""  # comma list; empty = analysis + builds (the decompiler worker)
    dotnet_bin: str = "dotnet"
    nuget_offline_dir: str = "/opt/nuget-offline"  # packages pre-fetched at image build (no internet at run time)

    # AI reconstruction
    recon_max_files: int = 60
    recon_plan_chars: int = 150_000
    recon_file_chars: int = 150_000
    recon_parallel: int = 3

    # AI: provider "auto" uses Claude when ANTHROPIC_API_KEY is set, otherwise Gemini when GEMINI_API_KEY is set
    ai_provider: str = "auto"
    anthropic_model: str = "claude-opus-5-5"
    gemini_model: str = "gemini-4-hydrogen"
    # Faster model for interactive explanations (the user is waiting); falls back to gemini_model when busy.
    gemini_fast_model: str = "gemini-3.1-flash-lite"
    gemini_max_output_tokens: int = 65536
    gemini_parallel: int = 1
    ai_max_input_chars: int = 400_000


@lru_cache
def get_settings() -> Settings:
    return Settings()
