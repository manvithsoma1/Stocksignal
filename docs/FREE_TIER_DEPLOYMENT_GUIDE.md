# StockSignal — Free-Tier Cloud Deployment Guide (\$0/month)

This guide deploys the full StockSignal stack (**PostgreSQL + FastAPI Backend + React/Vite Frontend**) on **100% Free-Tier** cloud infrastructure.

---

## Option 1: One-Click Full-Stack Free Tier on Render (`render.yaml`)

The repository includes a pre-configured [render.yaml](file:///c:/Users/my_files/my_projects/inventory%20management%20system/render.yaml) Blueprint defining:
1. **`stocksignal-db`** — PostgreSQL (Free Tier)
2. **`stocksignal-api`** — FastAPI Docker Web Service (Free Tier, runs `alembic upgrade head`, seeds initial stores/users/catalog on first boot, auto-generates `AUTH_SECRET`)
3. **`stocksignal-web`** — React/Vite Static Site (Free Tier, zero cold start, SPA routing enabled)

### Steps
1. Push your latest code to GitHub (`git push origin main`).
2. Log in to [Render](https://dashboard.render.com) → **New +** → **Blueprint**.
3. Connect your GitHub repository — Render automatically detects `render.yaml`.
4. Click **Apply** to provision `stocksignal-db`, `stocksignal-api`, and `stocksignal-web`.
5. Once `stocksignal-api` finishes deploying, verify its URL (e.g., `https://stocksignal-api.onrender.com/health` returns `{"status":"healthy","database":"connected"}`).
6. If Render assigned a custom suffix to your API URL (e.g., `https://stocksignal-api-xxxx.onrender.com`), update `VITE_API_BASE` in **`stocksignal-web` → Environment** to `https://stocksignal-api-xxxx.onrender.com/api/v1` and trigger **Manual Deploy → Clear build cache & deploy**.

> **Note on Render Free Tier:** Free PostgreSQL databases expire after 90 days unless upgraded or hosted on Neon (Option 2). Free Web Services spin down after 15 minutes of inactivity (~30–50s cold start on first request).

---

## Option 2: Permanent Free PostgreSQL (Neon) + Render API + Vercel Frontend

If you want a **permanent free PostgreSQL database** (no 90-day expiry) and fast global CDN frontend:

### 1. Database — Neon.tech (Free Tier)
1. Create a free project at [Neon](https://neon.tech).
2. Copy the PostgreSQL connection string (`postgresql://...?sslmode=require`).

### 2. Backend — Render Web Service (Free Tier)
1. In Render → **New +** → **Web Service** → select your GitHub repo.
2. Set:
   - **Runtime:** `Docker`
   - **Dockerfile Path:** `backend/Dockerfile`
   - **Docker Context:** `backend`
   - **Plan:** `Free`
   - **Health Check Path:** `/health`
3. Add Environment Variables:
   - `DATABASE_URL` = *(your Neon connection string)*
   - `DB_SSLMODE` = `require`
   - `APP_ENV` = `production`
   - `ENABLE_TENANT_ISOLATION` = `true`
   - `AUTH_SECRET` = *(generate a strong 32+ char random secret)*
   - `SESSION_TTL_HOURS` = `24`
   - `SEED_ON_STARTUP` = `true` (set back to `false` after first successful boot if desired)

### 3. Frontend — Vercel (Hobby Free Tier)
1. In [Vercel](https://vercel.com) → **Add New Project** → import your GitHub repo.
2. Set **Root Directory** to `frontend` (Vercel automatically reads [vercel.json](file:///c:/Users/my_files/my_projects/inventory%20management%20system/frontend/vercel.json)).
3. Add Environment Variable:
   - `VITE_API_BASE` = `https://<your-render-api-url>/api/v1`
4. Click **Deploy**.

---

## Post-Deployment Verification
1. Open your deployed frontend URL and sign in (`superadmin@stocksignal.io` / `Admin@123` or `cashier1@stocksignal.io` / `Admin@123`).
2. **Important Security Step:** Change the default passwords immediately after first login via **Profile & Security → Change Password**.
