import type { Explanation } from "../api";
import { Eyebrow, Icon } from "./ui";

const CONF = {
  low: "bg-zinc-100 text-zinc-600",
  medium: "bg-amber-50 text-amber-700",
  high: "bg-emerald-50 text-emerald-700",
};

export default function ExplanationPanel({ e, onJump }: { e: Explanation; onJump?: (line: number) => void }) {
  const LineLinks = ({ lines }: { lines: number[] }) =>
    lines.length ? (
      <span className="ml-1 inline-flex flex-wrap gap-1 align-middle">
        {lines.slice(0, 8).map((l) => (
          <button key={l} onClick={() => onJump?.(l)} title="Jump to this line"
            className="rounded-md bg-brand-50 px-1.5 font-mono text-[11px] text-brand-700 ring-1 ring-inset ring-brand-600/10 transition hover:bg-brand-100">
            line {l}
          </button>
        ))}
      </span>
    ) : null;

  return (
    <div className="space-y-6 text-sm">
      <div className="space-y-3">
        <div className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-[11.5px] font-medium text-brand-700 ring-1 ring-inset ring-brand-600/10">
          <Icon name="sparkles" className="h-3 w-3" />
          <span className="truncate">{e.target}</span>
        </div>
        <p className="font-display text-[15px] leading-relaxed tracking-[-0.005em] text-ink">{e.summary}</p>
      </div>

      {e.observations.length > 0 && (
        <section className="space-y-2">
          <Eyebrow className="flex items-center gap-1.5"><Icon name="check" className="h-3 w-3 text-emerald-500" stroke={2.5} />What the code does</Eyebrow>
          <ul className="space-y-2">
            {e.observations.map((o, i) => (
              <li key={i} className="flex gap-2.5 text-zinc-700">
                <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                <span>{o.text}<LineLinks lines={o.lines} /></span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {e.inferences.length > 0 && (
        <section className="space-y-2">
          <Eyebrow className="flex items-center gap-1.5">
            <Icon name="info" className="h-3 w-3 text-amber-500" stroke={2.5} />Educated guesses <span className="font-medium normal-case tracking-normal text-zinc-400">· not verified</span>
          </Eyebrow>
          <ul className="space-y-2">
            {e.inferences.map((o, i) => (
              <li key={i} className="flex gap-2.5 text-zinc-700">
                <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                <span>
                  {o.text}{" "}
                  <span className={`whitespace-nowrap rounded px-1.5 py-0.5 text-[11px] font-medium ${CONF[o.confidence]}`}>{o.confidence} confidence</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {e.symbols.length > 0 && (
        <section className="space-y-2">
          <Eyebrow>Parts of the code</Eyebrow>
          <ul className="space-y-2">
            {e.symbols.map((s, i) => (
              <li key={i} className="rounded-xl border border-zinc-200/80 bg-white p-3 shadow-soft transition hover:border-zinc-300">
                <button onClick={() => onJump?.(s.line)} className="flex w-full items-baseline gap-2 text-left">
                  <span className="rounded-md bg-zinc-100 px-1.5 py-px text-[10.5px] font-medium uppercase tracking-wide text-zinc-500">{s.kind}</span>
                  <span className="min-w-0 truncate font-mono text-[13px] font-medium text-ink hover:text-brand-600">{s.name}</span>
                  {s.line > 0 && <span className="ml-auto shrink-0 text-[11px] text-zinc-400">line {s.line}</span>}
                </button>
                <p className="mt-1 text-zinc-600">{s.explanation}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {e.dependencies.length > 0 && (
        <section className="space-y-2">
          <Eyebrow>Uses</Eyebrow>
          <div className="flex flex-wrap gap-1.5">
            {e.dependencies.map((d) => (
              <span key={d} className="rounded-lg border border-zinc-200/80 bg-zinc-50 px-2 py-0.5 font-mono text-[11px] text-zinc-700">{d}</span>
            ))}
          </div>
        </section>
      )}

      <p className="flex gap-1.5 border-t border-zinc-100 pt-3 text-[11.5px] leading-relaxed text-zinc-400"><Icon name="sparkles" className="mt-0.5 h-3 w-3 shrink-0" />
        Written by AI ({e.model}){e.cached && ", saved earlier"}. It's based on decompiled code, so double-check important details.
      </p>
    </div>
  );
}
