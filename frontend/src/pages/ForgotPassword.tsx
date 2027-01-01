import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { AlertTriangle, Loader2, MailCheck } from "lucide-react";
import { api } from "../lib/api";
import { AuthPage } from "../components/AuthPage";

export default function ForgotPassword() {
  const [email, setEmail] = useState((useLocation().state as { email?: string } | null)?.email ?? "");
  const [off, setOff] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<number | null>(null); // minutes the link works
  const [error, setError] = useState<string | null>(null);

  // also wakes a sleeping server while the email is being typed
  useEffect(() => { api<{ password_reset: boolean }>("/api/auth/options").then((o) => setOff(!o.password_reset)).catch(() => undefined); }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setSent((await api<{ valid_minutes: number }>("/api/auth/forgot-password", { method: "POST", json: { email } })).valid_minutes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthPage>
      <h1>{sent ? "Check your email" : "Forgot your password?"}</h1>
      {off ? (
        <p style={{ marginTop: 12 }}>Password reset by email is not set up on this site yet.</p>
      ) : sent ? (
        <div className="notice ok" role="status" style={{ marginTop: 16 }}>
          <MailCheck aria-hidden />
          <span>If <b>{email}</b> has an account, a link is on its way. It works once, for {sent} minutes. Nothing there? Look in the spam folder.</span>
        </div>
      ) : (
        <>
          <p className="muted" style={{ marginTop: 6 }}>We'll email you a link to choose a new one.</p>
          <form onSubmit={submit}>
            <label className="field"><span>Email</span>
              <input className="input" name="email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            {error && <div className="notice error" role="alert"><AlertTriangle aria-hidden />{error}</div>}
            <button className="btn btn-primary" disabled={busy}>{busy && <Loader2 className="spin" aria-hidden />}Email me a link</button>
          </form>
        </>
      )}
      <div className="auth-switch"><Link to="/login">Back to sign in</Link></div>
    </AuthPage>
  );
}
