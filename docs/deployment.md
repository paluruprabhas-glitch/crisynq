# CRISYNQ — Installation, Deployment & Hackathon Demo Guide

## 1. Local Quickstart (Zero External Credentials Required)

### Backend (FastAPI + LangGraph + OR-Tools)
```powershell
cd crisynq/backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
On startup, the backend automatically:
- Creates all 19 relational tables (using local SQLite `crisynq_local.db` when `DATABASE_URL` is blank, or PostgreSQL/Supabase when configured).
- Seeds the 5 RBAC roles, 5 test role accounts, 3 regional warehouses, 15 inventory items, 3 suppliers, 4 fleet vehicles, and 1 baseline incident.

### Frontend (React + Vite + Tailwind + MapLibre GL)
```powershell
cd crisynq/frontend
npm.cmd run dev
```
Open `http://localhost:5173`.

## 2. Production Deployment (Supabase + Render/Fly.io + Vercel)
1. **Database (Supabase PostgreSQL)**:
   - Run `database/schema.sql` and `database/seed.sql` in the Supabase SQL Editor.
   - Set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` in backend environment variables (never expose `SUPABASE_SERVICE_ROLE_KEY` to `frontend`).
2. **AI & External APIs**:
   - Set `GEMINI_API_KEY` for live Gemini structured JSON reasoning (falls back to deterministic engine when unset).
   - Open-Meteo and OSRM work out-of-the-box without keys; set `WEATHER_API_KEY` for OpenWeatherMap or `OSRM_BASE_URL` for a self-hosted OSRM instance.
3. **Frontend (Vercel / Netlify)**:
   - Build with `npm run build` inside `crisynq/frontend`.
   - Set `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` to your deployed FastAPI URL.

## 3. Hackathon Demonstration Script (5 Minutes)
1. **Landing Page** (`/`): Showcase the 3D holographic flood-network visual, custom 6-agent CRISYNQ logo, and architecture overview.
2. **Sign In** (`/login`): Click **Emergency Coordinator** (`coordinator@crisynq.org`) to log in.
3. **Flood Emergency Simulation Centre** (`/simulation`):
   - Click **Start Flood Simulation** -> seeds 3 flooded zones, 3 warehouses, 5 vehicles, food/water/medical/blankets, and runs all 6 LangGraph agents.
   - Open **AI Agent Swarm** (`/agents`) to inspect live structured JSON outputs, evidence, confidence, and inter-agent messages.
   - Return to **Flood Simulation** (or **Human Approvals**) -> verify unapproved orders cannot dispatch, then click **Approve Simulated Dispatch** to trigger transactional inventory reservation.
   - Click **Advance Simulated GPS Convoy** to move vehicles to `delivered`, then click **Generate Final Report**.
4. **Interactive GIS Map** (`/map`): Inspect confirmed hazards vs. reported hazards vs. estimated risk zones, candidate routes, and explicit safety uncertainty notices.
5. **Analytics** (`/analytics`): Export the JSON operational report.
