# Setup

## Windows (PowerShell)

### 1. Programs you need once

1. **Python 3.11 or newer** from <https://www.python.org/downloads/>. Tick *Add python.exe to PATH*.
2. **Node.js 22** from <https://nodejs.org/>.
3. **MongoDB Community Server** from <https://www.mongodb.com/try/download/community>. Keep
   *Install MongoDB as a Service* ticked; it then runs by itself on port 27017.
4. **Tesseract**, the program that reads text in pictures. Download the installer from
   <https://github.com/UB-Mannheim/tesseract/wiki> and keep the default folder
   `C:\Program Files\Tesseract-OCR`. English is included.
5. **Git** from <https://git-scm.com/download/win>.

### 2. Get the code and start the backend (terminal 1)

```powershell
git clone https://github.com/anirudhhhhdev/spendlens
cd spendlens\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
notepad .env
```

In Notepad, remove the `# ` in front of `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe`, save, close. Then:

```powershell
uvicorn app.main:app --reload --port 8002
```

Open <http://127.0.0.1:8002/api/health>. It should say `"status":"ok"` and `"ocr":{"available":true`.
If PowerShell refuses `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

### 3. Start the website (terminal 2)

```powershell
cd spendlens\frontend
npm install
npm run dev
```

Open <http://localhost:5174> and choose *Try the demo*, or sign up. `samples\` has three computer-generated bills.

## macOS and Linux

The same steps with `brew install tesseract` or `sudo apt install tesseract-ocr`, `source .venv/bin/activate`
and `cp` instead of `copy`. `TESSERACT_CMD` is not needed.

## Settings

Set in `backend/.env` locally and in the Render dashboard online. Every setting has a default.

| name | default | purpose |
|---|---|---|
| `ENV` | `development` | `production` refuses to start with a weak `JWT_SECRET` and hides health details |
| `JWT_SECRET` | placeholder | signs the login tokens, 32+ characters. In development a random one is used until you set it |
| `JWT_EXPIRE_MINUTES` | `10080` | how long a sign-in lasts (7 days) |
| `MONGO_URI`, `MONGO_DB` | local, `spendlens` | the database |
| `CORS_ORIGINS` | local addresses | websites allowed to call the API directly |
| `TESSERACT_CMD` | empty | full path to `tesseract.exe` when it is not on PATH |
| `OCR_TIMEOUT_S` | `30` | seconds allowed per Tesseract run |
| `MAX_UPLOAD_MB` | `8` | largest upload |
| `BREVO_API_KEY`, `MAIL_FROM` | empty | password reset emails; off until both are set |
| `SITE_URL` | first of `CORS_ORIGINS` | the website's address, used in emails |
| `RESET_PER_EMAIL_PER_HOUR`, `RESET_PER_IP_PER_HOUR`, `RESET_EMAILS_PER_DAY` | `3`, `30`, `120` | password reset links |
| `PHOTO_QUOTA_MB` | `50` | stored photos per account |
| `ORPHAN_RECEIPT_HOURS` | `24` | unsaved scans older than this are deleted |
| `DEMO_RESET_HOURS`, `DEMO_WRITES_PER_HOUR`, `DEMO_MAX_PHOTOS` | `12`, `30`, `10` | the shared demo account |
| `LOGIN_MAX_ATTEMPTS`, `LOGIN_WINDOW_SECONDS` | `10`, `300` | failed sign-ins per email and address |
| `LOGIN_BACKOFF_FREE`, `LOGIN_BACKOFF_CAP_SECONDS`, `LOGIN_BACKOFF_TTL_SECONDS` | `5`, `60`, `900` | growing delay per email |
| `REGISTER_PER_IP_PER_HOUR` | `5` | new accounts |
| `SCAN_PER_USER_PER_HOUR`, `SCAN_PER_IP_PER_HOUR` | `30`, `60` | scans |
| `SUGGEST_PER_USER_PER_HOUR`, `SUGGEST_PER_IP_PER_HOUR` | `300`, `1200` | category suggestions and imports |
| `TRUSTED_PROXY_HOPS` | 1 in production, else 0 | how many proxies add to `X-Forwarded-For` |
| `ADMIN_EMAILS` | empty | accounts that see the details of `/api/health` |
| `AUTO_REBUILD_MODEL`, `MODEL_PATH` | `true`, `ml/artifacts/category_model.joblib` | category model |

Frontend: `VITE_BACKEND` (default `http://127.0.0.1:8002`) is where the development server sends `/api`.

## Tests

```powershell
cd backend;  python -m pytest -q -n 4          # needs MongoDB and Tesseract; uses throwaway test_* databases
cd frontend; npm test; npx oxlint --deny-warnings; npm run build
```

Browser journeys (Git Bash on Windows, with the backend environment active):

```bash
python -m playwright install chromium          # once
PYTHON=python bash e2e/run_e2e.sh
```

They sign up, scan generated bills, tap a word into a field, fix a category, add, search, export and delete
expenses, import SMS messages, change the password, delete the account and open every page at phone width.
They also refresh `docs/screenshots/`. `python e2e/make_assets.py` rebuilds the GIF, icons and preview picture.

## Changing dependencies

`requirements.in` lists what the app needs; `requirements.txt` pins every version. After editing a `.in` file:

```bash
cd backend
uv pip compile --universal --python-version 3.11 requirements.in -o requirements.txt
uv pip compile --universal --python-version 3.11 -c requirements.txt requirements-dev.in -o requirements-dev.txt
```
