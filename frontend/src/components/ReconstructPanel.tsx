import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Reconstruction } from "../api";
import { Btn, Disclosure, Icon, Notice, PanelHeader, Pill, Progress, fieldCls } from "./ui";

const BADGE: Record<string, [string, string]> = {
  python: ["Py", "bg-sky-100 text-sky-700"], java: ["Jv", "bg-orange-100 text-orange-700"],
  kotlin: ["Kt", "bg-violet-100 text-violet-700"], csharp: ["C#", "bg-emerald-100 text-emerald-700"],
  typescript: ["TS", "bg-blue-100 text-blue-700"], javascript: ["JS", "bg-yellow-100 text-yellow-800"],
  go: ["Go", "bg-cyan-100 text-cyan-700"], rust: ["Rs", "bg-amber-100 text-amber-800"],
  cpp: ["C++", "bg-indigo-100 text-indigo-700"], c: ["C", "bg-zinc-200 text-zinc-700"],
  swift: ["Sw", "bg-orange-100 text-orange-700"], dart: ["Dt", "bg-teal-100 text-teal-700"],
};
const ACTIVE = ["queued", "running", "cancelling"];
const LABEL: Record<string, string> = {
  queued: "Waiting", running: "Writing code", cancelling: "Stopping", succeeded: "Done", partial: "Done (some files failed)",
  failed: "Failed", cancelled: "Cancelled",
};

