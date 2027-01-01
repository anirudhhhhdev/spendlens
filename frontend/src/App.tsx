import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, Link, useLocation } from "react-router-dom";
import { ChartColumn, LayoutGrid, ScanLine, BookOpen, PiggyBank, LogOut, Loader2, FlaskConical, Info, Settings as Gear } from "lucide-react";
import { useAuth } from "./lib/auth";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Privacy from "./pages/Privacy";
import { Logo } from "./components/Logo";
import { Footer } from "./components/Footer";
import { WakeBanner } from "./components/WakeBanner";

// visitors of the public page do not download the app itself
const ForgotPassword = lazy(() => import("./pages/ForgotPassword"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const Overview = lazy(() => import("./pages/Overview"));
const Scan = lazy(() => import("./pages/Scan"));
const Expenses = lazy(() => import("./pages/Expenses"));
const Import = lazy(() => import("./pages/Import"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Recurring = lazy(() => import("./pages/Recurring"));
const Budgets = lazy(() => import("./pages/Budgets"));
const Models = lazy(() => import("./pages/Models"));
const Settings = lazy(() => import("./pages/Settings"));

const Loading = () => <div className="page loading" role="status"><Loader2 className="spin" aria-hidden /> Loading…</div>;

function Shell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  return (
    <>
      <a className="skip" href="#content">Skip to content</a>
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/app" className="wordmark" aria-label="SpendLens home">
            <Logo />
            <span className="wordmark-text">SpendLens</span>
          </Link>
          <nav className="nav" aria-label="Main">
            <NavLink to="/app" end><LayoutGrid aria-hidden />Overview</NavLink>
            <NavLink to="/app/scan"><ScanLine aria-hidden />Scan</NavLink>
            <NavLink to="/app/expenses"><BookOpen aria-hidden />Expenses</NavLink>
            <NavLink to="/app/analytics"><ChartColumn aria-hidden />Analytics</NavLink>
            <NavLink to="/app/budgets"><PiggyBank aria-hidden />Budgets</NavLink>
            <NavLink to="/app/models"><FlaskConical aria-hidden />Models</NavLink>
          </nav>
          <div className="topbar-user">
            <Link className="btn btn-ghost btn-sm" to="/app/settings" aria-label={`Settings, ${user?.name ?? ""}`} title="Settings">
              <Gear aria-hidden /> <span className="who">{user?.name}</span>
            </Link>
            <button className="btn btn-ghost btn-sm" onClick={logout} title="Sign out" aria-label="Sign out">
              <LogOut aria-hidden /> <span className="hide-sm">Sign out</span>
            </button>
          </div>
        </div>
        {user?.is_demo && (
          <p className="demo-strip" role="note">
            <Info aria-hidden />
            <span><b>Demo account – resets automatically.</b> The expenses are generated, not real purchases. Anyone can open it, so don't add your own bills.</span>
          </p>
        )}
      </header>
      <main className="page" id="content" tabIndex={-1}>{children}</main>
      <Footer />
    </>
  );
}

function AfterLogin() {
  const next = (useLocation().state as { next?: string } | null)?.next;
  return <Navigate to={next ?? "/app"} replace />;
}

function Unreachable() {
  const { retry, logout } = useAuth();
  return (
    <main className="page">
      <div className="empty">
        <h1>We couldn't reach the server</h1>
        <p style={{ margin: "8px 0 16px" }}>You're still signed in. This is usually over in a minute.</p>
        <button className="btn btn-primary" onClick={retry}>Try again</button>{" "}
        <button className="btn btn-ghost" onClick={logout}>Sign out</button>
      </div>
    </main>
  );
}

/** Links from before the app moved under /app (bookmarks, the old README). */
const OLD_PATHS = ["scan", "expenses", "budgets", "models"];

function SignedIn() {
  const { user, loading, unreachable } = useAuth();
  const { pathname } = useLocation();
  if (loading) return <Loading />;
  if (unreachable) return <Unreachable />;
  if (!user) return <Navigate to="/login" replace state={{ next: pathname }} />;
  return (
    <Shell>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route index element={<Overview />} />
          <Route path="scan" element={<Scan />} />
          <Route path="expenses" element={<Expenses />} />
          <Route path="import" element={<Import />} />
          <Route path="recurring" element={<Recurring />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="budgets" element={<Budgets />} />
          <Route path="models" element={<Models />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/app" replace />} />
        </Routes>
      </Suspense>
    </Shell>
  );
}

export default function App() {
  const { user } = useAuth();
  return (
    <>
      <WakeBanner />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/login" element={user ? <AfterLogin /> : <Login />} />
        <Route path="/forgot-password" element={<Suspense fallback={<Loading />}><ForgotPassword /></Suspense>} />
        <Route path="/reset-password" element={<Suspense fallback={<Loading />}><ResetPassword /></Suspense>} />
        <Route path="/app/*" element={<SignedIn />} />
        {OLD_PATHS.map((p) => <Route key={p} path={`/${p}`} element={<Navigate to={`/app/${p}`} replace />} />)}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
