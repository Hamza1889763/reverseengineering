import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Project } from "../api";

/* ---------------------------------------------------------------- icons (inline, 24x24 stroke) */

const PATHS: Record<string, string> = {
  upload: "M12 15V3m0 0 4.5 4.5M12 3 7.5 7.5M3.75 15v2.25A2.75 2.75 0 0 0 6.5 20h11a2.75 2.75 0 0 0 2.75-2.75V15",
  download: "M12 3v12m0 0 4.5-4.5M12 15l-4.5-4.5M3.75 15v2.25A2.75 2.75 0 0 0 6.5 20h11a2.75 2.75 0 0 0 2.75-2.75V15",
  file: "M14 3H7.5A2.5 2.5 0 0 0 5 5.5v13A2.5 2.5 0 0 0 7.5 21h9a2.5 2.5 0 0 0 2.5-2.5V8l-5-5Zm0 0v5h5",
  folder: "M3 7.5A2.5 2.5 0 0 1 5.5 5h3.4l2 2h7.6A2.5 2.5 0 0 1 21 9.5v7a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 16.5v-9Z",
  search: "m20.5 20.5-4.2-4.2M10.75 17.5a6.75 6.75 0 1 0 0-13.5 6.75 6.75 0 0 0 0 13.5Z",
  sparkles: "M11 3.5c.4 3.6 2.4 5.6 6 6-3.6.4-5.6 2.4-6 6-.4-3.6-2.4-5.6-6-6 3.6-.4 5.6-2.4 6-6Zm7.5 10c.2 1.7 1.1 2.6 2.8 2.8-1.7.2-2.6 1.1-2.8 2.8-.2-1.7-1.1-2.6-2.8-2.8 1.7-.2 2.6-1.1 2.8-2.8Z",
  hammer: "m14 12-8.5 8.5a2.1 2.1 0 0 1-3-3L11 9m4 6 6-6-4-4-1 1-3-3-3 3 3 3-1 1 3 4Z",
  chevronDown: "m6 9 6 6 6-6",
  chevronRight: "m9 6 6 6-6 6",
  arrowLeft: "M19 12H5m0 0 6-6m-6 6 6 6",
  arrowRight: "M5 12h14m0 0-6-6m6 6-6 6",
  arrowUpRight: "M7 17 17 7m0 0H8m9 0v9",
  x: "M18 6 6 18M6 6l12 12",
  check: "m5 12.5 4.5 4.5L19 7.5",
  alert: "M12 9v4m0 3.5h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z",
  info: "M12 16v-4.5m0-3.5h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  trash: "M4 7h16M10 11v6m4-6v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3",
  more: "M6 12h.01M12 12h.01M18 12h.01",
  code: "m8 8-4 4 4 4m8-8 4 4-4 4M13.5 5l-3 14",
  report: "M8 17v-5m4 5V8m4 9v-3M5 21h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2Z",
  package: "m21 8-9-5-9 5m18 0v8l-9 5m9-13-9 5m0 8-9-5V8m9 13v-8M3 8l9 5",
  refresh: "M4 4v6h6M20 20v-6h-6M5.6 15a7 7 0 0 0 12.3 2M18.4 9A7 7 0 0 0 6.1 7",
  save: "M5 3h11l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm2 0v5h8V3M7 21v-7h10v7",
  undo: "M9 14 4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3",
  compare: "M8 3v18M16 3v18M3 8h5M16 16h5",
  android: "M7 10v7a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-7H7Zm0 0a5 5 0 0 1 10 0M9.5 7.5h.01M14.5 7.5h.01M8 4l1.5 2M16 4l-1.5 2M5 11v4M19 11v4",
  windows: "M3 5.5 10.5 4.5v7H3v-6ZM12 4.3 21 3v8.5h-9V4.3ZM3 12.5h7.5v7L3 18.5v-6ZM12 12.5h9V21l-9-1.3v-7.2Z",
  dotnet: "M4 4h16v16H4V4Zm3.5 11V9l4 6V9m3 0h3m-3 3h2.5m-2.5 3h3m-3-6v6",
  shield: "M12 3 4.5 6v5.5c0 4.6 3.2 7.9 7.5 9.5 4.3-1.6 7.5-4.9 7.5-9.5V6L12 3Zm-3 9 2 2 4-4",
  user: "M20 21a8 8 0 0 0-16 0m8-10a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z",
  logout: "M15 17l5-5-5-5m5 5H9m4 9H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8",
  key: "M15 7a2 2 0 1 1 0 .01M21 8a6 6 0 0 1-8.2 5.6L11 15.4V18H8v3H3v-3.6l6.4-6.4A6 6 0 1 1 21 8Z",
  layers: "m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5",
  play: "M7 4.5v15l12.5-7.5L7 4.5Z",
  bolt: "M13 2.5 4 14h7l-1 7.5L19 10h-7l1-7.5Z",
  cpu: "M9 3v2m6-2v2M9 19v2m6-2v2M3 9h2m-2 6h2m14-6h2m-2 6h2M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm3 5h4v4h-4v-4Z",
  lock: "M7 11V8a5 5 0 0 1 10 0v3M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1Z",
  grid: "M4 4h6.5v6.5H4V4Zm9.5 0H20v6.5h-6.5V4ZM4 13.5h6.5V20H4v-6.5Zm9.5 0H20V20h-6.5v-6.5Z",
};

