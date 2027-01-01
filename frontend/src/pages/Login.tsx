import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AlertTriangle, CircleCheck, Loader2 } from "lucide-react";
import { useAuth } from "../lib/auth";
import { api } from "../lib/api";
import { AuthPage } from "../components/AuthPage";

export default function Login() {
  const { login, register, demo } = useAuth();
  const nav = useNavigate();
  const from = useLocation().state as { mode?: "register"; next?: string; notice?: string } | null;
  const [mode, setMode] = useState<"login" | "register">(from?.mode ?? "login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [reset, setReset] = useState<boolean | null>(null); // null: the server has not said yet
  useEffect(() => {
    let live = true;
    api<{ password_reset: boolean }>("/api/auth/options").then((o) => { if (live) setReset(o.password_reset); }).catch(() => undefined);
    return () => { live = false; };
  }, []);

  async function run(next: string, action: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      // as soon as the user is set, /login redirects to `next`
      nav("/login", { replace: true, state: { next } });
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (mode === "login") void run(from?.next ?? "/app", () => login(email, password));
    else void run("/app/scan", () => register(name, email, password));
  }

  return (
    <AuthPage>
      <h1>{mode === "login" ? "Sign in" : "Create your ledger"}</h1>
      <p className="muted" style={{ marginTop: 6 }}>
        {mode === "login" ? "Receipts in, categorised expenses out." : "Takes ten seconds. No card details, no bank linking."}
      </p>
      {from?.notice && mode === "login" && !error && <div className="notice ok" role="status" style={{ marginTop: 16 }}><CircleCheck aria-hidden />{from.notice}</div>}
      <form onSubmit={submit}>
        {mode === "register" && (
          <label className="field">
            <span>Your name</span>
            <input className="input" name="name" value={name} onChange={(e) => setName(e.target.value)} required maxLength={60} autoComplete="name" />
          </label>
        )}
        <label className="field">
          <span>Email</span>
          <input className="input" name="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
        </label>
        <label className="field">
          <span>Password {mode === "register" && <span className="conf">8–72 characters</span>}</span>
          <input className="input" name="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
            required minLength={mode === "register" ? 8 : 1} maxLength={mode === "register" ? 72 : 1024} autoComplete={mode === "login" ? "current-password" : "new-password"} />
        </label>
        {error && <div className="notice error" role="alert"><AlertTriangle aria-hidden />{error}</div>}
        <button className="btn btn-primary" type="submit" disabled={busy}>
          {busy && <Loader2 className="spin" aria-hidden />}
          {mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
      <div className="auth-switch">
        <button className="linklike" type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(null); }}>
          {mode === "login" ? "New here? Create an account" : "Have an account? Sign in"}
        </button>
        {mode === "login" && (
          <button className="linklike" type="button" disabled={busy} onClick={() => void run("/app", demo)}>
            Try the demo
          </button>
        )}
      </div>
      {mode === "login" && reset && <p style={{ marginTop: 16, fontSize: 14 }}><Link to="/forgot-password" state={{ email }}>Forgot your password?</Link></p>}
      {mode === "login" && reset === false && <p className="small muted" style={{ marginTop: 16 }}>There is no password reset by email yet, so keep your password somewhere safe.</p>}
      {mode === "register" && <p className="small muted" style={{ marginTop: 16 }}>What we store: <Link to="/privacy">privacy</Link>.</p>}
    </AuthPage>
  );
}
