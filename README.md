# Auvyrix — Full-Stack Personalized News Subscription Platform

Auvyrix is a full-stack editorial news subscription application combining a responsive React + Vite + Tailwind CSS frontend with a Python FastAPI + SQLAlchemy + SQLite backend, RSS & web scraping news collection pipeline, Argon2id session authentication, and SMTP newsletter distribution.

---

## Architecture Overview

- **Frontend (`/src`, `package.json`)**: React 19, Vite, Tailwind CSS, React Router DOM, Lucide React, and Axios (`withCredentials: true` + CSRF token header support).
- **Backend (`/backend`)**: FastAPI REST API (`/api/v1`), SQLAlchemy 2.x ORM, Alembic migrations, SQLite (`WAL` mode + foreign keys), Argon2id password hashing, HTTP-only cookie sessions + CSRF protection, Feedparser + Trafilatura + BeautifulSoup4 collection engine, APScheduler, and Jinja2 SMTP email delivery.

---

## 1. Installation

### Prerequisites
- Node.js 20+ and npm
- Python 3.10+

### Backend Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Frontend Setup

```bash
# From the repository root
npm install
```

---

## 2. Environment Configuration

### Backend (`backend/.env`)

Copy `backend/.env.example` to `backend/.env`:

```bash
cp backend/.env.example backend/.env
```

Key variables:
- `DATABASE_URL=sqlite:///./smartnews.db` (default SQLite database file)
- `SECRET_KEY` — set a strong random string (32+ characters)
- `FRONTEND_URL=http://localhost:5173`
- `BACKEND_URL=http://localhost:8000`
- `COOKIE_SECURE=false` for local HTTP (`true` in HTTPS production)
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`
- `TIMEZONE=Asia/Kolkata`

### Frontend (`.env`)

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

---

## 3. Database Setup & Migrations

Auvyrix uses **SQLite** with SQLAlchemy ORM and Alembic migrations (with WAL mode and foreign key enforcement enabled on every connection).

Run migrations from `backend/`:

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
```

Create an administrator account securely via CLI (public admin registration is disabled):

```bash
python -m app.jobs.create_admin --email admin@example.com --name "Auvyrix Admin"
```

---

## 4. Local Execution

### Start Backend API

```bash
cd backend
source .venv/bin/activate
python run.py
# Or: uvicorn app.main:app --reload --port 8000
```

API health check: `GET http://localhost:8000/api/v1/health`

### Start Frontend Dev Server

```bash
npm run dev
```

Open `http://localhost:5173`.

### Start Local Scheduler (Optional)

Run the standalone APScheduler process separately from FastAPI workers (`Asia/Kolkata` timezone):

```bash
cd backend
source .venv/bin/activate
python -m app.scheduler.runner
```

Scheduled IST jobs:
- **06:00 IST daily**: News collection (`collect_news`)
- **06:30 IST daily**: Daily personalized newsletter
- **07:00 IST every Monday**: Weekly personalized newsletter
- **07:00 IST on the 1st of each month**: Monthly personalized newsletter

---

## 5. Standalone News Collection & Newsletter Commands

Run jobs independently (suitable for cloud cron or manual execution):

```bash
cd backend
source .venv/bin/activate

# Collect RSS feeds & enrich permitted articles
python -m app.jobs.collect_news

# Send personalized newsletters
python -m app.jobs.send_newsletter --frequency daily
python -m app.jobs.send_newsletter --frequency weekly
python -m app.jobs.send_newsletter --frequency monthly
```

---

## 6. Email Configuration (SMTP)

For Gmail SMTP, generate a Google App Password and configure `backend/.env`:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-address@gmail.com
SMTP_PASSWORD=your-16-char-app-password
SMTP_FROM_EMAIL=your-address@gmail.com
SMTP_FROM_NAME=Auvyrix
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

Notes:
- Free Gmail accounts enforce daily sending limits.
- Auvyrix logs SMTP acceptance (`smtp_accepted`) vs errors (`failed`) and performs bounded retries, without claiming guaranteed recipient inbox placement.

---

## 7. Testing

### Backend Unit & Integration Tests (`pytest`)

All external RSS/HTTP requests and SMTP calls are mocked in tests using a temporary SQLite database:

```bash
cd backend
.venv/bin/pytest -v
```

### Frontend Tests & Production Build (`vitest` & `vite`)

```bash
npm test
npm run build
```

### End-to-End Local Integration Verification

1. Start backend (`python run.py`) and frontend (`npm run dev`).
2. Visit `/subscribe`, register a subscriber, and verify their email via `/verify-email?token=...` (or inspect `email_verification_tokens` / SMTP inbox).
3. Sign in at `/sign-in` and update preferences at `/preferences`.
4. Sign in as the CLI-created admin user, visit `/admin`, trigger **Run News Collection**, and verify collected stories on `/news`.
5. Trigger **Send Test Newsletter** from `/admin` and verify the unsubscribe link on `/unsubscribe?token=...`.