export function Icon({ name, className = "h-4 w-4", stroke = 1.75 }: { name: keyof typeof PATHS | string; className?: string; stroke?: number }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={stroke} strokeLinecap="round"
      strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden="true">
      <path d={PATHS[name] ?? PATHS.info} />
    </svg>
  );
}

export function Spinner({ className = "h-4 w-4", light = false }: { className?: string; light?: boolean }) {
  return (
    <span className={`inline-block shrink-0 animate-spin rounded-full border-2 ${light ? "border-white/25 border-t-white" : "border-zinc-200 border-t-brand-600"} ${className}`} />
  );
}

/* ---------------------------------------------------------------- buttons */

type Variant = "primary" | "ai" | "secondary" | "ghost" | "danger";
const VARIANT: Record<Variant, string> = {
  primary:
    "bg-ink text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.14),0_1px_2px_rgb(0_0_0/0.24),0_4px_12px_-4px_rgb(13_13_20/0.4)] hover:bg-zinc-800 active:translate-y-px",
  ai:
    "bg-ai text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.22),0_1px_2px_rgb(74_40_173/0.35),0_6px_18px_-6px_rgb(106_62_240/0.6)] hover:brightness-[1.08] active:translate-y-px",
  secondary:
    "bg-white text-zinc-800 border border-zinc-200 shadow-soft hover:border-zinc-300 hover:bg-zinc-50 active:translate-y-px",
  ghost: "text-zinc-600 hover:bg-zinc-900/[0.05] hover:text-zinc-900",
  danger: "bg-white text-red-600 border border-red-200 shadow-soft hover:bg-red-50",
};

