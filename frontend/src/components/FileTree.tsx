import { useMemo, useState } from "react";
import type { FileEntry } from "../api";
import { Icon } from "./ui";

interface Node {
  name: string;
  path: string; // "origin:dir/sub"
  dirs: Map<string, Node>;
  files: FileEntry[];
}

export const ORIGIN_LABEL: Record<string, string> = {
  jadx: "Java code",
  apktool: "Smali & resources",
  ilspy: "C# code",
  ghidra: "C-like code",
  reconstructed: "Rebuilt project (AI)",
};
const ORIGIN_HINT: Record<string, string> = {
  jadx: "Easiest to read",
  apktool: "Edit here to rebuild the APK",
  ilspy: "Edit here to rebuild",
  ghidra: "Best-effort view of machine code",
  reconstructed: "New code written by AI",
};
const ORDER = ["reconstructed", "jadx", "ilspy", "ghidra", "apktool"];

function build(files: FileEntry[]): Node[] {
  const roots = new Map<string, Node>();
  for (const f of files) {
    let node: Node | undefined = roots.get(f.origin);
    if (!node) {
      node = { name: ORIGIN_LABEL[f.origin] ?? f.origin, path: `${f.origin}:`, dirs: new Map(), files: [] };
      roots.set(f.origin, node);
    }
    const parts = f.path.split("/");
    let rel = "";
    for (const part of parts.slice(0, -1)) {
      rel = rel ? `${rel}/${part}` : part;
      let next: Node | undefined = node.dirs.get(part);
      if (!next) {
        next = { name: part, path: `${f.origin}:${rel}`, dirs: new Map(), files: [] };
        node.dirs.set(part, next);
      }
      node = next;
    }
    node.files.push(f);
  }
  return [...roots.values()].sort((a, b) => ORDER.indexOf(a.path.slice(0, -1)) - ORDER.indexOf(b.path.slice(0, -1)));
}

/** Collapse chains of single-child folders (com/example/app) like IDEs do. */
function compact(n: Node): Node {
  let cur = n;
  let name = n.name;
  while (cur.files.length === 0 && cur.dirs.size === 1 && !cur.path.endsWith(":")) {
    const only = [...cur.dirs.values()][0];
    name = `${name}/${only.name}`;
    cur = only;
  }
  return { ...cur, name };
}

interface Props {
  files: FileEntry[];
  selectedId: string | null;
  onOpen: (f: FileEntry) => void;
  onExplainFolder: (folder: string) => void;
}

export default function FileTree({ files, selectedId, onOpen, onExplainFolder }: Props) {
  const roots = useMemo(() => build(files), [files]);
  // roots start expanded; everything else collapsed. Stored as "toggled" set.
  const [toggled, setOpen] = useState<Set<string>>(() => new Set());
  const open = { has: (p: string) => (p.endsWith(":") ? !toggled.has(p) : toggled.has(p)) };
  const toggle = (p: string) =>
    setOpen((s) => {
      const n = new Set(s);
      n.has(p) ? n.delete(p) : n.add(p);
      return n;
    });

  function renderDir(raw: Node, depth: number) {
    const n = depth === 0 ? raw : compact(raw);
    const isOpen = open.has(n.path);
    const origin = n.path.split(":")[0];
    return (
      <div key={n.path} className={depth === 0 ? "mb-1" : ""}>
        <div
          className={`group flex cursor-pointer items-center gap-1.5 rounded-lg px-1.5 text-[13px] transition-colors hover:bg-zinc-900/[0.045] ${
            depth === 0 ? "py-[7px] font-semibold text-ink" : "py-[5px] text-zinc-700"}`}
          style={{ paddingLeft: depth * 14 + 6 }}
          onClick={() => toggle(n.path)}
          title={depth === 0 ? ORIGIN_HINT[origin] : n.name}
        >
          <Icon name="chevronRight" className={`h-3 w-3 text-zinc-400 transition-transform duration-200 ${isOpen ? "rotate-90" : ""}`} />
          <Icon name={depth === 0 ? (origin === "reconstructed" ? "sparkles" : "layers") : "folder"}
            className={`h-4 w-4 ${origin === "reconstructed" && depth === 0 ? "text-brand-500" : depth === 0 ? "text-zinc-500" : "text-zinc-400"}`} />
          <span className="truncate">{n.name}</span>
          <button
            title="Explain this folder with AI"
            className="ml-auto hidden shrink-0 items-center gap-1 rounded-md bg-white px-1.5 py-0.5 text-[11px] font-semibold text-brand-600 shadow-soft ring-1 ring-brand-100 hover:bg-brand-50 group-hover:flex"
            onClick={(e) => { e.stopPropagation(); onExplainFolder(n.path); }}
          ><Icon name="sparkles" className="h-3 w-3" />Explain</button>
        </div>
        {depth === 0 && isOpen && <div className="-mt-0.5 pb-1.5 pl-[44px] text-[11.5px] text-zinc-400">{ORIGIN_HINT[origin]}</div>}
        {isOpen && (
          <div>
            {[...n.dirs.values()].sort((a, b) => a.name.localeCompare(b.name)).map((d) => renderDir(d, depth + 1))}
            {n.files.sort((a, b) => a.path.localeCompare(b.path)).map((f) => (
              <div
                key={f.id}
                onClick={() => onOpen(f)}
                title={f.path}
                className={`relative flex cursor-pointer items-center gap-1.5 rounded-lg px-1.5 py-[5px] text-[13px] transition-colors ${
                  f.id === selectedId
                    ? "bg-white font-medium text-ink shadow-[0_1px_2px_rgb(0_0_0/0.06)] ring-1 ring-zinc-900/[0.06] before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-brand-500"
                    : f.is_text ? "text-zinc-600 hover:bg-zinc-900/[0.045] hover:text-ink" : "text-zinc-400 hover:bg-zinc-900/[0.045]"
                }`}
                style={{ paddingLeft: (depth + 1) * 14 + 26 }}
              >
                <Icon name="file" className={`h-3.5 w-3.5 ${f.id === selectedId ? "text-brand-500" : "text-zinc-400/70"}`} />
                <span className="truncate">{f.path.split("/").pop()}</span>
                {f.is_modified && <span className="ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500 shadow-[0_0_0_3px_rgb(245_158_11/0.15)]" title="You changed this file" />}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  return <div className="px-2 pb-3 pt-1">{roots.map((r) => renderDir(r, 0))}</div>;
}