---

## 8. Deploying on Render (Automated Daily Scheduling + Persistent SQLite)

Auvyrix includes a ready-to-deploy [`render.yaml`](./render.yaml) Blueprint and multi-stage [`Dockerfile`](./Dockerfile) that packages the built React SPA and FastAPI + APScheduler backend together on a single HTTPS origin (`SameSite=lax` cookies, email verification links, and unsubscribe links work cleanly on desktop and mobile).

### Why Single-Service + Persistent Disk on Render
- A **Render Persistent Disk** can attach to only **one** service at a time. Running FastAPI with `--workers 1` and `ENABLE_EMBEDDED_SCHEDULER=true` inside the same container lets the web app and APScheduler share `/var/data/smartnews.db` safely without locking conflicts or losing records across restarts.
- **Note on Render Free Tier**: Free web services do **not** support persistent disks (SQLite resets on restart/redeploy) and spin down after 15 minutes of inactivity. For reliable daily `06:30 IST` / weekly / monthly subscriber delivery and persistent SQLite storage, use a **Starter** web service + 1 GB Persistent Disk (`/var/data`), or trigger `POST /api/v1/cron/run` using `X-Cron-Secret` if using an external scheduler.

### Step-by-Step Render Blueprint Deployment
1. Push this repository (including `Dockerfile` and `render.yaml`) to GitHub or GitLab.
2. In Render Dashboard, choose **New + -> Blueprint**, select your repository, and approve the `smartnews` service (`singapore` region, `1 GB` disk at `/var/data`).
3. Set the required environment variables in Render -> **Environment**:
   - `FRONTEND_URL`: your Render URL, e.g. `https://smartnews-xxxx.onrender.com`
   - `BACKEND_URL`: the same Render URL, e.g. `https://smartnews-xxxx.onrender.com`
   - `SMTP_USERNAME`: your Gmail address
   - `SMTP_PASSWORD`: your Gmail 16-character App Password
   - `SMTP_FROM_EMAIL`: your Gmail address
4. Open Render -> **Shell** once after the first deploy to create your admin user:
   ```bash
   python -m app.jobs.create_admin --email your-admin@gmail.com --name "Auvyrix Admin"
   ```
5. Verify `/api/v1/health` returns `{"status":"ok","database":"connected"}` and sign in at `/sign-in` -> `/admin`.

---

## 9. SQLite Database Backup & Restoration

### Online Safe Backup (Recommended while WAL mode is active)

```bash
sqlite3 /path/to/smartnews.db ".backup '/path/to/backups/smartnews-$(date +%Y%m%d-%H%M%S).db'"
```

### Restore from Backup

Stop the API and scheduler processes first, then restore:

```bash
cp /path/to/backups/smartnews-YYYYMMDD-HHMMSS.db /path/to/smartnews.db
rm -f /path/to/smartnews.db-wal /path/to/smartnews.db-shm
```

Restart the backend and confirm `/api/v1/health` reports `database: "connected"`.

---

## 10. Neon PostgreSQL Backup & Restore

### Check Point-in-Time Recovery (PITR) Retention in Neon Console
1. Open the **Neon Console** -> select your project -> **Settings -> Storage** (or **Branches / Restore**) to check the exact history retention window available on your current plan.

### Take a Manual Non-Pooled `pg_dump` Backup
Always take a fresh backup before running any production migration:

```bash
cd backend
DIRECT_DATABASE_URL="postgresql://user:pass@ep-host.ap-southeast-1.aws.neon.tech/neondb?sslmode=require" \
  .venv/bin/python -m app.jobs.backup_neon
```

- Backups are written to `backend/backups/` (`gitignored`, never commit dumps or credentials).
- `backup_neon` automatically strips `-pooler.` from Neon hostnames if `DIRECT_DATABASE_URL` is omitted and `DATABASE_URL` is used.

### Test Restore on a Separate Neon Branch or Local PostgreSQL (Never Overwrite Production Directly)
On a separate Neon branch:
```bash
pg_restore --clean --if-exists --no-owner --no-acl \
  --dbname="postgresql://user:pass@<SEPARATE_NEON_BRANCH_HOST>/neondb?sslmode=require" \
  backend/backups/auvyrix-neon-YYYYMMDD-HHMMSS.dump
```
On a local standard PostgreSQL server (strip Neon's internal `pg_attver` storage parameter):
```bash
pg_restore --no-owner --no-acl -f - backend/backups/auvyrix-neon-YYYYMMDD-HHMMSS.dump \
  | grep -v "SET (pg_attver=" \
  | psql -v ON_ERROR_STOP=1 --dbname="postgresql://postgres@localhost:5432/auvyrix_restore_test"
```
