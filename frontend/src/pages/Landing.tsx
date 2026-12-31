import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { AlertTriangle, Loader2, Play } from "lucide-react";
import { useAuth } from "../lib/auth";
import { Logo } from "../components/Logo";
import { Footer } from "../components/Footer";

const STEPS = [
  { title: "Photograph the bill", text: "Or upload the PDF from Swiggy, Amazon or your electricity board. No bill? Paste the bank SMS or import a statement." },
  { title: "Check what it read", text: "Shop, date, total and GST are filled in for you. Anything the app is unsure about is marked in orange." },
  { title: "See where the month went", text: "Spending by category against last month, budgets that warn you early, and amounts that are unusual for you." },
];

export default function Landing() {
  const { user, loading, demo } = useAuth();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (user || loading) return <Navigate to="/app" replace />;

  async function tryDemo() {
    setBusy(true);
    setError(null);
    try {
      await demo();
      nav("/app");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not open the demo");
      setBusy(false);
    }
  }

  return (
    <div className="landing">
      <header className="landing-top">
        <span className="wordmark"><Logo /><span className="wordmark-text">SpendLens</span></span>
        <Link to="/login" className="btn btn-ghost">Sign in</Link>
      </header>
      <main>
        <section className="pitch">
          <div>
            <h1>Photograph the bill. Know where the month went.</h1>
            <p className="lede">SpendLens reads printed Indian bills, sorts them into categories and keeps your monthly budget honest. Free, in rupees.</p>
            <div className="cta">
              <button className="btn btn-primary btn-lg" onClick={tryDemo} disabled={busy}>
                {busy ? <Loader2 className="spin" aria-hidden /> : <Play aria-hidden />}{busy ? "Opening the demo…" : "Try the demo"}
              </button>
              <Link className="btn btn-lg" to="/login" state={{ mode: "register" }}>Sign up</Link>
            </div>
            <p className="small muted">The demo needs no account. Its expenses are made up.</p>
            {error && <div className="notice error" role="alert"><AlertTriangle aria-hidden />{error}</div>}
          </div>
          <figure className="pitch-shot">
            <img src="/demo.gif" width={880} height={550}
              alt="A bill is uploaded, SpendLens fills in the shop, date and total, and the month's overview updates." />
            <figcaption className="small muted">The real app reading a computer-generated sample bill.</figcaption>
          </figure>
        </section>

        <section aria-labelledby="how">
          <h2 id="how">How it works</h2>
          <ol className="how">
            {STEPS.map((s) => <li key={s.title}><h3>{s.title}</h3><p>{s.text}</p></li>)}
          </ol>
        </section>

        <section className="honest" aria-labelledby="honest">
          <h2 id="honest">How well does it read?</h2>
          <div>
            <p>Not perfectly, so you always check before saving. On 200 real receipts from a public test set it got the exact
              total on 60.5% and the date on 77%. Flat, sharp, well-lit photos do best.</p>
            <p className="muted">Those receipts are Malaysian; there is no public set of Indian bills to test on. It reads English
              print only and works in rupees only. The server is free and sleeps when idle, so the first visit can take up to a minute.</p>
          </div>
        </section>
      </main>
      <Footer />
    </div>
  );
}
