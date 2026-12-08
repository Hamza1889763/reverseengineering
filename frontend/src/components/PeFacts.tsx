import type { ReactNode } from "react";
import { Disclosure } from "./ui";

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  const shown = rows.filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== false);
  return (
    <dl className="divide-y divide-zinc-100 text-sm">
      {shown.map(([k, v]) => (
        <div key={k} className="grid grid-cols-[7.5rem_1fr] gap-3 py-2">
          <dt className="text-zinc-500">{k}</dt>
          <dd className="min-w-0 break-words text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Verified facts for Windows executables: .NET assembly metadata, PE header, imports, Ghidra summary. */
export default function PeFacts({ facts }: { facts: Record<string, any> }) {
  const det = facts?.detection ?? {};
  const asm = facts?.assembly;
  const gh = facts?.ghidra;
  const imports: Record<string, string[]> = det.imports ?? {};
  const dlls = Object.keys(imports);
  const refs = asm ? [...(asm.framework_references ?? []), ...(asm.package_references ?? []), ...(asm.references ?? [])] : [];

  return (
    <div className="space-y-3">
      <Facts rows={[
        ["Kind", [det.pe_type, det.is_dll ? "DLL" : "EXE", det.subsystem].filter(Boolean).join(" · ")],
        ["Assembly", asm?.assembly_name && <span className="font-mono text-[13px]">{asm.assembly_name}</span>],
        ["Framework", asm?.target_framework],
        ["Compiler", gh?.compiler],
        ["Processor", gh?.language],
        ["Functions", gh && <>
          {gh.decompiled_ok} decompiled
          {gh.decompile_failed > 0 && <span className="text-amber-700"> · {gh.decompile_failed} failed</span>}
          {gh.skipped_over_limit > 0 && <span className="text-amber-700"> · {gh.skipped_over_limit} skipped</span>}
        </>],
        ["Text strings", gh?.strings > 0 && gh.strings],
        ["Entry points", gh?.entry_points?.length > 0 && <span className="font-mono text-[13px]">{gh.entry_points.slice(0, 4).join(", ")}</span>],
        ["Sections", det.sections?.length > 0 && <span className="font-mono text-[13px]">{det.sections.map((s: any) => s.name).join("  ")}</span>],
      ]} />

      {refs.length > 0 && (
        <Disclosure title="Referenced assemblies" count={refs.length}>
          <ul className="space-y-1 font-mono text-xs text-zinc-700">{refs.map((r: string) => <li key={r}>{r}</li>)}</ul>
        </Disclosure>
      )}
      {dlls.length > 0 && (
        <Disclosure title="Windows DLLs it uses" count={dlls.length}>
          <ul className="space-y-2">
            {dlls.map((d) => (
              <li key={d}>
                <div className="font-mono text-xs font-medium text-zinc-800">{d} <span className="font-sans font-normal text-zinc-400">({imports[d].length})</span></div>
                <div className="mt-0.5 break-words font-mono text-[11px] leading-relaxed text-zinc-500">{imports[d].join(", ")}</div>
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
      {det.import_parse_error && <p className="text-xs text-amber-700">{det.import_parse_error}</p>}
    </div>
  );
}
