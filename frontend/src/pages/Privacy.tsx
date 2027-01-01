import { Link } from "react-router-dom";
import { Logo } from "../components/Logo";
import { Footer } from "../components/Footer";

export default function Privacy() {
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="wordmark" aria-label="SpendLens home"><Logo /><span className="wordmark-text">SpendLens</span></Link>
        </div>
      </header>
      <main className="page prose">
        <h1>Privacy</h1>
        <p className="muted">SpendLens is a student project, not a company. This page says what it keeps and where.</p>

        <h2>What is stored</h2>
        <ul>
          <li>Your name, your email and a bcrypt hash of your password. The password itself is never stored.</li>
          <li>The expenses, recurring expenses, budgets and category corrections you save.</li>
          <li>With a scanned expense, what the bill says about the shop (address, phone, GST number, bill number, taxes) and a
            fingerprint of the photo, which only serves to notice the same bill again. You see all of it before saving and can clear it.</li>
          <li>A smaller copy of each receipt photo, at most 250 kB. For a PDF bill, a picture of its first page.
            You can turn photo storage off in Settings.</li>
        </ul>

        <h2>What is not stored</h2>
        <ul>
          <li>Bank messages and statement files. They are read to make a draft and then dropped; only the rows you save are kept.</li>
          <li>Photos you don't save. They are deleted after about a day.</li>
          <li>The full text of a bill. It is shown to you for checking and then dropped.</li>
          <li>Card numbers or bank logins. The app never asks for them. A photo can show part of a card number, so cover it or turn photo storage off.</li>
        </ul>

        <h2>Who handles it</h2>
        <p>The website is served by Vercel, the server runs on Render and the database is MongoDB Atlas. They process requests
          for the app and keep their own technical logs, which can include your IP address. There are no ads, no analytics and no
          trackers. If you ask for a password reset, your email address and the link are sent through the email service
          Brevo. Receipts are read on the app's own server and are not sent to any AI service.</p>
        <p>Your sign-in is kept in this browser's storage until you sign out or it expires.</p>

        <h2>Your category corrections</h2>
        <p>When you change a suggested category, the app remembers it for that shop. The merchant and item names from that
          correction may also be used to improve the category model for everyone. Amounts and photos are not used for that.</p>

        <h2>Seeing and deleting your data</h2>
        <p>In Settings you can download everything as one file, sign out on all devices, or delete the account. Deleting removes
          your expenses, photos, budgets and corrections from the database at once and can't be undone.</p>

        <h2>The demo account</h2>
        <p>Everyone who presses "Try the demo" shares one account that resets automatically. Don't put real bills in it.</p>
      </main>
      <Footer />
    </>
  );
}
