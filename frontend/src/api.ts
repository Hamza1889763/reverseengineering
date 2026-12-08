export interface Job {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "partial" | "failed";
  progress: number;
  stage: string | null;
  error: string | null;
  log?: string;
  tool_runs?: { tool: string; version: string | null; command: string; exit_code: number | null; duration_ms: number | null }[];
}

export interface Project {
  id: string;
  name: string;
  original_filename: string;
  file_size: number;
  md5: string;
  sha1: string;
  sha256: string;
  file_format: string;
  app_type: string;
  architecture: string | null;
  status: "uploaded" | "queued" | "analyzing" | "ready" | "failed" | "unsupported";
  error: string | null;
  facts: Record<string, any>;
  created_at: string;
  job: Job | null;
}

export interface FileEntry {
  id: string;
  origin: string;
  path: string;
  size: number;
  language: string | null;
  is_text: boolean;
  fidelity: "decompiled" | "decoded_resource" | "generated" | "raw";
  is_modified: boolean;
}

export interface FileContent extends FileEntry {
  content: string | null;
  note?: string;
  showing_modified?: boolean;
}

export interface Explanation {
  cached: boolean;
  model: string;
  target: string;
  summary: string;
  observations: { text: string; lines: number[] }[];
  inferences: { text: string; confidence: "low" | "medium" | "high" }[];
  symbols: { name: string; kind: string; line: number; explanation: string }[];
  dependencies: string[];
}

export interface SearchResult {
  results: { id: string; origin: string; path: string; matches: { line: number; text: string }[] }[];
  files_scanned: number;
  truncated: boolean;
}

export interface Build {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  error: string | null;
  included_edits: number;
  excluded_edits: string[];
  artifact_name: string | null;
  artifact_size: number | null;
  artifact_sha256: string | null;
  signer: string | null;
  created_at: string | null;
  finished_at: string | null;
  progress: number | null;
  stage: string | null;
  log: string | null;
}

export interface Reconstruction {
  id: string;
  target_language: string;
  language_label: string | null;
  instructions: string | null;
  status: "queued" | "running" | "succeeded" | "partial" | "failed" | "cancelling" | "cancelled";
  error: string | null;
  model: string | null;
  files_total: number;
  files_done: number;
  files_failed: string[];
  overview: string | null;
  target_stack: string | null;
  build_instructions: string | null;
  assumptions: string[];
  not_reconstructed: string[];
  files: { path: string; purpose: string; sources: string[] }[];
  created_at: string | null;
  finished_at: string | null;
  progress: number | null;
  stage: string | null;
}

export interface Capabilities {
  reconstruct: { languages: Record<string, string>; ai_configured: boolean; ai_provider: "claude" | "gemini" | null };
  rebuild: Record<string, string[]>;
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: "user" | "admin";
}

/** Called when any request comes back 401 (session missing/expired). Set by AuthProvider. */
export let onUnauthorized: () => void = () => {};
export const setOnUnauthorized = (fn: () => void) => { onUnauthorized = fn; };

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, { credentials: "same-origin", ...init });
  if (r.status === 401 && !url.startsWith("/api/auth/")) onUnauthorized();
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const body = await r.json();
      if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not json */
    }
    throw new Error(msg);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

const json = (body: unknown, method = "POST"): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  me: () => req<User>("/api/auth/me"),
  login: (email: string, password: string) => req<User>("/api/auth/login", json({ email, password })),
  register: (name: string, email: string, password: string) =>
    req<User>("/api/auth/register", json({ name, email, password })),
  logout: () => req<void>("/api/auth/logout", { method: "POST" }),
  logoutAll: () => req<void>("/api/auth/logout-all", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) =>
    req<{ ok: boolean }>("/api/auth/password", json({ current_password, new_password })),

  listProjects: () => req<Project[]>("/api/projects"),
  getProject: (id: string) => req<Project>(`/api/projects/${id}`),
  deleteProject: (id: string) => req<void>(`/api/projects/${id}`, { method: "DELETE" }),
  reanalyze: (id: string) => req<Project>(`/api/projects/${id}/reanalyze`, { method: "POST" }),
  tree: (id: string) => req<FileEntry[]>(`/api/projects/${id}/tree`),
  file: (id: string, fid: string, version: "current" | "original" = "current") =>
    req<FileContent>(`/api/projects/${id}/files/${fid}?version=${version}`),
  save: (id: string, fid: string, content: string) =>
    req<{ ok: boolean }>(`/api/projects/${id}/files/${fid}`, json({ content }, "PUT")),
  revert: (id: string, fid: string) => req<{ ok: boolean }>(`/api/projects/${id}/files/${fid}/revert`, { method: "POST" }),
  search: (id: string, q: string, regex: boolean) =>
    req<SearchResult>(`/api/projects/${id}/search?q=${encodeURIComponent(q)}&regex=${regex}`),
  explain: (id: string, body: Record<string, unknown>) => req<Explanation>(`/api/projects/${id}/explain`, json(body)),
  builds: (id: string) => req<Build[]>(`/api/projects/${id}/builds`),
  rebuild: (id: string) => req<Build>(`/api/projects/${id}/rebuild`, { method: "POST" }),
  buildDownloadUrl: (id: string, bid: string) => `/api/projects/${id}/builds/${bid}/download`,
  exportUrl: (id: string, kind: "upload" | "extracted" | "workspace" | "modified" | "reconstructed" | "package") =>
    `/api/projects/${id}/export/${kind}`,
  reportUrl: (id: string, format: "html" | "md", download = false) =>
    `/api/projects/${id}/report?format=${format}${download ? "&download=true" : ""}`,
  capabilities: () => req<Capabilities>("/api/capabilities"),
  reconstructions: (id: string) => req<Reconstruction[]>(`/api/projects/${id}/reconstructions`),
  startReconstruction: (id: string, target_language: string, instructions: string, replace_existing: boolean) =>
    req<Reconstruction>(`/api/projects/${id}/reconstructions`, json({ target_language, instructions, replace_existing })),
  cancelReconstruction: (id: string, rid: string) =>
    req<{ status: string }>(`/api/projects/${id}/reconstructions/${rid}/cancel`, { method: "POST" }),

  upload(file: File, attested: boolean, onProgress: (pct: number) => void): Promise<Project> {
    // XHR so we can show upload progress for large files
    return new Promise((resolve, reject) => {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("ownership_attested", String(attested));
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/projects");
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((100 * e.loaded) / e.total));
      xhr.onload = () => {
        let body: any = null;
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          /* ignore */
        }
        if (xhr.status === 401) onUnauthorized();
        if (xhr.status >= 200 && xhr.status < 300) resolve(body);
        else reject(new Error(body?.detail ?? `Upload failed (${xhr.status})`));
      };
      xhr.onerror = () => reject(new Error("Network error during upload"));
      xhr.send(fd);
    });
  },
};

export const fmtBytes = (n: number) =>
  n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;
