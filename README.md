# RE Studio — AI Reverse Engineering & Code Reconstruction Platform

Upload an APK (or EXE), decompile it with real tools in an isolated worker, browse/search/edit the
decompiled code in a three-panel workspace, get Claude explanations, and export your work.

Architecture and database schema: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What works today

| Module | Status |
|---|---|
| Upload: type/size validation, ownership attestation, MD5/SHA-1/SHA-256, APK/PE detection, architecture, .NET vs native | Done |
| APK decompilation: JADX (Java) + Apktool (smali, resources, manifest) in a sandboxed worker, live progress | Done |
| Verified facts: package, version, SDK levels, permissions, components (parsed from Apktool output, no AI) | Done |
| Workspace: file explorer, Monaco editor, search across all files (text/regex), save edits (originals kept separately), compare/revert | Done |
| AI explanations (Claude): whole app, folder, file (every class/method), selected lines; observations vs inferences | Done (needs an AI key) |
| Export: original upload, untouched extracted files, workspace with edits, modified files only (ZIP) | Done |
| .NET EXE/DLL decompilation: ILSpy → C# project, assembly name/framework/references as verified facts | Done |
| Native EXE: sections and imported DLLs/functions parsed from the PE header (verified facts) | Done |
| Native EXE decompilation: Ghidra 12.2 headless → one pseudo-C file per function, function index (callers/callees), defined strings, compiler/processor/entry points as facts | Done |
| User accounts: register/sign in, argon2 passwords, HttpOnly session cookie, lockout after failed logins, change password, sign out everywhere; each user sees only their own projects. First account = admin | Done |
| Library & framework detection (Android packages/native libs, .NET references, imported DLLs), app's own packages | Done |
| AI reconstruction: pick a target language (Python, Java, Kotlin, C#, TypeScript, JavaScript, Go, Rust, C++, C, Swift, Dart, PHP) + optional preferences → Claude plans a project, then writes each file from the mapped decompiled code (library code left out) → editable "Reconstructed project (AI)" tree, notes file, ZIP export. Runs in a separate `ai-worker`; progress, cancel | Done (needs an AI key) |
| Rebuild APK: Apktool output + your smali/resource edits → `apktool b` → zipalign + sign (per-project debug key, uber-apk-signer) → download from the Builds tab. JADX Java edits are listed as not included | Done |
| Rebuild .NET EXE/DLL: ILSpy C# project + your edits → offline `dotnet build` (old frameworks retargeted to net48/net8.0, Windows app host included) → ZIP | Done |
| Rebuild native EXE | Not possible: Ghidra pseudo-C doesn't compile. Use AI reconstruction to get a buildable project |
| Analysis report (HTML/Markdown) from verified facts: file, tools, extracted files, manifest/assembly/PE, libraries, security-relevant observations, your edits, builds, reconstructions; the AI overview only in its own labelled section | Done |
| Full package export: report + decompiled code with edits + reconstructed project + latest builds in one ZIP | Done |

## Run

Requires Docker Desktop and Node 20+.

Create `.env` next to `docker-compose.yml`:

```
SECRET_KEY=<long random string, e.g. output of: python -c "import secrets;print(secrets.token_urlsafe(48))">
ANTHROPIC_API_KEY=sk-ant-...      # AI explanations + reconstruction with Claude (preferred)
GEMINI_API_KEY=...                # used automatically when ANTHROPIC_API_KEY is empty
# GEMINI_MODEL=gemini-4-hydrogen  # optional; AI_PROVIDER=claude|gemini forces one
```

**AI provider:** with `ANTHROPIC_API_KEY` set, Claude is used. If it is empty and `GEMINI_API_KEY` is set, Gemini is used instead (one call at a time, retries on free-tier rate limits). With neither, AI features show a clear "no AI key configured" message. Note: Google's free Gemini tier may use submitted content to improve its products; use a paid key for real client software.

Without `SECRET_KEY` a random one is used and everyone is signed out whenever the API restarts.
The first account you register becomes the admin.

```powershell
docker compose up -d --build            # postgres + api (:8000) + isolated worker + ai-worker
npm --prefix frontend install
npm --prefix frontend run dev           # http://localhost:5173
```

## Tests

```powershell
# build the tiny fixture APK from smali sources (once)
docker run --rm -v "${PWD}\backend\tests\fixtures:/fx" --entrypoint sh reverse-worker -c "cp -r /fx/hello /tmp/h && apktool b /tmp/h -o /fx/hello.apk"
# build the .NET fixtures Hello.dll (managed) and Hello.exe (native apphost) (once)
docker run --rm -v "${PWD}\backend\tests\fixtures:/fx" mcr.microsoft.com/dotnet/sdk:8.0 sh -c "cp -r /fx/dotnet_hello /tmp/h && cd /tmp/h && dotnet build -c Release -r win-x64 --self-contained false -o /tmp/out && cp /tmp/out/Hello.exe /tmp/out/Hello.dll /fx/"
# unit + end-to-end (real JADX, Apktool, ILSpy, Ghidra, PostgreSQL). Uses a separate "re_test" database.
# Stop the background worker first so it doesn't pick up the tests' jobs: docker compose stop worker
docker compose run --rm -v "${PWD}\backend\tests:/srv/tests" -e TEST_APK=/srv/tests/fixtures/hello.apk worker python -m pytest -q -p no:cacheprovider tests
```

## Safety

* Uploaded binaries are never executed; only static analysers read them, inside the `worker`
  container (no internet, read-only root, dropped capabilities, memory/CPU/PID limits, tool timeouts).
* Decompiled code is always labelled as an approximation, never as the original source.
* Only analyse software you own or are authorised to inspect; uploads require confirming this.
