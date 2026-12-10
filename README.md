# CRISYNQ — Autonomous AI-Powered Emergency Response & Supply Chain Logistics Swarm

> **"Intelligence That Connects. Coordination That Saves."**

CRISYNQ is an enterprise-grade, multi-agent emergency response and supply chain coordination platform that connects disaster intelligence, meteorological monitoring, warehouse inventory, route intelligence, deterministic resource optimisation, and human-in-the-loop approval workflows.

## Key Features & Implemented Checklist
- [x] **Six Specialised Collaborating AI Agents** orchestrated via **LangGraph** (`StateGraph`) with retries, timeouts, evidence tracking, and inter-agent messages:
  1. **Emergency Intelligence Agent** — Severity rubric analysis, risk extraction, resource estimation, missing-info detection.
  2. **Weather Monitoring Agent** — Open-Meteo / OpenWeatherMap API integration + clearly labelled Demo Weather Adapter.
  3. **Supply Chain Intelligence Agent** — Real database stock audit, deficit calculation, regional supplier matching.
  4. **Route Intelligence Agent** — OSRM / Geometric corridor comparison, road restriction flagging, strict safety uncertainty policy.
  5. **Resource Optimisation Agent** — Deterministic **Google OR-Tools** CBC MILP solver enforcing inventory conservation and vehicle capacity constraints.
  6. **Emergency Coordination Agent** — Cross-agent synthesis, conflict detection, approval-gated delivery schedules.
- [x] **Human-in-the-Loop Approval Gate**: Autonomous vehicle dispatch is strictly blocked (`403 Forbidden`); approvals trigger transactional inventory reservation.
- [x] **19-Table PostgreSQL / Supabase Schema + RLS** (`database/schema.sql`) with zero-config local SQLite support for offline evaluation.
- [x] **5-Role RBAC Authentication**: Super Admin, Emergency Coordinator, Warehouse Manager, Logistics Operator, Field Responder.
- [x] **Interactive Emergency GIS Map** (MapLibre GL JS + OpenStreetMap + GeoJSON route comparison).
- [x] **Isolated Flood Emergency Simulation Centre**: 3 affected zones, 3 warehouses, 5 vehicles, start/pause/resume/reset, simulated GPS convoy progression, and final report.
- [x] **Automated End-to-End Test Suite** (`backend/tests/test_crisynq_e2e.py`) verifying all 15 operational and security requirements.

## Project Structure
- `frontend/` — React, TypeScript, Vite, Tailwind CSS, Recharts, MapLibre GL JS, Framer Motion
- `backend/` — FastAPI, Pydantic, SQLAlchemy, LangGraph, Google Gemini SDK, Google OR-Tools
- `database/` — PostgreSQL/Supabase schema (`schema.sql`), migrations, and seed data
- `docs/` — Architecture, Agent Workflow & ERD diagrams, API docs, Deployment & Demo guide

## External Dependencies & Known Limitations
- **Google Gemini API (`GEMINI_API_KEY`)**: When unset, agents transparently run in `deterministic_engine` mode (labelled in `execution_mode`).
- **Weather & Routing**: Uses Open-Meteo and OSRM when reachable; falls back to clearly labelled Demonstration Adapters (`is_simulated=True`) when offline.
- **GPS Telemetry**: Vehicle coordinates use a clearly labelled `SIMULATED GPS FEED` unless connected to physical fleet telematics.
- **Map Tiles**: MapLibre uses CARTO Dark Matter style URL (requires browser internet access to load map tiles).

See [docs/deployment.md](docs/deployment.md) for quickstart and demo instructions.
