import { useCallback, useEffect, useState } from "react";
import { api, fmtBytes, type Build } from "../api";
import { Btn, Disclosure, Icon, Notice, PanelHeader, Pill, Progress } from "./ui";

const LABEL: Record<string, string> = { queued: "Waiting", running: "Building", succeeded: "Done", failed: "Failed" };

/** Rebuild the app with the user's edits: APK (Apktool + signing) or .NET (dotnet build). */
export default function BuildsPanel({ pid, appType, canBuild, nonce }: { pid: string; appType: string; canBuild: boolean; nonce: number }) {
  const apk = appType === "android_apk";
  const [builds, setBuilds] = useState<Build[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(() => api.builds(pid).then(setBuilds).catch((e) => setError(e.message)), [pid]);
  useEffect(() => { load(); }, [load, nonce]);

  const active = builds.some((b) => b.status === "queued" || b.status === "running");
  useEffect(() => {
    if (!active) return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [active, load]);

  async function start() {
    setError(null);
    setStarting(true);
    try {
      await api.rebuild(pid);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setStarting(false);
    }
  }

  return (
    <div className="space-y-5">
      <PanelHeader icon="hammer" title={apk ? "Build a new APK" : "Build the program"}>
        {apk
          ? "Packs the app back together with your changes and signs it, ready to install on a phone."
          : "Compiles the decompiled C# code with your changes and gives you the program files as a ZIP."}
      </PanelHeader>

      <Btn variant="primary" size="lg" icon="hammer" className="w-full" onClick={start} disabled={!canBuild || active || starting}>
        {active ? "Building…" : apk ? "Build APK" : "Build program"}
      </Btn>
      {error && <Notice tone="error" onClose={() => setError(null)}>{error}</Notice>}

      <Disclosure title="Good to know">
        <ul className="list-disc space-y-1.5 pl-4 text-sm text-zinc-600">
          {apk ? (
            <>
              <li>Only changes in the <b>Smali &amp; resources</b> folder go into the APK. The Java view is for reading.</li>
              <li>The new APK has a different signature, so uninstall the original app before installing it.</li>
            </>
          ) : (
            <>
              <li>Decompiled code sometimes needs small fixes before it builds. If it fails, the errors tell you which file and line.</li>
              <li>Extra DLLs the program depends on aren't available, so those builds may fail.</li>
              <li>Old .NET versions are built as .NET Framework 4.8 or .NET 8. The result is not signed.</li>
            </>
          )}
        </ul>
      </Disclosure>

      {builds.length > 0 && (
        <div className="space-y-3">
          <h4 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-zinc-400">Your builds</h4>
          {builds.map((b) => (
            <div key={b.id} className="animate-fade-up space-y-3 rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-soft">
              <div className="flex items-center justify-between gap-2">
                <Pill status={b.status}>{LABEL[b.status] ?? b.status}</Pill>
                <span className="text-xs text-zinc-400">{b.created_at && new Date(b.created_at).toLocaleString()}</span>
              </div>

              {(b.status === "queued" || b.status === "running") && (
                <div className="space-y-1.5">
                  <Progress value={b.progress ?? 0} />
                  <div className="text-xs text-zinc-500">{b.stage}</div>
                </div>
              )}

              {b.status === "succeeded" && b.artifact_name && (
                <>
                  <p className="text-sm text-zinc-600">
                    Includes {b.included_edits} of your edited file{b.included_edits === 1 ? "" : "s"}
                    {b.artifact_size != null && <> · {fmtBytes(b.artifact_size)}</>}
                  </p>
                  <Btn variant="primary" icon="download" className="w-full" href={api.buildDownloadUrl(pid, b.id)}>
                    Download {b.artifact_name}
                  </Btn>
                  <details className="text-xs text-zinc-400">
                    <summary className="cursor-pointer hover:text-zinc-600">Technical details</summary>
                    <div className="mt-1.5 space-y-1 break-all font-mono">
                      <div>SHA-256 {b.artifact_sha256}</div>
                      {b.signer && <div>{b.signer}</div>}
                    </div>
                  </details>
                </>
              )}

              {b.excluded_edits.length > 0 && (
                <Notice tone="warn" title={`${b.excluded_edits.length} edit(s) not included`}>
                  These files can't be built back into the app:
                  <ul className="mt-1 font-mono text-[11px]">{b.excluded_edits.map((p) => <li key={p} className="break-all">{p}</li>)}</ul>
                </Notice>
              )}

              {b.status === "failed" && (
                <>
                  <Notice tone="error"><span className="whitespace-pre-wrap break-words">{b.error}</span></Notice>
                  {b.log && (
                    <details className="text-xs">
                      <summary className="flex cursor-pointer items-center gap-1 text-zinc-500 hover:text-zinc-700">
                        <Icon name="chevronRight" className="h-3 w-3" /> Show full build log
                      </summary>
                      <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-zinc-50 p-3 text-[11px] text-zinc-600 ring-1 ring-zinc-200">{b.log}</pre>
                    </details>
                  )}
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
