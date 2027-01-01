import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertTriangle, Loader2 } from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { AuthPage } from "../components/AuthPage";

/** Opened from the email. The token stands after "#", so it never reaches a server log. */
export default function ResetPassword() {
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "");
  const { logout } = useAuth();
  const nav = useNavigate();
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // and it does not stay in the address bar or the browser history
  useEffect(() => { window.history.replaceState(window.history.state, "", window.location.pathname); }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password !== again) return setError("The two passwords are not the same.");
    setBusy(true);
    setError(null);
    try {
      await api("/api/auth/reset-password", { method: "POST", json: { token, new_password: password } });
      logout(); // this browser's old session ended too
      nav("/login", { replace: true, state: { notice: "Your password is changed. Sign in with the new one." } });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
      setBusy(false);
    }
  }

  return (
    <AuthPage>
      <h1>Choose a new password</h1>
      {token ? (
        <>
          <p className="muted" style={{ marginTop: 6 }}>All devices will be signed out.</p>
          <form onSubmit={submit}>
            <label className="field"><span>New password <span className="conf">8–72 characters</span></span>
              <input className="input" type="password" autoComplete="new-password" required minLength={8} maxLength={72} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            <label className="field"><span>The same password again</span>
              <input className="input" type="password" autoComplete="new-password" required value={again} onChange={(e) => setAgain(e.target.value)} /></label>
            {error && <div className="notice error" role="alert"><AlertTriangle aria-hidden />{error}</div>}
            <button className="btn btn-primary" disabled={busy}>{busy && <Loader2 className="spin" aria-hidden />}Save new password</button>
          </form>
        </>
      ) : <p style={{ marginTop: 12 }}>This link is not complete. Open it from the email again, or ask for a new one.</p>}
      <div className="auth-switch"><Link to="/forgot-password">Ask for a new link</Link><Link to="/login">Back to sign in</Link></div>
    </AuthPage>
  );
}
