import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Icon, Notice, fieldCls } from "./ui";

export default function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  if (!user) return null;
  const initials = user.name.split(/\s+/).map((s) => s[0]).join("").slice(0, 2).toUpperCase();

  async function changePw(e: FormEvent) {
    e.preventDefault();
    if (next.length < 10) return setMsg({ ok: false, text: "New password must be at least 10 characters." });
    try {
      await api.changePassword(cur, next);
      setMsg({ ok: true, text: "Password changed. Other devices were signed out." });
      setCur(""); setNext("");
    } catch (err: any) {
      setMsg({ ok: false, text: err.message });
    }
  }

  const item = "flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-[13.5px] font-medium text-zinc-700 transition hover:bg-zinc-900/[0.04] hover:text-ink";

  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} title={user.email}
        className="flex items-center gap-2 rounded-full border border-transparent py-1 pl-1 pr-2.5 transition hover:border-zinc-200 hover:bg-white hover:shadow-soft">
        <span className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-zinc-700 to-ink text-[11.5px] font-semibold tracking-wide text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.15)]">
          {initials || "?"}
        </span>
        <span className="hidden max-w-32 truncate text-[13.5px] font-medium text-zinc-700 md:inline">{user.name}</span>
        <Icon name="chevronDown" className="hidden h-3.5 w-3.5 text-zinc-400 md:block" />
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => { setOpen(false); setPwOpen(false); }} />
          <div className="animate-fade-in absolute right-0 z-50 mt-2 w-72 origin-top-right rounded-2xl bg-white/95 p-1.5 shadow-pop backdrop-blur-xl">
            <div className="flex items-center gap-3 px-2.5 py-2.5">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-gradient-to-br from-zinc-700 to-ink text-[13px] font-semibold text-white">{initials || "?"}</span>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 truncate text-[14px] font-semibold text-ink">{user.name}{user.role === "admin" && <span className="rounded-md bg-brand-50 px-1.5 py-px text-[10.5px] font-semibold text-brand-700">Admin</span>}</div>
                <div className="truncate text-[12.5px] text-zinc-500">{user.email}</div>
              </div>
            </div>
            <div className="mx-2 my-1.5 border-t border-zinc-100" />
            <button className={item} onClick={() => { setPwOpen(!pwOpen); setMsg(null); }}>
              <Icon name="key" className="h-4 w-4 text-zinc-400" /> Change password
            </button>
            {pwOpen && (
              <form onSubmit={changePw} className="space-y-2 px-2.5 pb-2 pt-1">
                <input className={fieldCls} type="password" placeholder="Current password" value={cur}
                  onChange={(e) => setCur(e.target.value)} autoComplete="current-password" required />
                <input className={fieldCls} type="password" placeholder="New password (10+ characters)" value={next}
                  onChange={(e) => setNext(e.target.value)} autoComplete="new-password" required />
                {msg && <Notice tone={msg.ok ? "success" : "error"}>{msg.text}</Notice>}
                <button className="h-9 w-full rounded-[10px] bg-ink text-[13.5px] font-medium text-white transition hover:bg-zinc-800">
                  Update password
                </button>
              </form>
            )}
            <button className={item} onClick={() => api.logoutAll().finally(logout)}>
              <Icon name="shield" className="h-4 w-4 text-zinc-400" /> Sign out on all devices
            </button>
            <div className="mx-2 my-1.5 border-t border-zinc-100" />
            <button className={item} onClick={logout}>
              <Icon name="logout" className="h-4 w-4 text-zinc-400" /> Sign out
            </button>
          </div>
        </>
      )}
    </div>
  );
}
