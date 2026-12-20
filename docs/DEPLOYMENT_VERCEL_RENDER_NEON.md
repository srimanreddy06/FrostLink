# FrostLink – Deployment Guide (Vercel + Render + Neon + Cloudinary + Gemini)

FrostLink runs completely independently of AWS using:
- **Database:** Neon PostgreSQL (`DATABASE_URL`)
- **Backend API & Scheduler:** Render Web Service (`render.yaml`)
- **Frontend:** Vercel (`frontend/vercel.json`)
- **Media & Private Documents:** Cloudinary (`CLOUDINARY_*`)
- **AI Multimodal & Relief Assistant:** Google Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`)

---

## 1. Provision External Services

### A. Neon PostgreSQL
1. Create a PostgreSQL database on Neon.
2. Copy the connection string (`postgresql://USER:PASSWORD@HOST/neondb?sslmode=require`).

### B. Google Gemini API
1. Generate an API key in Google AI Studio.
2. Set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-2.5-flash` (verified for multimodal `generateContent`).

### C. Cloudinary
1. Copy `Cloud Name`, `API Key`, and `API Secret` from your Cloudinary dashboard.
2. Donation photos and profile images use standard secure URLs; sensitive delivery evidence and NGO verification documents use `type="authenticated"` signed URLs.

---

## 2. Database Migrations & Seed

From `frostlink/backend`:
```bash
# Apply Alembic migrations to PostgreSQL
DATABASE_URL="postgresql+psycopg://..." alembic upgrade head

# (Optional) Migrate existing local SQLite data to PostgreSQL
TARGET_DATABASE_URL="postgresql+psycopg://..." python ../scripts/migrate_sqlite_to_postgres.py

# Create initial production Administrator
DATABASE_URL="postgresql+psycopg://..." ADMIN_EMAIL="admin@yourdomain.org" ADMIN_PASSWORD="StrongPassword123!" python ../scripts/seed_production_admin.py
```

---

## 3. Deploy Backend on Render
1. Connect your GitHub repository to Render using [render.yaml](file:///c:/Users/srima/AWS%20PROJECT/frostlink/render.yaml).
2. Set secret environment variables in Render:
   - `DEMO_MODE=false`
   - `DATABASE_URL=<Neon connection string>`
   - `GEMINI_API_KEY=<your Gemini key>`
   - `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`
   - `CORS_ORIGINS=https://your-vercel-app.vercel.app`
3. Verify `https://<your-render-service>.onrender.com/health` returns `"database_backend": "postgresql"`.

---

## 4. Deploy Frontend on Vercel
1. Import the repository in Vercel with **Root Directory** set to `frontend`.
2. Vercel detects [vercel.json](file:///c:/Users/srima/AWS%20PROJECT/frostlink/frontend/vercel.json) automatically.
3. Configure Vercel Environment Variables:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`
   - `VITE_DEMO_MODE=false`
4. Deploy and update Render `CORS_ORIGINS` to your production Vercel URL.
