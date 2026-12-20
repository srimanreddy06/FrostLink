# FrostLink – Deployment Guide (Vercel Full-Stack + Neon PostgreSQL + Cloudinary + Gemini)

FrostLink runs completely on **Vercel** (React Vite frontend + FastAPI Python Serverless Functions + Vercel Cron), paired with:
- **Database:** Neon PostgreSQL (`DATABASE_URL`)
- **Media & Private Documents:** Cloudinary (`CLOUDINARY_*`)
- **AI Multimodal & Relief Assistant:** Google Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`)

---

## 1. Environment Variables Verified Against `settings.py`

### Backend Vercel Project (`Root Directory: backend`)
| Variable | Required in Prod | Purpose |
|---|---|---|
| `DEMO_MODE` | `false` | Disables SQLite auto-seeding and local mock fallbacks |
| `APP_ENV` | `production` | Environment label |
| `DATABASE_URL` | Yes | Neon PostgreSQL URL (`postgresql+psycopg://...` or `postgresql://...`) |
| `CORS_ORIGINS` | Yes | Allowed frontend origin (e.g. `https://frostlink.vercel.app`) |
| `JWT_SECRET_KEY` | Yes | 32+ char random secret for access JWTs |
| `JWT_REFRESH_SECRET_KEY` | Yes | 32+ char random secret for refresh JWTs |
| `QR_TOKEN_SECRET` | Yes | 32+ char random HMAC secret for QR delivery tokens |
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Configurable Gemini multimodal model |
| `CLOUDINARY_CLOUD_NAME` | Yes | Cloudinary cloud name |
| `CLOUDINARY_API_KEY` | Yes | Cloudinary API key |
| `CLOUDINARY_API_SECRET` | Yes | Cloudinary API secret |
| `CRON_SECRET` | Yes | Vercel Cron `Authorization: Bearer <CRON_SECRET>` secret |

*(Note: Vercel automatically sets `VERCEL=1`, which disables `APScheduler` in serverless mode and routes scheduled checks through Vercel Cron in `backend/vercel.json`.)*

### Frontend Vercel Project (`Root Directory: frontend`)
| Variable | Value |
|---|---|
| `VITE_API_BASE_URL` | `https://<your-backend-project>.vercel.app/api/v1` |
| `VITE_DEMO_MODE` | `false` |

---

## 2. Local Neon Migration & Initial Admin Setup

1. Create `frostlink/backend/.env` (gitignored) with your Neon `DATABASE_URL`:
   ```env
   DEMO_MODE=false
   DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require
   ```
2. Run Alembic migrations and verify connectivity:
   ```powershell
   cd "c:\Users\srima\AWS PROJECT\frostlink\backend"
   .\.venv\Scripts\alembic.exe upgrade head
   ```
3. Seed the initial production Administrator:
   ```powershell
   $env:ADMIN_EMAIL="admin@yourdomain.org"
   $env:ADMIN_PASSWORD="StrongAdminPassword123!"
   .\.venv\Scripts\python.exe ..\scripts\seed_production_admin.py
   ```
4. *(Optional)* Migrate existing local SQLite rows to Neon:
   ```powershell
   $env:TARGET_DATABASE_URL="postgresql+psycopg://..."
   .\.venv\Scripts\python.exe ..\scripts\migrate_sqlite_to_postgres.py
   ```

---

## 3. Vercel Project Setup

1. **Backend Project:** Import `srimanreddy06/FrostLink` in Vercel with **Root Directory** = `backend` (uses [backend/api/index.py](file:///c:/Users/srima/AWS%20PROJECT/frostlink/backend/api/index.py) and [backend/vercel.json](file:///c:/Users/srima/AWS%20PROJECT/frostlink/backend/vercel.json)). Set all backend env vars above and deploy. Verify `GET https://<backend>.vercel.app/health`.
2. **Frontend Project:** Import `srimanreddy06/FrostLink` in Vercel with **Root Directory** = `frontend` (uses [frontend/vercel.json](file:///c:/Users/srima/AWS%20PROJECT/frostlink/frontend/vercel.json)). Set `VITE_API_BASE_URL` and `VITE_DEMO_MODE=false` and deploy.
3. Update `CORS_ORIGINS` on the backend Vercel project to your live frontend URL and redeploy.
