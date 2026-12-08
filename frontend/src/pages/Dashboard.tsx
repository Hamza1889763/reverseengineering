import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, fmtBytes, type Project } from "../api";
import { useAuth } from "../auth";
import PeFacts from "../components/PeFacts";
import UserMenu from "../components/UserMenu";
import { Btn, Disclosure, Eyebrow, Icon, Logo, Menu, Notice, Progress, StatusBadge, TypeTile, appType, fieldCls } from "../components/ui";

const MAX_MB = 500;

function timeAgo(iso: string | null) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)} d ago`;
  return new Date(iso).toLocaleDateString();
}

function greeting() {
  const h = new Date().getHours();
  return h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

const STEPS = [
  { icon: "upload", title: "Upload", text: "APK, EXE or DLL up to 500 MB" },
  { icon: "cpu", title: "Decompile", text: "The right tools run automatically" },
  { icon: "sparkles", title: "Understand", text: "AI explains every file and function" },
  { icon: "hammer", title: "Rebuild", text: "Edit, rebuild or port to a new language" },
];

export default function Dashboard() {
  const { user } = useAuth();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [attested, setAttested] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [drag, setDrag] = useState(false);
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  const load = useCallback(() => api.listProjects().then(setProjects).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!projects?.some((p) => p.status === "queued" || p.status === "analyzing")) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [projects, load]);

  const stats = useMemo(() => {
    const ps = projects ?? [];
    return {
      total: ps.length,
      ready: ps.filter((p) => p.status === "ready").length,
      busy: ps.filter((p) => p.status === "queued" || p.status === "analyzing").length,
    };
  }, [projects]);
  const shown = useMemo(
    () => (projects ?? []).filter((p) => p.name.toLowerCase().includes(query.trim().toLowerCase())),
    [projects, query],
  );

  function pick(f: File | undefined) {
    setError(null);
    if (!f) return;
    const ext = f.name.split(".").pop()?.toLowerCase();
    if (!["apk", "exe", "dll"].includes(ext ?? "")) return setError("Please choose an .apk, .exe or .dll file.");
    if (f.size > MAX_MB * 1048576) return setError(`This file is larger than ${MAX_MB} MB.`);
    setFile(f);
  }

  function clearFile() {
    setFile(null);
    setAttested(false);
    if (inputRef.current) inputRef.current.value = "";
  }

  async function upload() {
    if (!file) return;
    setError(null);
    setUploadPct(0);
    try {
      await api.upload(file, attested, setUploadPct);
      clearFile();
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setUploadPct(null);
    }
  }

  async function remove(p: Project) {
    if (!confirm(`Delete "${p.name}"?\n\nThis removes the uploaded file, the decompiled code and all your edits. It cannot be undone.`)) return;
    try { await api.deleteProject(p.id); load(); } catch (e: any) { setError(e.message); }
  }

  const firstName = user?.name.split(/\s+/)[0] ?? "";
  const ext = file?.name.split(".").pop()?.toLowerCase();

  return (
    <div className="relative min-h-full">
      {/* atmosphere */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[520px] overflow-hidden">
        <div className="absolute inset-0 bg-dots bg-grid-fade" />
        <div className="absolute left-1/2 top-[-220px] h-[440px] w-[900px] -translate-x-1/2 rounded-full bg-brand-400/20 blur-[100px]" />
      </div>

      <header className="sticky top-0 z-30 border-b border-zinc-900/[0.06] bg-canvas/75 backdrop-blur-xl backdrop-saturate-150">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 sm:px-8">
          <Logo />
          <UserMenu />
        </div>
      </header>

      <main className="relative mx-auto max-w-7xl space-y-14 px-5 pb-20 pt-10 sm:px-8 sm:pt-14">
        {/* ------------------------------------------------ hero */}
        <section className="flex animate-fade-up flex-col gap-6 md:flex-row md:items-end md:justify-between">
          <div className="space-y-3">
            <Eyebrow>Workspace</Eyebrow>
            <h1 className="font-display text-[34px] font-semibold leading-[1.1] tracking-[-0.035em] text-ink sm:text-[42px]">
              {greeting()}{firstName && <>, <span className="text-ai">{firstName}</span></>}.
            </h1>
            <p className="max-w-xl text-[15.5px] leading-relaxed text-zinc-500">
              Upload an app to see its code, understand it with AI, and rebuild it your way.
            </p>
          </div>
          {projects && projects.length > 0 && (
            <div className="flex divide-x divide-zinc-200 rounded-2xl border border-zinc-200/80 bg-white/80 shadow-soft backdrop-blur">
              {[
                ["Projects", stats.total],
                ["Ready", stats.ready],
                ["In progress", stats.busy],
              ].map(([k, v]) => (
                <div key={k} className="min-w-[96px] px-5 py-3">
                  <div className="font-display text-[22px] font-semibold tabular-nums tracking-tight text-ink">{v}</div>
                  <div className="text-[12px] font-medium text-zinc-500">{k}</div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* ------------------------------------------------ upload */}
        <section className="animate-fade-up [animation-delay:80ms]">
          <div className="overflow-hidden rounded-3xl border border-zinc-200/80 bg-white shadow-lift">
            <div className="grid lg:grid-cols-[1fr_340px]">
              <div className="p-3">
                {!file ? (
                  <div
                    onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                    onDragLeave={() => setDrag(false)}
                    onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
                    onClick={() => inputRef.current?.click()}
                    className={`ring-ai group relative flex min-h-[290px] cursor-pointer flex-col items-center justify-center gap-6 rounded-[20px] border border-dashed px-6 py-10 text-center transition-all duration-300 ${
                      drag ? "is-active scale-[0.995] border-transparent bg-brand-50/60" : "border-zinc-300/80 bg-zinc-50/50 hover:border-transparent hover:bg-brand-50/30"}`}
                  >
                    <FileFan active={drag} />
                    <div className="space-y-1.5">
                      <div className="font-display text-[19px] font-semibold tracking-[-0.02em] text-ink">
                        {drag ? "Release to upload" : "Drop an app here to analyse it"}
                      </div>
                      <div className="text-[14px] text-zinc-500">
                        or <span className="font-medium text-brand-600 underline decoration-brand-300 underline-offset-4 group-hover:decoration-brand-600">browse your files</span>
                        <span className="mx-2 text-zinc-300">·</span>.apk, .exe, .dll up to {MAX_MB} MB
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="flex min-h-[290px] animate-fade-in flex-col justify-center gap-5 rounded-[20px] bg-zinc-50/60 p-6 sm:p-8">
                    <div className="flex items-center gap-4 rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-soft">
                      <div className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-ink font-mono text-[11px] font-bold uppercase tracking-wider text-white">
                        {ext}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[15px] font-semibold text-ink">{file.name}</div>
                        <div className="text-[13px] text-zinc-500">
                          {fmtBytes(file.size)} · {ext === "apk" ? "Android app" : "Windows program"}
                        </div>
                      </div>
                      {uploadPct === null && (
                        <button onClick={clearFile} className="grid h-8 w-8 place-items-center rounded-lg text-zinc-400 transition hover:bg-zinc-100 hover:text-ink" aria-label="Remove file">
                          <Icon name="x" className="h-4 w-4" />
                        </button>
                      )}
                    </div>

                    <label className={`flex cursor-pointer items-start gap-3 rounded-2xl border p-4 text-[14px] transition ${
                      attested ? "border-brand-200 bg-brand-50/60 text-ink" : "border-zinc-200/80 bg-white text-zinc-700 hover:border-zinc-300"}`}>
                      <span className={`mt-px grid h-[18px] w-[18px] shrink-0 place-items-center rounded-[5px] border transition ${
                        attested ? "border-brand-600 bg-brand-600 text-white" : "border-zinc-300 bg-white"}`}>
                        {attested && <Icon name="check" className="h-3 w-3" stroke={3} />}
                      </span>
                      <input type="checkbox" checked={attested} onChange={(e) => setAttested(e.target.checked)} className="sr-only" />
                      <span>
                        <span className="font-medium">I own this software or I’m authorised to inspect it.</span>
                        <span className="mt-0.5 block text-[12.5px] text-zinc-500">Required before analysis can start.</span>
                      </span>
                    </label>

                    {uploadPct !== null ? (
                      <div className="space-y-2">
                        <Progress value={uploadPct} />
                        <div className="flex justify-between text-[12.5px] text-zinc-500">
                          <span>Uploading securely…</span><span className="tabular-nums">{uploadPct}%</span>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-center justify-end gap-2">
                        <Btn variant="ghost" onClick={clearFile}>Cancel</Btn>
                        <Btn variant="ai" size="lg" icon="sparkles" disabled={!attested} onClick={upload}
                          title={attested ? undefined : "Tick the box above first"}>
                          Start analysis
                        </Btn>
                      </div>
                    )}
                  </div>
                )}
                <input ref={inputRef} type="file" accept=".apk,.exe,.dll" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
              </div>

              {/* how it works */}
              <div className="border-t border-zinc-100 p-7 lg:border-l lg:border-t-0">
                <Eyebrow className="mb-5">How it works</Eyebrow>
                <ol className="relative space-y-5">
                  <div className="absolute bottom-3 left-[15px] top-3 w-px bg-gradient-to-b from-brand-200 via-zinc-200 to-transparent" />
                  {STEPS.map((s, i) => (
                    <li key={s.title} className="relative flex gap-3.5">
                      <div className="relative grid h-8 w-8 shrink-0 place-items-center rounded-full border border-zinc-200 bg-white text-zinc-600 shadow-soft">
                        <Icon name={s.icon} className="h-4 w-4" />
                      </div>
                      <div className="pt-0.5">
                        <div className="text-[13.5px] font-semibold text-ink">
                          <span className="mr-1.5 font-mono text-[11px] text-zinc-400">0{i + 1}</span>{s.title}
                        </div>
                        <div className="text-[13px] text-zinc-500">{s.text}</div>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
            <div className="flex items-center gap-2 border-t border-zinc-100 bg-zinc-50/70 px-6 py-3 text-[12.5px] text-zinc-500">
              <Icon name="lock" className="h-3.5 w-3.5 text-zinc-400" />
              Files are opened only by analysis tools inside an isolated sandbox, never executed.
            </div>
          </div>
          {error && <div className="mt-4"><Notice tone="error" onClose={() => setError(null)}>{error}</Notice></div>}
        </section>

        {/* ------------------------------------------------ projects */}
        <section className="animate-fade-up space-y-5 [animation-delay:160ms]">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h2 className="font-display text-[22px] font-semibold tracking-[-0.025em] text-ink">Projects</h2>
              {projects && projects.length > 0 && (
                <span className="rounded-full bg-zinc-900/[0.06] px-2.5 py-0.5 text-[12px] font-semibold tabular-nums text-zinc-600">{projects.length}</span>
              )}
            </div>
            {projects && projects.length > 3 && (
              <div className="relative w-full sm:w-64">
                <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a project…" className={`${fieldCls} h-10 py-0 pl-9`} />
              </div>
            )}
          </div>

          {projects === null ? (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {[0, 1, 2].map((i) => <div key={i} className="skeleton h-[188px] rounded-2xl" />)}
            </div>
          ) : projects.length === 0 ? (
            <div className="rounded-3xl border border-dashed border-zinc-300 bg-white/60 px-6 py-16 text-center">
              <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-zinc-200 bg-white text-zinc-400 shadow-soft">
                <Icon name="grid" className="h-6 w-6" />
              </div>
              <div className="mt-4 font-display text-[17px] font-semibold tracking-tight text-ink">No projects yet</div>
              <div className="mt-1 text-[14px] text-zinc-500">Upload your first app above. Analysis usually takes under a minute.</div>
            </div>
          ) : shown.length === 0 ? (
            <div className="py-10 text-center text-[14px] text-zinc-500">No projects match “{query}”.</div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {shown.map((p, i) => (
                <ProjectCard key={p.id} p={p} index={i} onOpen={() => navigate(`/projects/${p.id}`)}
                  onReanalyze={() => api.reanalyze(p.id).then(load).catch((e) => setError(e.message))}
                  onDelete={() => remove(p)} />
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

/* ------------------------------------------------------------------ pieces */

function FileFan({ active }: { active: boolean }) {
  const chips = [
    { label: "APK", cls: "bg-emerald-500", rot: "-rotate-[14deg] -translate-x-9 translate-y-1" },
    { label: "DLL", cls: "bg-brand-600", rot: "rotate-[14deg] translate-x-9 translate-y-1" },
    { label: "EXE", cls: "bg-sky-500", rot: "-translate-y-1" },
  ];
  return (
    <div className="relative h-[84px] w-[150px]">
      {chips.map((c) => (
        <div key={c.label}
          className={`absolute left-1/2 top-1/2 -ml-[30px] -mt-[38px] flex h-[76px] w-[60px] flex-col justify-between rounded-[12px] border border-zinc-200 bg-white p-2 shadow-lift transition-all duration-500 ease-out ${c.rot} ${
            active ? "scale-105" : "group-hover:scale-[1.04]"}`}>
          <div className="space-y-1">
            <div className="h-1 w-8 rounded-full bg-zinc-200" />
            <div className="h-1 w-6 rounded-full bg-zinc-100" />
            <div className="h-1 w-7 rounded-full bg-zinc-100" />
          </div>
          <span className={`self-start rounded-[5px] px-1.5 py-px font-mono text-[9px] font-bold tracking-wider text-white ${c.cls}`}>{c.label}</span>
        </div>
      ))}
      <div className={`absolute -bottom-3 left-1/2 grid h-9 w-9 -translate-x-1/2 place-items-center rounded-full bg-ink text-white shadow-lift ring-4 ring-white transition-transform duration-300 ${
        active ? "-translate-y-1 scale-110" : "group-hover:-translate-y-0.5"}`}>
        <Icon name="upload" className="h-4 w-4" stroke={2} />
      </div>
    </div>
  );
}

function ProjectCard({ p, index, onOpen, onReanalyze, onDelete }: {
  p: Project; index: number; onOpen: () => void; onReanalyze: () => void; onDelete: () => void;
}) {
  const t = appType(p.app_type);
  const busy = p.status === "queued" || p.status === "analyzing";
  const ready = p.status === "ready";

  return (
    <div style={{ animationDelay: `${180 + index * 50}ms` }}
      className={`group relative flex animate-fade-up flex-col rounded-2xl border border-zinc-200/80 bg-white shadow-soft transition-all duration-300 ${
        ready ? "hover:-translate-y-0.5 hover:border-zinc-300/80 hover:shadow-lift" : ""}`}>
      <div className="flex items-start gap-3.5 p-5 pb-4">
        <TypeTile type={p.app_type} />
        <div className="min-w-0 flex-1 pt-0.5">
          {ready ? (
            <Link to={`/projects/${p.id}`} className="block truncate text-[15px] font-semibold tracking-[-0.01em] text-ink after:absolute after:inset-0 after:rounded-2xl">
              {p.name}
            </Link>
          ) : (
            <div className="truncate text-[15px] font-semibold tracking-[-0.01em] text-ink">{p.name}</div>
          )}
          <div className="mt-0.5 truncate text-[12.5px] text-zinc-500">{t.label} · {fmtBytes(p.file_size)}</div>
        </div>
        <div className="relative z-10 -mr-1.5 -mt-1">
          <Menu
            width="w-64"
            trigger={() => (
              <button className="grid h-8 w-8 place-items-center rounded-lg text-zinc-400 transition hover:bg-zinc-100 hover:text-ink" aria-label="More actions">
                <Icon name="more" className="h-4 w-4" />
              </button>
            )}
            items={[
              ...(ready ? [{ label: "Open project", icon: "arrowUpRight", onClick: onOpen }] : []),
              { label: "Download original", icon: "download", href: api.exportUrl(p.id, "upload") },
              ...(p.status === "failed" || ready ? [{ label: "Analyse again", icon: "refresh", onClick: onReanalyze }] : []),
              "divider" as const,
              { label: "Delete project", icon: "trash", danger: true, onClick: onDelete },
            ]}
          />
        </div>
      </div>

      <div className="flex-1 px-5">
        {busy && p.job && (
          <div className="space-y-2 pb-4">
            <Progress value={p.job.progress} />
            <div className="flex justify-between gap-3 text-[12px] text-zinc-500">
              <span className="truncate">{p.job.stage ?? "Waiting to start"}</span>
              <span className="tabular-nums">{p.job.progress}%</span>
            </div>
          </div>
        )}
        {p.status === "failed" && <div className="pb-4"><Notice tone="error">{p.error ?? "Analysis failed."}</Notice></div>}
        {p.status === "unsupported" && (
          <div className="relative z-10 space-y-3 pb-4">
            <Notice tone="info">{p.error ?? "This file type can't be decompiled, but its details are below."}</Notice>
            {p.file_format === "pe" && <Disclosure title="File details"><PeFacts facts={p.facts} /></Disclosure>}
          </div>
        )}
        {ready && p.job?.status === "partial" && (
          <p className="pb-4 text-[12.5px] text-amber-700">Some parts couldn’t be decompiled; the rest is ready.</p>
        )}
      </div>

      <div className="flex items-center justify-between gap-3 border-t border-zinc-100 px-5 py-3">
        <div className="flex items-center gap-2">
          <StatusBadge p={p} />
          <span className="text-[12px] text-zinc-400">{timeAgo(p.created_at)}</span>
        </div>
        {ready && (
          <span className="flex items-center gap-1 text-[13px] font-medium text-zinc-500 transition group-hover:text-ink">
            Open <Icon name="arrowRight" className="h-3.5 w-3.5 transition-transform duration-300 group-hover:translate-x-0.5" />
          </span>
        )}
      </div>
    </div>
  );
}
