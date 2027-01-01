import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo } from "./Logo";

/** The frame of the pages for people who are not signed in: sign in, sign up, forgotten password. */
export function AuthPage({ children }: { children: ReactNode }) {
  return (
    <div className="auth">
      <aside className="auth-side">
        <Link to="/" className="wordmark" aria-label="SpendLens home">
          <Logo light />
          <span className="wordmark-text">SpendLens</span>
        </Link>
        <blockquote>Photograph the bill. Check two numbers. Know where the month went.</blockquote>
        <div className="auth-sample" aria-hidden>
          <div className="line"><span>DMart · Groceries</span><span>₹1,284.00</span></div>
          <div className="line"><span>Indian Oil · Fuel</span><span>₹750.00</span></div>
          <div className="line"><span>Apollo Pharmacy · Health</span><span>₹184.00</span></div>
        </div>
      </aside>
      <main className="auth-main"><div className="auth-card">{children}</div></main>
    </div>
  );
}
