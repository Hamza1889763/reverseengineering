# AI Reverse Engineering & Code Reconstruction Platform — Architecture

## 1. Goals and ground rules

| Rule | How the design enforces it |
|---|---|
| Never execute uploaded binaries on the main server | The API process only stores bytes and parses headers. Decompilers run in a separate **worker** container that has no internet access (`internal` Docker network) and only *parses* files (JADX/Apktool/Ghidra/ILSpy are static analysers). Nothing ever `exec`s the uploaded file. |
| Never claim exact source recovery | Every decompiled file is tagged `fidelity = "decompiled"`; AI output is tagged `"ai_reconstruction"`. The UI shows a banner on every decompiled file. |
| Keep original files separate | Storage layout below: `upload/` and `extracted/` are written once by the worker and never modified; edits go to `modified/` plus the `file_edits` table. |
| Verified vs AI findings | `facts` (deterministic, produced by our code from tool output, e.g. manifest permissions) are stored separately from `explanations` (Claude output). Claude is asked to split its answer into `observations` (must cite line numbers) and `inferences` (assumptions). |
| Authorised use only | Upload requires an explicit attestation checkbox; it is stored on the project (`ownership_attested_at`). |
| No fake features | Modules not yet implemented return HTTP 501 and are shown as "Not available yet" in the UI. |

## 2. Components

```
 ┌──────────────┐  HTTP/JSON   ┌───────────────────┐        ┌──────────────┐
 │ React + TS   │ ───────────▶ │ FastAPI (api)     │ ─────▶ │ PostgreSQL   │
 │ Tailwind     │ ◀─────────── │ upload, browse,   │ ◀───── │              │
 │ Monaco       │              │ edit, AI, export  │        └──────▲───────┘
 └──────────────┘              └────────┬──────────┘               │ job queue
                                        │ shared volume             │ (SKIP LOCKED)
                                        ▼                           │
                               ┌───────────────────┐                │
                               │ worker container  │ ───────────────┘
                               │ Java, JADX,       │
                               │ Apktool (Ghidra,  │  network: internal only
                               │ ILSpy: phase 2)   │  CPU/mem limits, timeouts
                               └───────────────────┘
```

* **Job queue**: the `analysis_jobs` table. Workers claim jobs with
  `SELECT … FOR UPDATE SKIP LOCKED`, so no Redis is needed and jobs survive restarts.
* **Progress**: workers update `progress`/`stage` columns; the UI polls `/api/projects/{id}`.
* **AI**: Claude API (`claude-opus-5-5`) called from the API process only; the worker never talks to the internet.

## 3. Storage layout (`STORAGE_ROOT`)

```
projects/<project_id>/
  upload/<sha256>.<ext>          original upload (read-only after write)
  extracted/jadx/                JADX output (Java sources + resources)
  extracted/apktool/             Apktool output (smali, decoded XML, res)
  modified/<origin>/<path>       user-edited copies only (overlay)
  exports/                       generated ZIPs
```

## 4. Database schema

See `backend/app/models.py` (SQLAlchemy, source of truth) and `docs/schema.sql`.

* **users** — email (unique, lower-case), name, argon2id password hash, role, `token_version` (bumped to revoke all sessions), failed-login counter and lockout time.
* **projects** — one per upload, `owner_id` → users; every project route checks ownership (404 otherwise): hashes, detected format, architecture, status, metadata (JSONB: manifest facts, PE header facts).
* **analysis_jobs** — queued/running/succeeded/failed work items with progress, stage, error and log.
* **tool_runs** — each external tool invocation: command, version, exit code, duration, stdout/stderr tail.
* **source_files** — every extracted file: origin tool, relative path, size, sha256, language, text/binary.
* **file_edits** — append-only edit history; latest row = current modified content.
* **explanations** — cached Claude explanations per (project, scope, target, content hash).
* **reconstructions** *(phase 3)* — target language, status, output location, unsupported-feature list.
* **exports** *(phase 4)* — export kind and ZIP path.
* **reconstructions** — one row per AI reconstruction: job, target language, user preferences, status (queued/running/succeeded/partial/failed/cancelling/cancelled), plan JSON (overview, stack, files with their source mappings, build instructions, assumptions, parts not reconstructed), files total/done/failed, model, error.
* **builds** — one row per rebuild (kind `apk` or `dotnet`): job, status, edits included (count) / excluded (paths of non-rebuildable edits, e.g. JADX Java), artifact name/size/sha256, signer certificate fingerprint, error. Artifacts live in `projects/<id>/builds/<build id>/`; the per-project debug keystore in `projects/<id>/signing/` (its password is redacted from tool-run logs). Build jobs share the `analysis_jobs` queue (kind `apk_rebuild`) but never change the project's status.

## 5. Phases

0. **Done since**: .NET via ILSpy, native PE via Ghidra headless (`backend/app/worker/ghidra_scripts/DecompileAll.java`, JDK 25 alongside JDK 21), PE import-table facts, user accounts with per-user project isolation.
1. **Done in the first iteration**: upload + validation + hashing + format/arch detection, worker queue, JADX + Apktool pipeline, file tree, search, Monaco editor with save (overlay), Claude explanations for project/file/selection, ZIP export of original/modified sources.
2. PE pipeline: ILSpy (`ilspycmd`) for .NET, Ghidra headless for native.
3. **Done**: AI reconstruction into a target language (`app/worker/reconstruct.py`, run by the `ai-worker` service with `WORKER_KINDS=reconstruct`). Plan call → one call per file → `projects/<id>/reconstructed/` indexed as origin `reconstructed` (fidelity `generated`), kept across re-analysis. Library detection (`app/services/libraries.py`) keeps library code out of the prompts.
4. **Done**: rebuild APK (Apktool `b` + uber-apk-signer) and .NET (offline `dotnet build`; NuGet reference packs pre-fetched into `/opt/nuget-offline` at image build by `docker/nuget-prefetch.sh`). Analysis report (`app/services/report.py`, `/api/projects/{id}/report?format=html|md`) and full package export (`/export/package`). Native EXE cannot be rebuilt from pseudo-C.
