import { Link } from "react-router-dom";

export const REPO_URL = "https://github.com/anirudhhhhdev/spendlens";

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer-inner">
        <span>SpendLens</span>
        <Link to="/privacy">Privacy</Link>
        <a href={REPO_URL} rel="noreferrer">Source code</a>
      </div>
    </footer>
  );
}