/** Re-implement the analysed program in another language with AI (Claude, or Gemini as fallback). */
export default function ReconstructPanel({ pid, canStart, onFinished }: {
  pid: string; canStart: boolean; onFinished: () => void;
}) {
  const [langs, setLangs] = useState<Record<string, string>>({});
  const [aiReady, setAiReady] = useState(true);
  const [provider, setProvider] = useState<string | null>(null);
  const [lang, setLang] = useState("python");
  const [instructions, setInstructions] = useState("");
  const [recs, setRecs] = useState<Reconstruction[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const wasActive = useRef(false);

  useEffect(() => {
    api.capabilities().then((c) => {
      setLangs(c.reconstruct.languages);
      setAiReady(c.reconstruct.ai_configured);
      setProvider(c.reconstruct.ai_provider);
    }).catch(() => undefined);
  }, []);

  const load = useCallback(() => api.reconstructions(pid).then(setRecs).catch((e) => setError(e.message)), [pid]);
  useEffect(() => { load(); }, [load]);

  const active = recs.some((r) => ACTIVE.includes(r.status));
  useEffect(() => {
    if (wasActive.current && !active) onFinished(); // new files to show in the tree
    wasActive.current = active;
    if (!active) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [active, load, onFinished]);

  const hasOutput = recs.some((r) => r.status === "succeeded" || r.status === "partial");
  const [latest, ...older] = recs;

  async function start() {
    setError(null);
    if (hasOutput && !confirm("This replaces your current rebuilt project, including any changes you made to it. Continue?")) return;
    setStarting(true);
    try {
      await api.startReconstruction(pid, lang, instructions, hasOutput);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setStarting(false);
    }
  }

  async function cancel(rid: string) {
    try {
      await api.cancelReconstruction(pid, rid);
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <div className="space-y-5">
      <PanelHeader icon="sparkles" title="Rebuild in a new language" ai>
        AI{provider && <> ({provider === "claude" ? "Claude" : "Gemini"})</>} reads the code, including your changes, and writes a
        fresh project in the language you choose. It appears in your files as <b className="font-semibold text-ink">Rebuilt project (AI)</b>.
      </PanelHeader>

      {!aiReady && (
        <Notice tone="warn" title="AI isn't set up yet">
          Add <code>ANTHROPIC_API_KEY</code> or <code>GEMINI_API_KEY</code> to the <code>.env</code> file, then restart.
        </Notice>
      )}

      {!active && (
        <div className="space-y-4">
          <div className="space-y-2">
            <span className="text-[12px] font-semibold uppercase tracking-[0.1em] text-zinc-400">1 · Language</span>
            <div className="grid grid-cols-2 gap-2">
              {Object.entries(langs).map(([k, v]) => (
                <button key={k} onClick={() => setLang(k)}
                  className={`flex items-center gap-2.5 rounded-xl border px-2.5 py-2 text-left text-[13px] font-medium transition-all ${lang === k
                    ? "border-brand-500 bg-brand-50/70 text-ink shadow-[0_0_0_3px_rgb(123_85_251/0.12)]"
                    : "border-zinc-200/80 bg-white text-zinc-700 shadow-soft hover:border-zinc-300"}`}>
                  <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg font-mono text-[10.5px] font-bold ${(BADGE[k] ?? [k.slice(0, 2), "bg-zinc-100 text-zinc-700"])[1]}`}>
                    {(BADGE[k] ?? [k.slice(0, 2)])[0]}
                  </span>
                  <span className="min-w-0 flex-1 truncate">{v}</span>
                  {lang === k && <Icon name="check" className="h-3.5 w-3.5 text-brand-600" stroke={2.5} />}
                </button>
              ))}
            </div>
          </div>
          <label className="block space-y-2">
            <span className="text-[12px] font-semibold uppercase tracking-[0.1em] text-zinc-400">2 · Preferences <span className="font-normal normal-case tracking-normal">(optional)</span></span>
            <textarea value={instructions} onChange={(e) => setInstructions(e.target.value)} maxLength={4000} rows={3}
              placeholder="e.g. use a web interface instead of a phone app, store data in SQLite"
              className={fieldCls} />
          </label>
          <Btn variant="ai" size="lg" icon="sparkles" className="w-full" onClick={start} disabled={!canStart || starting || !lang}>
            {starting ? "Starting…" : `Rebuild in ${langs[lang] ?? "…"}`}
          </Btn>
        </div>
      )}
      {error && <Notice tone="error" onClose={() => setError(null)}>{error}</Notice>}

      {latest && <RecCard r={latest} pid={pid} onCancel={cancel} />}

      {older.length > 0 && (
        <Disclosure title="Earlier attempts" count={older.length}>
          <ul className="space-y-1.5 text-sm">
            {older.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-2">
                <span className="text-zinc-700">{r.language_label ?? r.target_language}</span>
                <span className="text-xs text-zinc-400">{LABEL[r.status] ?? r.status} · {r.created_at && new Date(r.created_at).toLocaleDateString()}</span>
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
    </div>
  );
}

function RecCard({ r, pid, onCancel }: { r: Reconstruction; pid: string; onCancel: (id: string) => void }) {
  const running = ACTIVE.includes(r.status);
  const done = r.status === "succeeded" || r.status === "partial";
  return (
    <div className="space-y-4 rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-soft">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[14px] font-semibold text-ink"><span className={`grid h-6 w-6 place-items-center rounded-md font-mono text-[9.5px] font-bold ${(BADGE[r.target_language] ?? ["", "bg-zinc-100 text-zinc-700"])[1]}`}>{(BADGE[r.target_language] ?? [r.target_language.slice(0, 2)])[0]}</span>{r.language_label ?? r.target_language}</div>
        <Pill status={r.status === "partial" ? "succeeded" : r.status}>{LABEL[r.status] ?? r.status}</Pill>
      </div>

      {running && (
        <div className="space-y-2">
          <Progress value={r.progress ?? 0} />
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span>{r.stage}</span>
            {r.status !== "cancelling" && (
              <button className="font-medium text-zinc-600 hover:text-red-600" onClick={() => onCancel(r.id)}>Stop</button>
            )}
          </div>
          <p className="text-xs text-zinc-400">This can take a few minutes. You can keep working meanwhile.</p>
        </div>
      )}

      {r.error && r.status !== "succeeded" && <Notice tone="error"><span className="whitespace-pre-wrap break-words">{r.error}</span></Notice>}

      {r.overview && <p className="text-sm leading-relaxed text-zinc-600">{r.overview}</p>}
      {(r.target_stack || r.files_total > 0) && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-500">
          {r.target_stack && <span>{r.target_stack}</span>}
          {r.files_total > 0 && <span>{r.files_done} of {r.files_total} files</span>}
        </div>
      )}

      {done && (
        <Btn variant="primary" icon="download" className="w-full" href={api.exportUrl(pid, "reconstructed")}>
          Download project (ZIP)
        </Btn>
      )}

      {(r.build_instructions || r.assumptions.length > 0 || r.not_reconstructed.length > 0 || r.files_failed.length > 0) && (
        <div className="space-y-2">
          {r.build_instructions && (
            <Disclosure title="How to run it">
              <pre className="whitespace-pre-wrap font-sans text-sm text-zinc-700">{r.build_instructions}</pre>
            </Disclosure>
          )}
          {r.assumptions.length > 0 && (
            <Disclosure title="Assumptions the AI made" count={r.assumptions.length}>
              <ul className="list-disc space-y-1 pl-4 text-sm text-zinc-600">{r.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
            </Disclosure>
          )}
          {r.not_reconstructed.length > 0 && (
            <Disclosure title="Left out" count={r.not_reconstructed.length}>
              <ul className="list-disc space-y-1 pl-4 text-sm text-zinc-600">{r.not_reconstructed.map((a) => <li key={a}>{a}</li>)}</ul>
            </Disclosure>
          )}
          {r.files_failed.length > 0 && (
            <Disclosure title="Files that failed" count={r.files_failed.length}>
              <ul className="space-y-1 text-xs text-red-700">{r.files_failed.map((f) => <li key={f} className="break-words">{f}</li>)}</ul>
            </Disclosure>
          )}
        </div>
      )}
    </div>
  );
}
