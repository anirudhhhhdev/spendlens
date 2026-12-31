import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Download, Loader2 } from "lucide-react";
import { api, downloadFile } from "../lib/api";
import { useAuth, type User } from "../lib/auth";
import type { PhotoUsage } from "../lib/types";
import { useToast } from "../components/Toast";

const mb = (b: number) => `${(b / 1024 / 1024).toFixed(1)} MB`;
const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

function Storage() {
  const { user, update } = useAuth();
  const { notify } = useToast();
  const [use, setUse] = useState<PhotoUsage | null>(null);
  useEffect(() => { api<PhotoUsage>("/api/receipts/usage").then(setUse).catch(() => undefined); }, []);
  const share = use ? Math.min(100, (100 * use.bytes) / use.quota_bytes) : 0;

  async function keep(on: boolean) {
    try {
      update(await api<User>("/api/auth/me", { method: "PATCH", json: { keep_photos: on } }));
      notify(on ? "New receipt photos will be kept" : "New receipt photos will be deleted after saving");
    } catch (e) { notify(message(e), "error"); }
  }

  return (
    <section className="setting" aria-labelledby="s-photos">
      <h2 id="s-photos">Receipt photos</h2>
      {use && (
        <div data-testid="usage">
          <div className="bar-track" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share)} aria-label="Photo storage used">
            <div className={`bar-fill${share >= 90 ? " over" : ""}`} style={{ width: `${share}%` }} />
          </div>
          <p className="small muted num">{use.photos} photo{use.photos === 1 ? "" : "s"}, {mb(use.bytes)} of {mb(use.quota_bytes)} used</p>
          {share >= 90 && <p className="small">Almost full. Expenses still save, but without the photo. Delete old expenses or turn photos off.</p>}
        </div>
      )}
      <label className="check-line">
        <input type="checkbox" checked={user?.keep_photos ?? true} disabled={user?.is_demo} onChange={(e) => void keep(e.target.checked)} />
        <span>Keep the photo with each expense<br /><span className="small muted">Off: the photo is deleted as soon as you save. Photos you already have stay.</span></span>
      </label>
    </section>
  );
}

function Password() {
  const { user, update, logout } = useAuth();
  const { notify } = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function change(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ token: string; user: User }>("/api/auth/change-password", { method: "POST", json: { current_password: current, new_password: next } });
      update(r.user, r.token);
      setCurrent(""); setNext("");
      notify("Password changed. Other devices were signed out.");
    } catch (err) { setError(message(err)); } finally { setBusy(false); }
  }

  async function everywhere() {
    try { await api("/api/auth/logout-all", { method: "POST" }); logout(); } catch (e) { notify(message(e), "error"); }
  }

  return (
    <section className="setting" aria-labelledby="s-pass">
      <h2 id="s-pass">Password and devices</h2>
      <form onSubmit={change} className="setting-form">
        <input type="hidden" name="username" autoComplete="username" value={user?.email ?? ""} readOnly />
        <label className="field"><span>Current password</span>
          <input className="input" type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></label>
        <label className="field"><span>New password <span className="conf">8–72 characters</span></span>
          <input className="input" type="password" autoComplete="new-password" required minLength={8} maxLength={72} value={next} onChange={(e) => setNext(e.target.value)} /></label>
        {error && <div className="notice error" role="alert"><AlertTriangle aria-hidden />{error}</div>}
        <div className="button-row">
          <button className="btn btn-primary" disabled={busy}>{busy && <Loader2 className="spin" aria-hidden />}Change password</button>
          <button type="button" className="btn" onClick={everywhere}>Sign out on all devices</button>
        </div>
      </form>
    </section>
  );
}

function DeleteAccount() {
  const { logout } = useAuth();
  const { notify } = useToast();
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/auth/me", { method: "DELETE", json: { password, confirm: "DELETE" } });
      notify("Your account and all its data are deleted");
      logout();
    } catch (err) { setError(message(err)); setBusy(false); }
  }

  return (
    <section className="setting" aria-labelledby="s-del">
      <h2 id="s-del">Delete account</h2>
      <details>
        <summary>Delete my account and everything in it</summary>
        <form onSubmit={remove} className="setting-form">
          <p className="small">This removes your expenses, photos, budgets and corrections. It can't be undone, so download your data first if you may need it.</p>
          <label className="field"><span>Password</span>
            <input className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          <label className="field"><span>Type DELETE to confirm</span>
            <input className="input" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} /></label>
          {error && <div className="notice error" role="alert"><AlertTriangle aria-hidden />{error}</div>}
          <button className="btn btn-danger-solid" disabled={busy || typed !== "DELETE" || !password}>Delete my account</button>
        </form>
      </details>
    </section>
  );
}

export default function Settings() {
  const { user } = useAuth();
  const { notify } = useToast();
  const demo = Boolean(user?.is_demo);
  const exportAll = () => downloadFile("/api/auth/export", "spendlens-export.json").catch((e) => notify(message(e), "error"));
  return (
    <>
      <div className="page-head">
        <div><h1>Settings</h1><p className="muted">{user?.name}, {user?.email}</p></div>
      </div>
      <div className="settings">
        <Storage />
        <section className="setting" aria-labelledby="s-data">
          <h2 id="s-data">Your data</h2>
          <p className="small muted">Everything except the photos, as one JSON file. <Link to="/privacy">What we store</Link>.</p>
          <button className="btn" onClick={exportAll}><Download aria-hidden />Download my data</button>
        </section>
        {demo ? (
          <section className="setting"><h2>Password and account</h2>
            <p className="muted">The demo account is shared, so its password can't be changed and it can't be deleted.</p></section>
        ) : <><Password /><DeleteAccount /></>}
      </div>
    </>
  );
}
