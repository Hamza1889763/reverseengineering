import Editor, { type OnMount } from "@monaco-editor/react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { api, fmtBytes, type Explanation, type FileContent, type FileEntry, type Project, type SearchResult } from "../api";
import BuildsPanel from "../components/BuildsPanel";
import ExplanationPanel from "../components/ExplanationPanel";
import FileTree, { ORIGIN_LABEL } from "../components/FileTree";
import PeFacts, { Facts } from "../components/PeFacts";
import ReconstructPanel from "../components/ReconstructPanel";
import UserMenu from "../components/UserMenu";
import { Btn, Disclosure, Eyebrow, Icon, Menu, Notice, Segmented, Spinner, StatusBadge, TypeTile, appType, fieldCls } from "../components/ui";

type Editor = Parameters<OnMount>[0];
type RightTab = "overview" | "ai" | "reconstruct" | "builds";

export default function Workspace() {
  const { id = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [leftTab, setLeftTab] = useState<"files" | "search">("files");
  const [rightTab, setRightTab] = useState<RightTab>("overview");
  const [buildNonce, setBuildNonce] = useState(0);
  const [current, setCurrent] = useState<FileContent | null>(null);
  const [draft, setDraft] = useState<string>("");
  const [viewOriginal, setViewOriginal] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [overview, setOverview] = useState<Explanation | null>(null);
  const [q, setQ] = useState("");
  const [regex, setRegex] = useState(false);
  const [results, setResults] = useState<SearchResult | null>(null);
  const editorRef = useRef<Editor | null>(null);
  const pendingJump = useRef<number | null>(null);

  const reloadTree = useCallback(() => api.tree(id).then(setFiles), [id]);
  useEffect(() => {
    api.getProject(id).then(setProject).catch((e) => setError(e.message));
    reloadTree().catch((e) => setError(e.message));
  }, [id, reloadTree]);

  const canRebuild = project?.app_type === "android_apk" || project?.app_type === "dotnet_pe";
  const ready = project?.status === "ready";
  const dirty = current?.content != null && !viewOriginal && draft !== current.content;
  const hasRecon = files.some((f) => f.origin === "reconstructed");
  const editedCount = files.filter((f) => f.is_modified).length;

  async function open(f: { id: string }, line?: number) {
    if (dirty && !confirm("You have unsaved changes. Discard them?")) return;
    setError(null);
    try {
      const c = await api.file(id, f.id);
      setCurrent(c);
      setDraft(c.content ?? "");
      setViewOriginal(false);
      pendingJump.current = line ?? null;
      if (line && editorRef.current) setTimeout(() => jump(line), 50);
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function toggleOriginal() {
    if (!current) return;
    const next = !viewOriginal;
    const c = await api.file(id, current.id, next ? "original" : "current");
    setViewOriginal(next);
    setDraft(c.content ?? "");
    if (!next) setCurrent(c);
  }

  async function save() {
    if (!current || !dirty) return;
    setBusy("Saving…");
    try {
      await api.save(id, current.id, draft);
      setCurrent({ ...current, content: draft, is_modified: true, showing_modified: true });
      setFiles((fs) => fs.map((f) => (f.id === current.id ? { ...f, is_modified: true } : f)));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  async function revert() {
    if (!current || !confirm("Undo all your changes to this file and go back to the original?")) return;
    await api.revert(id, current.id);
    setFiles((fs) => fs.map((f) => (f.id === current.id ? { ...f, is_modified: false } : f)));
    const c = await api.file(id, current.id);
    setCurrent(c);
    setDraft(c.content ?? "");
  }

  function jump(line: number) {
    const ed = editorRef.current;
    if (!ed || line < 1) return;
    ed.revealLineInCenter(line);
    ed.setSelection({ startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: 1000 });
    ed.focus();
  }

  async function explain(body: Record<string, unknown>, label: string, target: "ai" | "overview" = "ai") {
    setError(null);
    setRightTab(target);
    setBusy(`AI is reading ${label}…`);
    try {
      const e = await api.explain(id, body);
      target === "overview" ? setOverview(e) : setExplanation(e);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  function explainSelection() {
    const sel = editorRef.current?.getSelection();
    if (!current || !sel || sel.isEmpty()) return setError("First select a few lines in the code, then click Explain selection.");
    if (dirty) return setError("Save your changes first so the explanation matches what you see.");
    explain({ scope: "selection", file_id: current.id, start_line: sel.startLineNumber, end_line: sel.endLineNumber },
      `lines ${sel.startLineNumber}–${sel.endLineNumber}`);
  }

  async function runSearch(e?: React.FormEvent) {
    e?.preventDefault();
    if (q.trim().length < 2) return setError("Type at least 2 characters to search.");
    setBusy("Searching…");
    try { setResults(await api.search(id, q, regex)); } catch (err: any) { setError(err.message); } finally { setBusy(null); }
  }

  // seconds elapsed while something is running, shown in the progress toast
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    setElapsed(0);
    if (!busy) return;
    const start = Date.now();
    const t = setInterval(() => setElapsed(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(t);
  }, [busy]);

  // Ctrl+S saves
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save(); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  });
  // warn before leaving with unsaved changes
  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);

  const t = appType(project?.app_type ?? "");
  const tabs: { key: RightTab; label: string; icon: string }[] = [
    { key: "overview", label: "Overview", icon: "info" },
    { key: "ai", label: "Explain", icon: "sparkles" },
    { key: "reconstruct", label: "New language", icon: "code" },
    ...(canRebuild ? [{ key: "builds" as const, label: "Build", icon: "hammer" }] : []),
  ];

  return (
    <div className="flex h-full flex-col bg-white max-lg:overflow-y-auto">
      {/* ------------------------------------------------ header */}
      <header className="relative z-20 flex h-[60px] shrink-0 items-center gap-3 border-b border-zinc-900/[0.07] bg-white px-3 sm:px-4">
        <Link to="/" className="grid h-9 w-9 shrink-0 place-items-center rounded-[10px] text-zinc-500 transition hover:bg-zinc-900/[0.05] hover:text-ink" title="Back to projects">
          <Icon name="arrowLeft" className="h-[18px] w-[18px]" />
        </Link>
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <span className="hidden sm:block"><TypeTile type={project?.app_type ?? ""} size="sm" /></span>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Link to="/" className="hidden text-[13px] font-medium text-zinc-400 transition hover:text-ink xl:inline">Projects</Link>
              <span className="hidden text-zinc-300 xl:inline">/</span>
              <h1 className="truncate text-[14.5px] font-semibold tracking-[-0.01em] text-ink">{project?.name ?? "…"}</h1>
              {project && <StatusBadge p={project} />}
            </div>
            <div className="truncate text-[12px] text-zinc-500">
              {t.label}{project && <> · {fmtBytes(project.file_size)} · {files.length.toLocaleString()} files</>}
              {editedCount > 0 && <> · <span className="font-medium text-amber-600">{editedCount} edited</span></>}
            </div>
          </div>
        </div>

        <div className="ml-auto flex shrink-0 items-center gap-2">
          <Menu
            disabled={!ready}
            trigger={(o) => (
              <Btn variant="secondary" icon="download" disabled={!ready}>
                <span className="hidden sm:inline">Export</span>
                <Icon name="chevronDown" className={`h-3.5 w-3.5 text-zinc-400 transition ${o ? "rotate-180" : ""}`} />
              </Btn>
            )}
            header={<Eyebrow className="px-2.5 pb-1.5 pt-2">Download</Eyebrow>}
            items={[
              { label: "Everything", hint: "Report, edited code, rebuilt project and builds", icon: "package", href: api.exportUrl(id, "package") },
              { label: "Analysis report", hint: "Opens in a new tab", icon: "report", href: api.reportUrl(id, "html"), target: "_blank" },
              "divider",
              { label: "Code with my edits", hint: "Full decompiled project with your changes", icon: "code", href: api.exportUrl(id, "workspace") },
              { label: "Only the files I edited", icon: "file", href: api.exportUrl(id, "modified"), disabled: editedCount === 0 },
              { label: "Rebuilt project (AI)", icon: "sparkles", href: api.exportUrl(id, "reconstructed"), disabled: !hasRecon },
              "divider",
              { label: "Original decompiled code", hint: "Exactly as extracted, without edits", icon: "layers", href: api.exportUrl(id, "extracted") },
              { label: "Original uploaded file", icon: "upload", href: api.exportUrl(id, "upload") },
            ]}
          />
          {canRebuild && (
            <span className="hidden md:contents">
              <Btn variant="secondary" icon="hammer" disabled={!ready}
                onClick={() => { setRightTab("builds"); setBuildNonce((n) => n + 1); }}>
                Build {project?.app_type === "android_apk" ? "APK" : ""}
              </Btn>
            </span>
          )}
          <span className="hidden sm:contents">
            <Btn variant="ai" icon="sparkles" disabled={!ready} onClick={() => setRightTab("reconstruct")}>
              Rebuild in new language
            </Btn>
          </span>
          <div className="mx-1 hidden h-6 w-px bg-zinc-200 sm:block" />
          <UserMenu />
        </div>
      </header>

      <div className="grid grid-cols-1 max-lg:flex-none lg:min-h-0 lg:flex-1 lg:overflow-hidden lg:grid-cols-[230px_minmax(0,1fr)_330px] xl:grid-cols-[270px_minmax(0,1fr)_380px] 2xl:grid-cols-[290px_minmax(0,1fr)_420px]">
        {/* ------------------------------------------------ left: files / search */}
        <aside className="flex min-h-0 flex-col border-r border-zinc-900/[0.07] bg-[#fafafb] max-lg:max-h-80">
          <div className="p-3 pb-2">
            <Segmented value={leftTab} onChange={setLeftTab}
              options={[{ value: "files", label: "Files", icon: "folder" }, { value: "search", label: "Search", icon: "search" }]} />
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            {leftTab === "files" ? (
              files.length ? (
                <FileTree files={files} selectedId={current?.id ?? null} onOpen={(f) => open(f)}
                  onExplainFolder={(folder) => explain({ scope: "folder", folder }, `the folder ${folder.split(":")[1] || ORIGIN_LABEL[folder.split(":")[0]]}`)} />
              ) : (
                <div className="flex flex-col items-center gap-3 p-8 text-center text-[13px] text-zinc-400">{!ready && <Spinner />}{ready ? "No files." : "Files appear when analysis finishes."}</div>
              )
            ) : (
              <div className="space-y-3 px-3 pb-3">
                <form onSubmit={runSearch} className="space-y-2">
                  <div className="relative">
                    <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                    <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search in all files…" autoFocus
                      className={`${fieldCls} h-10 py-0 pl-9 text-[13.5px]`} />
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="flex cursor-pointer items-center gap-1.5 text-[12px] text-zinc-500">
                      <input type="checkbox" checked={regex} onChange={(e) => setRegex(e.target.checked)} className="accent-brand-600" />
                      Pattern search (regex)
                    </label>
                    <Btn size="sm" variant="primary" type="submit">Search</Btn>
                  </div>
                </form>
                {results && (
                  <div className="px-0.5 text-[12px] font-medium text-zinc-500">
                    Found in {results.results.length} file{results.results.length === 1 ? "" : "s"}{results.truncated && " (showing the first results)"}
                  </div>
                )}
                {results?.results.map((r) => (
                  <div key={r.id} className="overflow-hidden rounded-xl border border-zinc-200/80 bg-white shadow-soft">
                    <button onClick={() => open(r, r.matches[0]?.line)} title={r.path}
                      className="block w-full truncate border-b border-zinc-100 px-3 py-2 text-left text-[12.5px] font-semibold text-ink hover:bg-zinc-50">
                      {r.path.split("/").pop()} <span className="font-normal text-zinc-400">· {ORIGIN_LABEL[r.origin] ?? r.origin}</span>
                    </button>
                    {r.matches.slice(0, 5).map((mm) => (
                      <button key={mm.line} onClick={() => open(r, mm.line)}
                        className="flex w-full gap-2 px-3 py-1 text-left font-mono text-[11.5px] text-zinc-600 transition hover:bg-brand-50 hover:text-ink">
                        <span className="w-8 shrink-0 text-right text-zinc-400">{mm.line}</span>
                        <span className="truncate">{mm.text}</span>
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>

        {/* ------------------------------------------------ centre: editor */}
        <section className="flex min-h-[55vh] min-w-0 flex-col overflow-hidden">
          {current ? (
            <>
              <div className="flex flex-wrap items-center gap-2 border-b border-zinc-900/[0.07] bg-white px-3 py-2">
                <div className="flex min-w-0 items-center gap-2 rounded-lg bg-zinc-900/[0.04] py-1 pl-2 pr-2.5 text-[13px]" title={current.path}>
                  <Icon name="file" className="h-3.5 w-3.5 text-zinc-400" />
                  <span className="hidden shrink-0 text-zinc-400 2xl:inline">{ORIGIN_LABEL[current.origin] ?? current.origin}</span>
                  <Icon name="chevronRight" className="hidden h-3 w-3 text-zinc-300 2xl:block" />
                  <span className="truncate font-medium text-ink">{current.path.split("/").pop()}</span>
                  {dirty && <span className="h-2 w-2 shrink-0 rounded-full bg-amber-500" title="Unsaved changes" />}
                  {current.is_modified && !dirty && (
                    <span className="shrink-0 rounded-md bg-amber-100 px-1.5 text-[10.5px] font-semibold text-amber-700">edited</span>
                  )}
                </div>
                <div className="ml-auto flex flex-wrap items-center gap-1.5">
                  {current.is_modified && (
                    <Btn size="sm" variant="ghost" icon="compare" onClick={toggleOriginal}>
                      {viewOriginal ? "Back to my version" : "Compare with original"}
                    </Btn>
                  )}
                  {current.is_modified && !viewOriginal && (
                    <Btn size="sm" variant="ghost" icon="undo" onClick={revert}>Undo my changes</Btn>
                  )}
                  <Btn size="sm" variant="secondary" onClick={explainSelection} disabled={!current.content} title="Select lines in the code first">Explain selection</Btn>
                  <Btn size="sm" variant="ai" icon="sparkles" disabled={!current.content}
                    onClick={() => explain({ scope: "file", file_id: current.id }, current.path.split("/").pop() ?? "this file")}>
                    Explain file
                  </Btn>
                  <Btn size="sm" variant="primary" icon="save" onClick={save} disabled={!dirty} title="Save (Ctrl+S)">Save</Btn>
                </div>
              </div>
              <FileBanner current={current} viewOriginal={viewOriginal} />
              {current.content == null ? (
                <div className="grid flex-1 place-items-center p-6 text-center text-[13.5px] text-zinc-500">{current.note}</div>
              ) : (
                <div className="min-h-0 flex-1">
                  <Editor
                    theme="light"
                    path={`${current.origin}/${current.path}${viewOriginal ? "#orig" : ""}`}
                    language={current.language ?? "plaintext"}
                    value={draft}
                    onChange={(v) => !viewOriginal && setDraft(v ?? "")}
                    options={{
                      readOnly: viewOriginal, minimap: { enabled: false }, fontSize: 13, lineHeight: 20,
                      scrollBeyondLastLine: false, padding: { top: 12 }, renderLineHighlight: "all", lineNumbersMinChars: 4, guides: { indentation: false },
                      fontFamily: "'JetBrains Mono', 'Cascadia Code', Consolas, monospace", smoothScrolling: true,
                    }}
                    onMount={(ed) => {
                      editorRef.current = ed;
                      if (pendingJump.current) { jump(pendingJump.current); pendingJump.current = null; }
                    }}
                  />
                </div>
              )}
            </>
          ) : (
            <GettingStarted
              ready={ready}
              onOverview={() => { setRightTab("overview"); explain({ scope: "project" }, "the whole app", "overview"); }}
              onSearch={() => setLeftTab("search")}
            />
          )}
        </section>

        {/* ------------------------------------------------ right: overview / AI / rebuild */}
        <aside className="flex min-h-0 flex-col border-l border-zinc-900/[0.07] bg-white">
          <div className="shrink-0 border-b border-zinc-900/[0.07] p-3">
            <Segmented value={rightTab} onChange={setRightTab}
              options={tabs.map((tb) => ({ value: tb.key, label: tb.label }))} />
          </div>
          <div key={rightTab} className="min-h-0 flex-1 animate-fade-in overflow-auto p-5">
            {rightTab === "builds" ? (
              <BuildsPanel pid={id} appType={project?.app_type ?? ""} canBuild={ready} nonce={buildNonce} />
            ) : rightTab === "reconstruct" ? (
              <ReconstructPanel pid={id} canStart={ready} onFinished={reloadTree} />
            ) : rightTab === "overview" ? (
              project && <Overview project={project} overview={overview}
                onExplain={() => explain({ scope: "project" }, "the whole app", "overview")} busy={!!busy} />
            ) : explanation ? (
              <ExplanationPanel e={explanation} onJump={(l) => (current ? jump(l) : undefined)} />
            ) : (
              <EmptyAI />
            )}
          </div>
        </aside>
      </div>

      {/* ------------------------------------------------ toasts */}
      {(error || busy) && (
        <div className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center px-4">
          <div className={`animate-fade-up pointer-events-auto flex max-w-xl items-start gap-3 rounded-2xl px-4 py-3 text-[13.5px] shadow-pop ${
            error ? "bg-white text-zinc-800" : "bg-ink text-white"}`}>
            {error
              ? <span className="mt-px grid h-5 w-5 shrink-0 place-items-center rounded-full bg-red-50 text-red-600"><Icon name="alert" className="h-3.5 w-3.5" /></span>
              : <span className="relative mt-px h-5 w-5 shrink-0 animate-spin rounded-full bg-[conic-gradient(from_0deg,transparent_10%,#a78bfa)] [mask:radial-gradient(farthest-side,transparent_calc(100%-2.5px),#000_0)]" />}
            <span className="whitespace-pre-wrap break-words leading-relaxed">
              {error ?? busy}
              {!error && elapsed >= 2 && <span className="ml-2 tabular-nums text-white/45">{elapsed}s</span>}
            </span>
            {error && (
              <button onClick={() => setError(null)} className="-mr-1 rounded-md p-0.5 text-zinc-400 transition hover:bg-zinc-100 hover:text-ink" aria-label="Dismiss">
                <Icon name="x" className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- pieces */

function FileBanner({ current, viewOriginal }: { current: FileContent; viewOriginal: boolean }) {
  let msg: ReactNode = null;
  let tone = "bg-amber-50/70 text-amber-800";
  let icon = "info";
  if (viewOriginal) {
    msg = "Viewing the original version · read-only";
    tone = "bg-sky-50/80 text-sky-800";
    icon = "layers";
  } else if (current.origin === "reconstructed") {
    msg = "Written by AI as a new version of the app. Review and test it before relying on it.";
    tone = "bg-brand-50/70 text-brand-800";
    icon = "sparkles";
  } else if (current.fidelity === "decompiled" && current.origin === "ghidra") {
    msg = "Best-effort view of machine code. Names and types are guesses, and it won't compile as-is.";
  } else if (current.fidelity === "decompiled") {
    msg = "Recovered from the app: close to the original, not identical. Names may differ.";
  }
  if (!msg) return null;
  return (
    <div className={`flex items-center gap-2 border-b border-zinc-900/[0.05] px-4 py-1.5 text-[12px] ${tone}`}>
      <Icon name={icon} className="h-3.5 w-3.5 opacity-80" /> {msg}
    </div>
  );
}

function GettingStarted({ ready, onOverview, onSearch }: { ready: boolean; onOverview: () => void; onSearch: () => void }) {
  const steps = [
    { icon: "folder", title: "Open a file", text: "Pick any file in the list on the left." },
    { icon: "sparkles", title: "Understand it", text: "Explain a file, or select lines first." },
    { icon: "save", title: "Change it", text: "Edit and save. The original is always kept." },
    { icon: "hammer", title: "Rebuild it", text: "Build a new app, or port it with AI." },
  ];
  return (
    <div className="relative flex flex-1 items-center justify-center overflow-auto bg-[#fcfcfd] p-8">
      <div className="pointer-events-none absolute inset-0 bg-dots [mask-image:radial-gradient(ellipse_60%_50%_at_50%_45%,#000_10%,transparent_75%)]" />
      <div className="relative w-full max-w-[560px] animate-fade-up text-center">
        <div className="relative mx-auto mb-6 grid h-16 w-16 place-items-center">
          <div className="absolute inset-0 rounded-[22px] bg-ai opacity-25 blur-xl" />
          <div className="relative grid h-16 w-16 place-items-center rounded-[20px] border border-zinc-200/80 bg-white text-brand-600 shadow-lift">
            {ready ? <Icon name="code" className="h-7 w-7" stroke={1.6} /> : <Spinner className="h-6 w-6" />}
          </div>
        </div>
        <h2 className="font-display text-[26px] font-semibold tracking-[-0.03em] text-ink">
          {ready ? "Your app is ready to explore" : "Analysing your app…"}
        </h2>
        <p className="mt-2 text-[15px] text-zinc-500">
          {ready ? "Everything was decompiled. Here’s the fastest way in." : "This usually takes under a minute. Files appear on the left as soon as it’s done."}
        </p>

        <ol className="mt-8 grid gap-3 text-left sm:grid-cols-2">
          {steps.map((s, i) => (
            <li key={s.title} style={{ animationDelay: `${80 + i * 60}ms` }}
              className="group flex animate-fade-up items-start gap-3.5 rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-soft transition hover:shadow-lift">
              <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-zinc-900/[0.04] text-zinc-600 transition group-hover:bg-brand-50 group-hover:text-brand-600">
                <Icon name={s.icon} className="h-[18px] w-[18px]" />
              </div>
              <div>
                <div className="text-[13.5px] font-semibold text-ink"><span className="mr-1.5 font-mono text-[11px] text-zinc-400">0{i + 1}</span>{s.title}</div>
                <div className="mt-0.5 text-[13px] leading-snug text-zinc-500">{s.text}</div>
              </div>
            </li>
          ))}
        </ol>

        <div className="mt-8 flex flex-wrap justify-center gap-2.5">
          <Btn variant="ai" size="lg" icon="sparkles" onClick={onOverview} disabled={!ready}>Explain the whole app</Btn>
          <Btn variant="secondary" size="lg" icon="search" onClick={onSearch} disabled={!ready}>Search the code</Btn>
        </div>
        <p className="mt-6 text-[12px] text-zinc-400">
          Tip: press <kbd className="rounded-md border border-zinc-200 bg-white px-1.5 py-0.5 font-mono text-[11px] text-zinc-600 shadow-soft">Ctrl</kbd>{" "}
          <kbd className="rounded-md border border-zinc-200 bg-white px-1.5 py-0.5 font-mono text-[11px] text-zinc-600 shadow-soft">S</kbd> to save your changes.
        </p>
      </div>
    </div>
  );
}

function EmptyAI() {
  return (
    <div className="flex flex-col items-center px-2 py-10 text-center">
      <div className="relative mb-5 grid h-14 w-14 place-items-center">
        <div className="absolute inset-0 rounded-full bg-ai opacity-30 blur-lg" />
        <div className="relative grid h-14 w-14 place-items-center rounded-full bg-ai text-white shadow-glow">
          <Icon name="sparkles" className="h-6 w-6" />
        </div>
      </div>
      <div className="font-display text-[17px] font-semibold tracking-[-0.02em] text-ink">Ask AI about any code</div>
      <p className="mt-1.5 max-w-[260px] text-[13.5px] leading-relaxed text-zinc-500">
        Open a file and press <b className="font-semibold text-ink">Explain file</b>, or select a few lines and press <b className="font-semibold text-ink">Explain selection</b>.
      </p>
      <div className="mt-6 w-full space-y-2 text-left">
        {[
          ["check", "Facts are kept separate from guesses"],
          ["code", "Click a line number to jump to it"],
          ["folder", "Hover a folder to explain it too"],
        ].map(([icon, text]) => (
          <div key={text} className="flex items-center gap-2.5 rounded-xl border border-zinc-200/70 bg-zinc-50/60 px-3 py-2 text-[12.5px] text-zinc-600">
            <Icon name={icon} className="h-3.5 w-3.5 text-brand-500" />{text}
          </div>
        ))}
      </div>
    </div>
  );
}

function Overview({ project, overview, onExplain, busy }: {
  project: Project; overview: Explanation | null; onExplain: () => void; busy: boolean;
}) {
  const m = project.facts?.manifest;
  const libs: any[] = project.facts?.libraries ?? [];
  const pkgs: any[] = project.facts?.app_packages ?? [];
  const comps = Object.entries((m?.components ?? {}) as Record<string, any[]>).filter(([, v]) => v.length);
  return (
    <div className="space-y-6">
      {/* AI summary */}
      <section className="relative overflow-hidden rounded-2xl border border-brand-100 bg-gradient-to-br from-brand-50 via-white to-fuchsia-50/40 p-4">
        <div className="pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full bg-brand-300/30 blur-2xl" />
        <div className="relative flex items-start gap-3">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-ai text-white shadow-glow"><Icon name="sparkles" className="h-[18px] w-[18px]" /></div>
          <div className="min-w-0 flex-1">
            <div className="text-[14px] font-semibold text-ink">What does this app do?</div>
            <p className="mt-0.5 text-[13px] leading-snug text-zinc-600">A plain-English summary of the whole app, written by AI.</p>
          </div>
        </div>
        <Btn variant={overview ? "secondary" : "ai"} icon={overview ? "refresh" : "sparkles"} className="relative mt-4 w-full" onClick={onExplain} disabled={busy}>
          {overview ? "Explain again" : "Explain this app"}
        </Btn>
      </section>
      {overview && <ExplanationPanel e={overview} />}

      {/* verified facts */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <Eyebrow>About this app</Eyebrow>
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/15">
            <Icon name="check" className="h-3 w-3" stroke={2.5} /> Verified
          </span>
        </div>
        <div className="rounded-2xl border border-zinc-200/80 bg-white px-4 py-1 shadow-soft">
          <Facts rows={[
            ["Type", `${appType(project.app_type).label} · ${project.architecture}`],
            ["Package", m?.package && <span className="font-mono text-[12.5px]">{m.package}</span>],
            ["Version", m?.versionName && `${m.versionName} (build ${m.versionCode})`],
            ["Android", m?.minSdkVersion && `API ${m.minSdkVersion}+ · targets ${m.targetSdkVersion}`],
            ["Size", fmtBytes(project.file_size)],
            ["SHA-256", <span className="font-mono text-[12px] text-zinc-600" title={project.sha256}>{project.sha256.slice(0, 20)}…</span>],
          ]} />
        </div>
        {project.file_format === "pe" && <PeFacts facts={project.facts} />}
        {project.job?.status === "partial" && <Notice tone="warn">{project.job.error}</Notice>}
        <p className="text-[12px] text-zinc-400">Read directly from the file, not guessed by AI.</p>
      </section>

      {(m?.permissions?.length > 0 || comps.length > 0 || libs.length > 0 || pkgs.length > 0) && (
        <section className="space-y-2.5">
          <Eyebrow>Inside the app</Eyebrow>
          {libs.length > 0 && (
            <Disclosure title="Libraries & frameworks" count={libs.length} icon="package">
              <ul className="divide-y divide-zinc-100">
                {libs.map((l) => (
                  <li key={l.name} className="flex items-baseline justify-between gap-3 py-1.5 text-[13px]" title={l.evidence.join("; ")}>
                    <span className="truncate text-zinc-800">{l.name}</span>
                    <span className="shrink-0 text-[11.5px] text-zinc-400">{l.category}</span>
                  </li>
                ))}
              </ul>
            </Disclosure>
          )}
          {m?.permissions?.length > 0 && (
            <Disclosure title="Permissions" count={m.permissions.length} icon="lock">
              <ul className="flex flex-wrap gap-1.5">
                {m.permissions.map((p: string) => (
                  <li key={p} title={p} className="rounded-lg bg-zinc-100 px-2 py-1 text-[12px] capitalize text-zinc-700">
                    {p.split(".").pop()?.replace(/_/g, " ").toLowerCase()}
                  </li>
                ))}
              </ul>
            </Disclosure>
          )}
          {comps.length > 0 && (
            <Disclosure title="Screens & components" count={comps.reduce((n, [, v]) => n + v.length, 0)} icon="grid">
              <div className="space-y-3">
                {comps.map(([k, v]) => (
                  <div key={k} className="space-y-1">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">{k.replace("-", " ")}s</div>
                    {v.map((c) => (
                      <div key={c.name} className="flex items-center gap-1.5 truncate font-mono text-[12px] text-zinc-700" title={c.name}>
                        <span className="truncate">{c.name.split(".").pop()}</span>
                        {c.launcher && <span className="rounded-md bg-emerald-50 px-1.5 font-sans text-[10.5px] font-medium text-emerald-700">start screen</span>}
                        {c.exported === "true" && <span className="rounded-md bg-zinc-100 px-1.5 font-sans text-[10.5px] text-zinc-600">public</span>}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </Disclosure>
          )}
          {pkgs.length > 0 && (
            <Disclosure title="The app’s own code" count={pkgs.length} icon="code">
              <ul className="space-y-1 font-mono text-[12px] text-zinc-700">
                {pkgs.map((a) => <li key={a.package} className="flex justify-between gap-2"><span className="truncate">{a.package}</span><span className="shrink-0 font-sans text-zinc-400">{a.classes} classes</span></li>)}
              </ul>
            </Disclosure>
          )}
        </section>
      )}
    </div>
  );
}
