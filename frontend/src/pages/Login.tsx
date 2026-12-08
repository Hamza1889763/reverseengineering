import { useState, type FormEvent, type ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Icon, Logo, Notice, Spinner, fieldCls } from "../components/ui";

export default function Login() {
  const { user, login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";

  if (user) return <Navigate to={from} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (mode === "register" && password.length < 10) return setError("Password must be at least 10 characters.");
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else await register(name, email, password);
      navigate(from, { replace: true });
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const switchMode = () => { setMode(mode === "login" ? "register" : "login"); setError(null); };

  return (
    <div className="grid min-h-full bg-white lg:h-full lg:grid-cols-[1.08fr_1fr]">
      <Showcase />

      {/* ------------------------------------------------ form */}
      <div className="relative flex flex-col overflow-y-auto px-6 py-8 sm:px-12">
        <div className="flex items-center justify-between">
          <div className="lg:invisible"><Logo /></div>
          <button onClick={switchMode} className="rounded-lg px-3 py-1.5 text-[13px] font-medium text-zinc-500 transition hover:bg-zinc-100 hover:text-ink">
            {mode === "login" ? "Create account" : "Sign in"}
          </button>
        </div>

        <div className="flex flex-1 items-center justify-center py-10">
          <div key={mode} className="w-full max-w-[380px] animate-fade-up">
            <div className="mb-8 space-y-2">
              <h1 className="font-display text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">
                {mode === "login" ? "Welcome back" : "Create your account"}
              </h1>
              <p className="text-[15px] text-zinc-500">
                {mode === "login" ? "Sign in to pick up where you left off." : "Start exploring apps in under a minute."}
              </p>
            </div>

            <form onSubmit={submit} className="space-y-4">
              {mode === "register" && (
                <Field label="Full name">
                  <input className={fieldCls} value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name"
                    placeholder="Ada Lovelace" autoFocus />
                </Field>
              )}
              <Field label="Email">
                <input className={fieldCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required
                  autoComplete="email" placeholder="you@company.com" autoFocus={mode === "login"} />
              </Field>
              <Field label="Password" hint={mode === "register" ? "10+ characters" : undefined}>
                <div className="relative">
                  <input className={`${fieldCls} pr-16`} type={showPw ? "text" : "password"} value={password}
                    onChange={(e) => setPassword(e.target.value)} required
                    autoComplete={mode === "login" ? "current-password" : "new-password"} placeholder="••••••••••" />
                  <button type="button" onClick={() => setShowPw(!showPw)}
                    className="absolute inset-y-0 right-2 my-auto h-7 rounded-md px-2 text-[12px] font-medium text-zinc-500 hover:bg-zinc-100 hover:text-ink">
                    {showPw ? "Hide" : "Show"}
                  </button>
                </div>
              </Field>

              {error && <Notice tone="error">{error}</Notice>}

              <button disabled={busy}
                className="group mt-2 flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-ink text-[14.5px] font-medium text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.14),0_1px_2px_rgb(0_0_0/0.24),0_8px_20px_-8px_rgb(13_13_20/0.55)] transition hover:bg-zinc-800 active:translate-y-px disabled:opacity-60">
                {busy ? <Spinner light /> : null}
                {busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account"}
                {!busy && <Icon name="arrowRight" className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />}
              </button>
            </form>

            <p className="mt-6 text-center text-[13.5px] text-zinc-500">
              {mode === "login" ? "New to RE Studio? " : "Already have an account? "}
              <button type="button" onClick={switchMode} className="font-medium text-ink underline decoration-zinc-300 underline-offset-4 transition hover:decoration-ink">
                {mode === "login" ? "Create an account" : "Sign in"}
              </button>
            </p>
          </div>
        </div>

        <p className="flex items-center justify-center gap-1.5 text-center text-[12px] text-zinc-400">
          <Icon name="shield" className="h-3.5 w-3.5" />
          Only analyse software you own or are authorised to inspect.
        </p>
      </div>
    </div>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="flex items-baseline justify-between text-[13px] font-medium text-zinc-700">
        {label}
        {hint && <span className="text-[12px] font-normal text-zinc-400">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

/* ------------------------------------------------------------------ left: product showcase */

const C = { k: "text-[#c792ea]", t: "text-[#82aaff]", s: "text-[#c3e88d]", n: "text-[#f78c6c]", c: "text-white/35", p: "text-white/80" };
const CODE: [string, string][][] = [
  [[C.c, "// recovered from classes.dex"]],
  [[C.k, "public final class "], [C.t, "PinHasher"], [C.p, " {"]],
  [[C.k, "  private static final int "], [C.p, "ITERATIONS = "], [C.n, "12000"], [C.p, ";"]],
  [[C.k, "  public static "], [C.t, "String"], [C.p, " hash("], [C.t, "String"], [C.p, " pin, "], [C.t, "String"], [C.p, " salt) {"]],
  [[C.p, "    PBEKeySpec spec = "], [C.k, "new "], [C.t, "PBEKeySpec"], [C.p, "(pin.toCharArray(),"]],
  [[C.p, "        Base64.decode(salt, "], [C.n, "2"], [C.p, "), ITERATIONS, "], [C.n, "256"], [C.p, ");"]],
  [[C.k, "    return "], [C.p, "encode(SecretKeyFactory"]],
  [[C.p, "        .getInstance("], [C.s, "\"PBKDF2WithHmacSHA1\""], [C.p, ")…"]],
  [[C.p, "  }"]],
];

function Showcase() {
  return (
    <div className="relative hidden overflow-hidden bg-ink px-10 py-9 text-white lg:flex lg:flex-col xl:px-14 xl:py-12">
      {/* atmosphere */}
      <div className="pointer-events-none absolute inset-0 bg-dots-light [mask-image:radial-gradient(ellipse_at_30%_40%,#000_20%,transparent_75%)]" />
      <div className="pointer-events-none absolute -left-32 -top-40 h-[520px] w-[520px] rounded-full bg-brand-600/40 blur-[120px]" />
      <div className="pointer-events-none absolute -bottom-48 right-[-120px] h-[460px] w-[460px] rounded-full bg-fuchsia-500/25 blur-[120px]" />
      <div className="pointer-events-none absolute right-1/3 top-1/3 h-[260px] w-[260px] rounded-full bg-sky-400/10 blur-[90px]" />

      <div className="relative"><Logo light /></div>

      <div className="relative mt-[6vh] max-w-[520px] space-y-5">
        <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-[12px] font-medium text-white/70 backdrop-blur">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_2px_rgb(52_211_153/0.6)]" />
          AI-powered reverse engineering
        </div>
        <h2 className="font-display text-[40px] font-semibold leading-[1.05] tracking-[-0.035em] xl:text-[50px]">
          Read any app like it’s{" "}
          <span className="bg-gradient-to-r from-brand-300 via-fuchsia-300 to-sky-300 bg-clip-text text-transparent">open source.</span>
        </h2>
        <p className="max-w-[440px] text-[16px] leading-relaxed text-white/60">
          Drop in an APK or EXE. Get the full code, plain-English explanations of every file, and a rebuilt project in the language you choose.
        </p>
      </div>

      {/* product preview */}
      <div className="relative mt-[5vh] min-h-0 flex-1">
        <div className="relative max-w-[540px] animate-float">
          <div className="overflow-hidden rounded-2xl border border-white/10 bg-[#13131d]/90 shadow-[0_40px_80px_-20px_rgb(0_0_0/0.7)] backdrop-blur-xl">
            <div className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3">
              <span className="h-2.5 w-2.5 rounded-full bg-white/15" /><span className="h-2.5 w-2.5 rounded-full bg-white/15" /><span className="h-2.5 w-2.5 rounded-full bg-white/15" />
              <span className="ml-3 rounded-md bg-white/[0.06] px-2 py-0.5 font-mono text-[11px] text-white/60">security/PinHasher.java</span>
            </div>
            <pre className="px-4 py-4 font-mono text-[12px] leading-[1.75]">
              {CODE.map((line, i) => (
                <div key={i} className="flex">
                  <span className="mr-4 w-4 select-none text-right text-white/20">{i + 1}</span>
                  <span>{line.map(([cls, txt], j) => <span key={j} className={cls}>{txt}</span>)}</span>
                </div>
              ))}
            </pre>
          </div>

          <div className="absolute -bottom-8 -right-4 w-[290px] rounded-2xl border border-white/60 bg-white p-4 text-zinc-800 shadow-[0_30px_60px_-15px_rgb(0_0_0/0.6)] xl:-right-10">
            <div className="flex items-center gap-2 text-[12px] font-semibold text-ink">
              <span className="grid h-6 w-6 place-items-center rounded-md bg-ai text-white"><Icon name="sparkles" className="h-3.5 w-3.5" /></span>
              AI explanation
            </div>
            <p className="mt-2 text-[12.5px] leading-relaxed text-zinc-600">
              Turns the user’s PIN into a salted <b className="font-semibold text-ink">PBKDF2</b> hash, so the real PIN is never stored on the device.
            </p>
            <div className="mt-3 flex gap-1.5">
              <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 text-[10.5px] font-medium text-emerald-700">verified</span>
              <span className="rounded-md bg-brand-50 px-1.5 py-0.5 font-mono text-[10.5px] text-brand-700">line 5</span>
            </div>
          </div>
        </div>
      </div>

      <div className="relative mt-12 grid shrink-0 grid-cols-3 gap-6 border-t [@media(max-height:860px)]:hidden border-white/[0.08] pt-6 text-[12.5px]">
        {[
          ["cpu", "JADX · Ghidra · ILSpy", "Industry-grade decompilers"],
          ["sparkles", "Explained by AI", "Facts kept apart from guesses"],
          ["lock", "Sandboxed", "Uploads are never executed"],
        ].map(([icon, title, sub]) => (
          <div key={title} className="space-y-1">
            <div className="flex items-center gap-1.5 font-medium text-white/85"><Icon name={icon} className="h-3.5 w-3.5 text-brand-300" />{title}</div>
            <div className="text-white/45">{sub}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
