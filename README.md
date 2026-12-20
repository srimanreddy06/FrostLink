# FrostLink – Intelligent Winter Relief & Resource Distribution Network

> **Tagline:** *Every donation finds its way to someone who needs it.*

FrostLink is a full-stack, weather-aware humanitarian resource distribution platform uniting **WarmthOS** (weather-aware urgency scoring and cold-wave risk intelligence) and **AidSync** (inventory management, deterministic resource matching, NGO-to-NGO redistribution, expiry prevention, and QR-verified last-mile delivery).

---

## System Architecture

```mermaid
flowchart LR
    User["Donors / NGOs / Shelters / Volunteers / Admins"] --> VercelWeb["React + Vite + TypeScript (Vercel)"]
    VercelWeb --> VercelAPI["FastAPI Python Functions + Vercel Cron (Vercel)"]
    VercelAPI --> WarmthOS["WarmthOS Urgency Engine"]
    VercelAPI --> AidSync["AidSync Matching & Transfer Engine"]
    VercelAPI --> DB["Neon PostgreSQL (Prod) / SQLite (Local)"]
    VercelAPI --> Cloudinary["Cloudinary (Private & Public Media)"]
    VercelAPI --> Gemini["Google Gemini AI (Vision & Assistant)"]
    VercelAPI --> OpenMeteo["Open-Meteo Weather API"]
```

## Database Design (Alembic + SQLAlchemy ORM)

```mermaid
erDiagram
    USERS ||--o{ DONATIONS : creates
    USERS ||--o{ REFRESH_TOKENS : holds
    USERS ||--o{ PASSWORD_RESET_TOKENS : requests
    USERS ||--o| VOLUNTEERS : profile
    ORGANISATIONS ||--o{ USERS : employs
    ORGANISATIONS ||--o{ INVENTORY : holds
    ORGANISATIONS ||--o{ RELIEF_REQUESTS : verifies
    RELIEF_REQUESTS ||--o{ ALLOCATIONS : receives
    INVENTORY ||--o{ ALLOCATIONS : reserves
    ORGANISATIONS ||--o{ RESOURCE_TRANSFERS : exchanges
    ALLOCATIONS ||--o| DELIVERIES : dispatches
    RESOURCE_TRANSFERS ||--o| DELIVERIES : ships
    DELIVERIES ||--o{ QR_VERIFICATION_TOKENS : secures
    VOLUNTEERS ||--o{ DELIVERIES : fulfills
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : logs
```

---

## Project Folder Structure

```text
frostlink/
├── frontend/               # React + TypeScript + Vite + Tailwind + Leaflet + Recharts
│   ├── vercel.json         # Vercel SPA & security header config
│   └── src/
│       ├── components/     # UI primitives, ReliefMap, ColdWaveSimulator, QRScannerModal
│       ├── pages/          # LandingPage, AuthPage (Login, Register, Reset Password)
│       ├── dashboards/     # Overview, Donations, Requests, Inventory, Intelligence, Matching, Exchange, Deliveries, Expiry, Analytics, Admin, Settings
│       ├── layouts/        # Role-filtered DashboardLayout
│       ├── context/        # AuthContext (JWT access/refresh), ThemeContext
│       └── services/       # Typed REST API client with automatic refresh rotation
├── backend/                # Python FastAPI + SQLAlchemy + Alembic + Gemini + Cloudinary
│   ├── api/index.py        # Vercel Python Serverless Function entrypoint
│   ├── vercel.json         # Vercel API routing + hourly Vercel Cron
│   ├── alembic/            # Database schema migrations (PostgreSQL & SQLite)
│   ├── requirements.txt    # Production Python dependencies
│   ├── app/
│   │   ├── routers/        # auth, donations, requests, inventory, matching, transfers, deliveries, intelligence, admin
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── repositories/   # Transactional SQLAlchemyStore & atomic locking
│   │   ├── schemas/        # Pydantic v2 validation schemas
│   │   ├── algorithms/     # WarmthOS urgency engine & AidSync matching/transfer engines
│   │   ├── middleware/     # JWT access/refresh RBAC & rate limiting
│   │   ├── integrations/   # Google Gemini AI, Cloudinary storage, Open-Meteo weather
│   │   └── services/       # QR HMAC verification, expiry scanner, APScheduler jobs, audit logger, seeder
│   └── tests/              # End-to-end pytest suite
├── scripts/                # seed_db.py, seed_production_admin.py, migrate_sqlite_to_postgres.py
├── docs/                   # Vercel/Neon deployment guide & 3-minute demo script
├── archive/                # Archived AWS & Render configs for future reference
└── .env.example            # Environment variable template
```

---

## Local Setup Instructions

### 1. Backend Setup
```bash
cd frostlink/backend
uv venv
uv pip install -e ".[dev]"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
- API Docs (Swagger UI): `http://localhost:8000/docs`
- Optional manual re-seed: `.\.venv\Scripts\python.exe ..\scripts\seed_db.py`

### 2. Frontend Setup
```bash
cd frostlink/frontend
npm install
npm run dev
```
- App URL: `http://localhost:5173`

### 3. Running Tests
```bash
cd frostlink/backend
.\.venv\Scripts\pytest.exe -v
```

---

## Demo Login Credentials (All 5 Roles)

All seeded demo accounts use password **`FrostDemo123!`** (plus one-click login buttons on `/auth`):

| Role | Email | Focus |
|---|---|---|
| **Donor** | `donor@frostlink.demo` | Create donations, Gemini photo classification, anonymized delivery confirmation |
| **NGO (Area A)** | `ngo.areaa@frostlink.demo` | Verify requests, simulate cold wave, receive inter-NGO transfers |
| **NGO (Area C Hub)** | `ngo.areac@frostlink.demo` | Manage 400-blanket hub, approve 150-unit transfer preserving 250 safety stock |
| **Beneficiary / Shelter** | `shelter@frostlink.demo` | Submit winter relief requests, confirm QR deliveries |
| **Volunteer** | `volunteer@frostlink.demo` | Accept routes, upload delivery evidence, scan QR tokens |
| **Administrator** | `admin@frostlink.demo` | Approve NGOs, manage users/orgs, review complaints, inspect audit logs |

---

## Deployment Documentation
- [Vercel Full-Stack, Neon PostgreSQL, Cloudinary & Gemini Guide](docs/DEPLOYMENT_VERCEL_NEON.md)
- [3-Minute Hackathon Demo Script](docs/DEMO_SCRIPT.md)
