# FrostLink – Intelligent Winter Relief & Resource Distribution Network

> **Tagline:** *Every donation finds its way to someone who needs it.*

FrostLink is a full-stack, weather-aware humanitarian resource distribution platform uniting **WarmthOS** (weather-aware urgency scoring and cold-wave risk intelligence) and **AidSync** (inventory management, deterministic resource matching, NGO-to-NGO redistribution, expiry prevention, and QR-verified last-mile delivery).

---

## System Architecture

```mermaid
flowchart LR
    User["Donors / NGOs / Shelters / Volunteers / Admins"] --> Amplify["React + Vite + TypeScript (AWS Amplify)"]
    Amplify --> APIGW["Amazon API Gateway"]
    APIGW --> Lambda["FastAPI + Mangum (AWS Lambda)"]
    Lambda --> WarmthOS["WarmthOS Urgency Engine"]
    Lambda --> AidSync["AidSync Matching & Transfer Engine"]
    Lambda --> DB["DynamoDB (AWS Mode) / SQLite (Demo Mode)"]
    Lambda --> S3["Amazon S3 (Restricted Evidence & Images)"]
    Lambda --> Cognito["Amazon Cognito (Auth & RBAC)"]
    Lambda --> Bedrock["Amazon Bedrock (Summaries & Assistant)"]
    Lambda --> Rekognition["Amazon Rekognition (Image Classification)"]
    Lambda --> OpenMeteo["Open-Meteo Weather API"]
    EB["Amazon EventBridge"] --> Lambda
    Lambda --> SNS["Amazon SNS (Alerts)"]
    Lambda --> CW["Amazon CloudWatch (Logs & Audit)"]
```

## Database Design (14 Core Entities)

```mermaid
erDiagram
    USERS ||--o{ DONATIONS : creates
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
│   └── src/
│       ├── components/     # UI primitives, ReliefMap, ColdWaveSimulator, QRScannerModal
│       ├── pages/          # LandingPage, AuthPage
│       ├── dashboards/     # Overview, Donations, Requests, Inventory, Intelligence, Matching, Exchange, Deliveries, Expiry, Analytics, Admin, Settings
│       ├── layouts/        # Role-filtered DashboardLayout
│       ├── context/        # AuthContext, ThemeContext
│       ├── services/       # Typed REST API client
│       └── types/          # Domain TypeScript interfaces
├── backend/                # Python FastAPI + SQLAlchemy + Pydantic + Boto3 + Mangum
│   ├── app/
│   │   ├── routers/        # auth, donations, requests, inventory, matching, transfers, deliveries, intelligence, admin
│   │   ├── models/         # 14+ ORM tables mirroring DynamoDB entities
│   │   ├── schemas/        # Pydantic v2 validation schemas
│   │   ├── algorithms/     # WarmthOS urgency engine & AidSync matching/transfer engines
│   │   ├── middleware/     # JWT/Cognito RBAC & sliding-window rate limiter
│   │   ├── integrations/   # Open-Meteo, Bedrock, Rekognition, S3, SNS, DynamoDB
│   │   ├── services/       # QR HMAC service, expiry scanner, audit logger, demo seeder
│   │   └── config/         # Settings, DB session, CloudWatch-ready logging
│   └── tests/              # End-to-end pytest suite
├── infrastructure/         # AWS SAM template.yaml & EventBridge scheduled lambda
├── scripts/                # Standalone database seed script
└── docs/                   # AWS deployment/cost guide & 3-minute hackathon demo script
```

---

## Local Setup Instructions (`DEMO_MODE=true`)

### 1. Backend Setup
```bash
cd frostlink/backend
uv venv
uv pip install -e ".[dev]"
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```
- API Docs (Swagger UI): `http://localhost:8000/docs`
- Optional manual re-seed: `python ../scripts/seed_db.py`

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
.venv\Scripts\pytest.exe -v
```
Tests verify WarmthOS urgency weights, RBAC enforcement, safety stock protection, atomic reservation against negative inventory, the full Area A/B/C workflow, and QR replay rejection.

---

## Demo Login Credentials (All 5 Roles)

All seeded demo accounts use password **`FrostDemo123!`** (and one-click login buttons on `/auth`):

| Role | Email | Focus |
|---|---|---|
| **Donor** | `donor@frostlink.demo` | Create donations, AI photo classification, anonymized delivery confirmation |
| **NGO (Area A)** | `ngo.areaa@frostlink.demo` | Verify requests, simulate cold wave, receive inter-NGO transfers |
| **NGO (Area C Hub)** | `ngo.areac@frostlink.demo` | Manage 400-blanket hub, approve 150-unit transfer preserving 250 safety stock |
| **Beneficiary / Shelter** | `shelter@frostlink.demo` | Submit winter relief requests, confirm QR deliveries |
| **Volunteer** | `volunteer@frostlink.demo` | Accept routes, upload delivery evidence, scan QR tokens |
| **Administrator** | `admin@frostlink.demo` | Manage users/orgs, review complaints, inspect audit logs, reset demo |

---

## Documentation & AWS Deployment
- [AWS Deployment, IAM Permissions & Cost Estimate](docs/AWS_DEPLOYMENT_AND_COSTS.md)
- [3-Minute Hackathon Demo Script](docs/DEMO_SCRIPT.md)
- [AWS SAM Infrastructure Template](infrastructure/template.yaml)
