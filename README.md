# MakkalVoice (மக்கள் குரல்)
**Your Voice. Your Ward. Your City.**  
AI-Powered Civic Complaint & Infrastructure Intelligence Platform — **Coimbatore City Municipal Corporation (CCMC) Pilot**

---

## Key Capabilities
- **Bilingual Tamil-First UI (தமிழ் Default + English Toggle):** Built with `Inter` + `Noto Sans Tamil`, `#0B2545` Navy, `#13A89E` Teal, and `#F6F8FB` background.
- **Role-Based Applications (Backend RBAC + httpOnly JWT Cookies):**
  - **Public Citizen Portal (`/public/*`):** Phone + OTP registration/login, GPS map complaint submission with photo/voice/video + consent + optional privacy blur, live Ownership Intelligence preview, nearby issues map (`ST_DWithin`), repair confirmation/dispute, notifications.
  - **Field Worker Portal (`/worker/*`):** Worker ID login, department & ward task filtering, linked OSM infrastructure map, mandatory-reason transfer/rejection, before/after repair proof upload with SSIM + EXIF GPS verification.
  - **Admin Officer Portal (`/admin/*`):** Email + password + 2FA OTP login, real Coimbatore ward & `leaflet.heat` complaint heatmap, NetworkX ownership graph, ping-pong alerts (>2 transfers), AI Ownership Dispute Resolver (Approve/Override), suspicious duplicate-photo human review (never auto-bans citizens), DBSCAN + TF-IDF incident clustering, TN PWD 2025–26 Schedule of Rates Budget Priority Simulator, Open-Meteo rainfall + ward waterlogging/road-damage predictive risk indicators, Fraud & Equity Audit, Ward/Department/Worker management, CSV export, and Dataset Status transparency.

---

## Repository Layout
```text
MakkalVoice/
  frontend/             # React 18, Vite, TypeScript, Tailwind, Leaflet, Recharts, i18next
  backend/              # FastAPI, SQLAlchemy 2, Alembic, GeoAlchemy2, PostGIS, NetworkX, Scikit-learn, ImageHash
  data/
    raw/                # Preserved original downloads, Overpass OSM, Open-Meteo rainfall, TN MAWS PDF, Mendeley manifest
    processed/          # Cleaned GeoJSON/CSV/JSON outputs (100 CCMC wards, 35,039 roads, 399 civic assets, 1,826 rainfall days)
    synthetic/          # Clearly labelled SYNTHETIC_DEMO users & complaints
    metadata/           # acquisition_log.json, data_quality_report.json, DATA_QUALITY_REPORT.md
    DATASET_INVENTORY.md
    DATA_ACQUISITION_REPORT.md
  scripts/              # Reproducible acquisition & GIS validation scripts
  tests/                # Pytest backend workflow tests + Playwright browser E2E tests
  docker-compose.yml
  .env.example
  README.md
```

---

## Quick Start with Docker Compose
```bash
cp .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend API & OpenAPI Docs: `http://localhost:8000/docs`

---

## Local Development Setup (Without Docker)
1. **PostgreSQL 16/17 + PostGIS:** Ensure PostgreSQL is running on `localhost:5432` with database `makkalvoice` and `CREATE EXTENSION postgis;`.
2. **Backend Migrations & Seed:**
   ```bash
   cd backend
   ..\.venv\Scripts\alembic.exe upgrade head
   ..\.venv\Scripts\python.exe -m scripts_entry.seed
   ..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```
3. **Frontend Dev Server:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

---

## Demo Accounts (Labelled `SYNTHETIC_DEMO` in Database)
| Role | Identifier | Credential / Flow |
|---|---|---|
| **Public Citizen** | `+919842200001` | Click **Request OTP** (preview OTP shown in development mode) |
| **Field Worker (Roads)** | `WRK-RDS-01` | Password: `Worker@2026` |
| **Field Worker (Stormwater Drain)** | `WRK-SWD-01` | Password: `Worker@2026` |
| **Admin Officer (2FA)** | `admin@makkalvoice.ccmc.gov.in` | Password: `Admin@2026` → Step 2 OTP |

---

## Running Tests
```bash
# Backend Pytest workflow & API integration tests
.\.venv\Scripts\pytest.exe tests\test_backend_workflows.py -v

# Frontend lint, typecheck, and build
cd frontend && npm run lint && npm run build

# Playwright end-to-end browser verification (with backend & frontend running)
.\.venv\Scripts\pytest.exe tests\test_playwright_e2e.py -v
```