export function Btn({
  children, onClick, href, variant = "secondary", disabled, title, target, icon, size = "md", className = "", type = "button",
}: {
  children?: ReactNode; onClick?: () => void; href?: string; variant?: Variant; disabled?: boolean;
  title?: string; target?: string; icon?: string; size?: "sm" | "md" | "lg"; className?: string;
  type?: "button" | "submit";
}) {
  const sz = {
    sm: "h-8 px-3 text-[13px] gap-1.5 rounded-lg",
    md: "h-9 px-3.5 text-[13.5px] gap-2 rounded-[10px]",
    lg: "h-11 px-5 text-[14.5px] gap-2 rounded-xl",
  }[size];
  const base = `inline-flex select-none items-center justify-center font-medium tracking-[-0.005em] transition-all duration-150 disabled:pointer-events-none disabled:opacity-40 whitespace-nowrap ${sz} ${VARIANT[variant]} ${className}`;
  const inner = <>{icon && <Icon name={icon} className={size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4"} />}{children}</>;
  if (href && !disabled)
    return <a className={base} href={href} title={title} target={target} rel={target ? "noopener" : undefined}>{inner}</a>;
  return <button type={type} className={base} onClick={onClick} disabled={disabled} title={title}>{inner}</button>;
}

export function IconBtn({ icon, onClick, title, className = "" }: { icon: string; onClick?: () => void; title: string; className?: string }) {
  return (
    <button onClick={onClick} title={title} aria-label={title}
      className={`grid h-8 w-8 place-items-center rounded-lg text-zinc-500 transition hover:bg-zinc-900/[0.05] hover:text-zinc-900 ${className}`}>
      <Icon name={icon} className="h-4 w-4" />
    </button>
  );
}

/* ---------------------------------------------------------------- status */

export function statusOf(p: Project): { key: string; label: string } {
  if (p.status === "ready" && p.job?.status === "partial") return { key: "partial", label: "Ready" };
  return {
    key: p.status,
    label: { ready: "Ready", queued: "Waiting", analyzing: "Analysing", failed: "Failed", unsupported: "Not supported", uploaded: "Uploaded" }[p.status] ?? p.status,
  };
}

const PILL: Record<string, string> = {
  ready: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  partial: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  succeeded: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  queued: "bg-brand-50 text-brand-700 ring-brand-600/15",
  analyzing: "bg-brand-50 text-brand-700 ring-brand-600/15",
  running: "bg-brand-50 text-brand-700 ring-brand-600/15",
  cancelling: "bg-brand-50 text-brand-700 ring-brand-600/15",
  failed: "bg-red-50 text-red-700 ring-red-600/15",
  cancelled: "bg-zinc-100 text-zinc-600 ring-zinc-500/15",
  unsupported: "bg-zinc-100 text-zinc-600 ring-zinc-500/15",
  uploaded: "bg-zinc-100 text-zinc-600 ring-zinc-500/15",
};

export function Pill({ status, children }: { status: string; children: ReactNode }) {
  const live = ["queued", "analyzing", "running", "cancelling"].includes(status);
  return (
    <span className={`inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-[12px] font-medium ring-1 ring-inset ${PILL[status] ?? PILL.uploaded}`}>
      <span className="relative flex h-1.5 w-1.5">
        {live && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-60" />}
        <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-current" />
      </span>
      {children}
    </span>
  );
}

export function StatusBadge({ p }: { p: Project }) {
  const s = statusOf(p);
  return <Pill status={s.key}>{s.label}</Pill>;
}

export function Progress({ value, className = "" }: { value: number; className?: string }) {
  return (
    <div className={`h-1.5 w-full overflow-hidden rounded-full bg-zinc-100 ${className}`}>
      <div className="relative h-full overflow-hidden rounded-full bg-ai transition-all duration-700 ease-out" style={{ width: `${Math.max(4, value)}%` }}>
        <div className="absolute inset-0 animate-shimmer bg-[linear-gradient(90deg,transparent,rgb(255_255_255/0.45),transparent)] bg-[length:200%_100%]" />
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- brand */

export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <div className={`relative grid place-items-center overflow-hidden rounded-[10px] bg-ink text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.15),0_2px_6px_-1px_rgb(13_13_20/0.4)] ${className}`}>
      <div className="absolute inset-0 bg-ai opacity-90 [mask-image:linear-gradient(140deg,#000_10%,transparent_75%)]" />
      <svg viewBox="0 0 24 24" className="relative h-[58%] w-[58%]" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
        <path d="M8.5 7 4 12l4.5 5M15.5 7 20 12l-4.5 5" />
        <circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none" />
      </svg>
    </div>
  );
}

export function Logo({ compact = false, light = false }: { compact?: boolean; light?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      {!compact && (
        <span className={`font-display text-[15.5px] font-semibold tracking-[-0.02em] ${light ? "text-white" : "text-ink"}`}>
          RE<span className={light ? "text-white/55" : "text-zinc-400"}> Studio</span>
        </span>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- surfaces */

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-2xl border border-zinc-200/80 bg-white shadow-soft ${className}`}>{children}</div>;
}

export function Eyebrow({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`text-[11px] font-semibold uppercase tracking-[0.12em] text-zinc-400 ${className}`}>{children}</div>;
}

const NOTICE: Record<string, { box: string; icon: string; dot: string }> = {
  info: { box: "bg-brand-50/70 text-brand-900 border-brand-100", icon: "info", dot: "text-brand-600" },
  warn: { box: "bg-amber-50/80 text-amber-900 border-amber-200/70", icon: "alert", dot: "text-amber-600" },
  error: { box: "bg-red-50/80 text-red-900 border-red-200/70", icon: "alert", dot: "text-red-600" },
  success: { box: "bg-emerald-50/80 text-emerald-900 border-emerald-200/70", icon: "check", dot: "text-emerald-600" },
};

export function Notice({ tone = "info", title, children, onClose }: {
  tone?: "info" | "warn" | "error" | "success"; title?: ReactNode; children?: ReactNode; onClose?: () => void;
}) {
  const t = NOTICE[tone];
  return (
    <div className={`animate-fade-in flex gap-3 rounded-xl border p-3.5 text-[13.5px] ${t.box}`}>
      <Icon name={t.icon} className={`mt-px h-4 w-4 ${t.dot}`} />
      <div className="min-w-0 flex-1 space-y-1">
        {title && <div className="font-semibold">{title}</div>}
        {children && <div className="leading-relaxed opacity-90 [&_code]:rounded-md [&_code]:bg-black/[0.06] [&_code]:px-1.5 [&_code]:py-px [&_code]:font-mono [&_code]:text-[12px]">{children}</div>}
      </div>
      {onClose && (
        <button onClick={onClose} className="self-start rounded-md p-0.5 opacity-50 transition hover:bg-black/5 hover:opacity-100" aria-label="Dismiss">
          <Icon name="x" className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}

export function SectionTitle({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <h3 className="text-[13px] font-semibold text-ink">{children}</h3>
      {hint && <span className="text-xs text-zinc-500">{hint}</span>}
    </div>
  );
}

/** Collapsible row used for long lists (permissions, imports, ...). */
export function Disclosure({ title, count, children, defaultOpen = false, icon }: {
  title: ReactNode; count?: number; children: ReactNode; defaultOpen?: boolean; icon?: string;
}) {
  return (
    <details open={defaultOpen} className="group overflow-hidden rounded-xl border border-zinc-200/80 bg-white transition-shadow open:shadow-soft">
      <summary className="flex cursor-pointer select-none items-center gap-2.5 px-3.5 py-2.5 text-[13.5px] font-medium text-zinc-700 transition hover:bg-zinc-50">
        {icon && <Icon name={icon} className="h-4 w-4 text-zinc-400" />}
        <span className="flex-1">{title}</span>
        {count !== undefined && <span className="rounded-full bg-zinc-100 px-2 py-px text-[11.5px] font-medium tabular-nums text-zinc-600">{count}</span>}
        <Icon name="chevronDown" className="h-4 w-4 text-zinc-400 transition-transform duration-200 group-open:rotate-180" />
      </summary>
      <div className="border-t border-zinc-100 px-3.5 py-3">{children}</div>
    </details>
  );
}

/** Segmented control (pill tabs). */
export function Segmented<T extends string>({ value, onChange, options, className = "" }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; icon?: string }[]; className?: string;
}) {
  return (
    <div className={`flex gap-0.5 rounded-xl bg-zinc-900/[0.045] p-[3px] ${className}`}>
      {options.map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={`flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-[9px] px-2.5 py-[6px] text-[13px] font-medium transition-all duration-150 ${
            value === o.value ? "bg-white text-ink shadow-[0_1px_2px_rgb(0_0_0/0.06),0_1px_1px_rgb(0_0_0/0.04)] ring-1 ring-black/[0.04]" : "text-zinc-500 hover:text-zinc-800"}`}>
          {o.icon && <Icon name={o.icon} className="h-[15px] w-[15px]" />}
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- dropdown menu */

export interface MenuItem {
  label: string; hint?: string; icon?: string; href?: string; target?: string; onClick?: () => void;
  danger?: boolean; disabled?: boolean;
}

export function Menu({ trigger, items, align = "right", header, disabled = false, width = "w-80" }: {
  trigger: (open: boolean) => ReactNode; items: (MenuItem | "divider")[]; align?: "left" | "right"; header?: ReactNode;
  disabled?: boolean; width?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", h);
    document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, [open]);

  return (
    <div className="relative" ref={ref}>
      <div onClick={() => !disabled && setOpen(!open)}>{trigger(open)}</div>
      {open && (
        <div className={`animate-fade-in absolute z-50 mt-2 origin-top-right rounded-2xl bg-white/95 p-1.5 shadow-pop backdrop-blur-xl ${width} ${align === "right" ? "right-0" : "left-0"}`}>
          {header}
          {items.map((it, i) => {
            if (it === "divider") return <div key={i} className="mx-2 my-1.5 border-t border-zinc-100" />;
            const cls = `group/item flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left transition ${
              it.disabled ? "pointer-events-none opacity-35" : it.danger ? "text-red-600 hover:bg-red-50" : "text-zinc-800 hover:bg-zinc-900/[0.04]"}`;
            const body = (
              <>
                {it.icon && (
                  <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg border transition ${
                    it.danger ? "border-red-100 bg-red-50 text-red-500" : "border-zinc-200/80 bg-white text-zinc-500 shadow-soft group-hover/item:text-ink"}`}>
                    <Icon name={it.icon} className="h-4 w-4" />
                  </span>
                )}
                <span className="min-w-0">
                  <span className="block text-[13.5px] font-medium">{it.label}</span>
                  {it.hint && <span className="block truncate text-[12px] text-zinc-500">{it.hint}</span>}
                </span>
              </>
            );
            return it.href && !it.disabled ? (
              <a key={i} href={it.href} target={it.target} rel={it.target ? "noopener" : undefined} className={cls}
                onClick={() => setOpen(false)}>{body}</a>
            ) : (
              <button key={i} className={cls} onClick={() => { setOpen(false); it.onClick?.(); }}>{body}</button>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- app types */

export const APP_TYPE: Record<string, { label: string; icon: string; tile: string }> = {
  android_apk: { label: "Android app", icon: "android", tile: "from-emerald-50 to-emerald-100/60 text-emerald-600 ring-emerald-600/10" },
  dotnet_pe: { label: ".NET program", icon: "dotnet", tile: "from-brand-50 to-brand-100/70 text-brand-600 ring-brand-600/10" },
  native_pe: { label: "Windows program", icon: "windows", tile: "from-sky-50 to-sky-100/70 text-sky-600 ring-sky-600/10" },
};

export function appType(t: string) {
  return APP_TYPE[t] ?? { label: t ? t.replace(/_/g, " ") : "File", icon: "file", tile: "from-zinc-50 to-zinc-100 text-zinc-500 ring-zinc-500/10" };
}

export function TypeTile({ type, size = "md" }: { type: string; size?: "sm" | "md" | "lg" }) {
  const t = appType(type);
  const s = { sm: "h-8 w-8 rounded-lg", md: "h-11 w-11 rounded-xl", lg: "h-14 w-14 rounded-2xl" }[size];
  const i = { sm: "h-4 w-4", md: "h-5 w-5", lg: "h-6 w-6" }[size];
  return (
    <div className={`grid shrink-0 place-items-center bg-gradient-to-br ring-1 ring-inset ${t.tile} ${s}`}>
      <Icon name={t.icon} className={i} />
    </div>
  );
}

export const fieldCls =
  "block w-full rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-[14px] text-ink shadow-soft outline-none focus-visible:outline-none transition placeholder:text-zinc-400 hover:border-zinc-300 focus:border-brand-500 focus:ring-4 focus:ring-brand-500/12";

/** Title block used at the top of each right-hand panel. */
export function PanelHeader({ icon, title, children, ai = false }: { icon: string; title: string; children?: ReactNode; ai?: boolean }) {
  return (
    <div className="flex items-start gap-3.5">
      <div className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${ai ? "bg-ai text-white shadow-glow" : "border border-zinc-200/80 bg-white text-zinc-700 shadow-soft"}`}>
        <Icon name={icon} className="h-[18px] w-[18px]" />
      </div>
      <div className="min-w-0">
        <h3 className="font-display text-[16px] font-semibold tracking-[-0.02em] text-ink">{title}</h3>
        {children && <p className="mt-0.5 text-[13px] leading-relaxed text-zinc-500">{children}</p>}
      </div>
    </div>
  );
}
