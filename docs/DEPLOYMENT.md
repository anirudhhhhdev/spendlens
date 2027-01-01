# Deployment

```text
browser → Vercel (website) → /api/* is passed on → Render (API in Docker) → MongoDB Atlas (database)
```

| part | where |
|---|---|
| Website | <https://spendlens-anirudh-ed2c.vercel.app>, Vercel project `spendlens`, folder `frontend` |
| API | <https://spendlens-api-kcqz.onrender.com/api/health>, Render service `spendlens-api`, folder `backend` |
| Database | MongoDB Atlas, free M0 cluster, database `spendlens` |
| Code | <https://github.com/anirudhhhhdev/spendlens>, branch `main` |

Every push to `main` publishes the website, and the API when `backend/` changed. **Merging is deploying.**

## Fix: the API does not start, log says `bad auth : authentication failed`

The password inside Render's `MONGO_URI` does not match the Atlas database user.

**It worked and broke again soon after?** Then another app probably uses the same database user: a new password for that app locks
SpendLens out. Give SpendLens its own user (next section) and leave the shared one alone.

1. Open <https://cloud.mongodb.com>, choose the project, then **Database Access** (under *Security*).
2. Next to the database user click **Edit → Edit Password → Autogenerate Secure Password → Copy**, then **Update User**.
   No user there? Create one as in the next section.
3. **Clusters → Connect → Drivers**. Copy the text starting with `mongodb+srv://` and replace `<db_password>` with the
   copied password.
4. Open <https://dashboard.render.com>, click **spendlens-api → Environment**, edit `MONGO_URI`, paste, and choose
   **Save, rebuild, and deploy**.
5. After a few minutes open <https://spendlens-api-kcqz.onrender.com/api/health>. It must say `"status":"ok"`.

Never paste that text into a chat, an issue or a file in the project: it contains the password.

## Give the database user only the rights it needs

A leaked "admin" password would open every database in the cluster. The app only needs its own.

1. Atlas → **Database Access → Add New Database User**. Method *Password*, username `spendlens-app`,
   **Autogenerate Secure Password**, copy it.
2. Under *Database User Privileges* open **Specific Privileges → Add Specific Privilege**: role `readWrite`,
   database `spendlens`, collection empty. Do not pick a built-in role such as *Atlas admin*.
3. **Add User**, then put this user into `MONGO_URI` (steps 3 to 5 above).
4. When the health check says `ok`, delete the old user, if no other project uses it.

`readWrite` is enough for everything the app does, including creating indexes, photos and the scripts below.

**Limit who may connect.** Atlas → **Network Access** probably allows `0.0.0.0/0`, which is everybody.

1. Render → **spendlens-api → Connect** (top right) **→ Outbound**. Copy each address range.
2. Atlas → **Network Access → Add IP Address**: add each range, and your own computer if you run the scripts below.
3. Check the health page. Only when it says `ok`, delete the `0.0.0.0/0` entry. If it fails, add the entry back.

These ranges are shared by all Render customers in the region, so the password still matters. Render workspaces created
before 23 January 2022 have no fixed ranges in Oregon; there, keep `0.0.0.0/0`.

## Convert amounts to whole paise (once)

New expenses are stored as whole paise. The app reads old and new ones, so **deploy first and convert afterwards**, or
never: nothing breaks. In PowerShell:

```powershell
cd backend; .venv\Scripts\Activate.ps1
$env:MONGO_URI = Read-Host "Paste the Atlas connection string"
$env:MONGO_DB  = "spendlens"
mongodump --uri $env:MONGO_URI --db spendlens --out backup    # needs MongoDB Database Tools
python -m scripts.migrate_money                               # only shows what would change
python -m scripts.migrate_money --apply                       # changes it and compares the totals
Remove-Item Env:MONGO_URI
```

It can be stopped and started again. It ends with an error if a total differs. Keep `backup` out of Git and
delete it when everything is fine.

**How full is the free database (512 MB)?** `python -m scripts.storage_report` with the same two variables. It only reads.

## From zero

1. **Atlas:** create a free M0 cluster and a user as above.
2. **Render:** *New → Blueprint*, choose the repository; `render.yaml` describes the service. Fill in `MONGO_URI` and
   `CORS_ORIGINS` (the website's address). `JWT_SECRET` is generated.
3. **Vercel:** *Add New → Project*, import the repository, **Root Directory** `frontend`, Deploy. No variables needed.
4. If Render gives another address, change it in `frontend/vercel.json`.

All settings: [SETUP.md](SETUP.md#settings).

## Password reset emails

Render's free plan blocks the ordinary mail ports, so the app uses the HTTPS API of [Brevo](https://www.brevo.com). Its free plan
allows 300 emails a day (checked 2027-01-01); the app stops at 120 links a day.

1. Create a free Brevo account.
2. **Settings → Senders**: add the address the emails should come from and confirm it with the code Brevo sends you.
3. **Settings → SMTP & API → API keys**: create a key. Brevo shows it only once. Do not put it in a file, a chat or GitHub.
4. Render → *spendlens-api* → **Environment**: add `BREVO_API_KEY` (the key), `MAIL_FROM` (the confirmed address) and
   `SITE_URL` (`https://spendlens-anirudh-ed2c.vercel.app`), then save. Render restarts the API.
5. Sign out, choose *Forgot your password?* and check that the email arrives, also in the spam folder.

If no email arrives, look in the Render log for `email not sent`. `401` means a wrong key or an address Brevo does not accept:
after 30 days Brevo can start to refuse server addresses it has not seen before, and Render sends from more than one. Turn that off under
**Settings → Security → Authorized IPs**.

## Check that both services use the right repository

- Vercel → project *spendlens* → **Settings → Git**: `anirudhhhhdev/spendlens`, production branch `main`.
- Render → *spendlens-api* → **Settings → Build & Deploy**: the same repository and branch.

GitHub still forwards the old name `anirudhleetcode-max/spendlens`, so an old entry works. Reconnect if it shows the old
name: forwarding ends if somebody creates a repository under it.

## Go back to the previous version

Render → *spendlens-api* → **Events** → **Rollback** next to an earlier deploy. Vercel → **Deployments** → **⋯** next to an
earlier one → **Instant Rollback**. After converting to paise do not go back to a version from before December 2026: it
cannot read the new amounts.

## Free plan facts

- The API sleeps after about 15 minutes without visitors. A cold start was timed at 37.7 s on 2026-12-19.
- Memory limit 512 MB; 190–250 MB were in use when measured locally on 2026-09-16.
- A scan of `samples/receipt_dmart.jpg` took 123 s on the live server on 2026-09-17, before the December speed changes.
  It has not been measured again.
- `OCR_TIMEOUT_S` is set to 120 on Render because of that.
- To measure: `python -m experiments.live_latency --api https://spendlens-api-kcqz.onrender.com --label after` (needs the API to be up).
