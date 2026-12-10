# CRISYNQ — System & Agent Architecture

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite + Tailwind + MapLibre GL)"]
        UI["Command Dashboard / Landing / Simulation / Analytics"]
        Map["Interactive GIS Map (MapLibre + OpenStreetMap + GeoJSON)"]
        AgentCC["AI Agent Command Center & Approval Queue"]
        WSClient["WebSocket Live Feed Client"]
    end

    subgraph API["Backend (FastAPI + Pydantic + Python 3.12+)"]
        Auth["Auth & RBAC Middleware (JWT / Supabase Auth)"]
        REST["REST API Routers (Incidents, Inventory, Vehicles, Deliveries, Approvals, Sim)"]
        WSHub["WebSocket Broadcaster (Agent Runs, Alerts, GPS Sim)"]
        Sec["Security Guardrails (Input Validation, Rate Limiter, Audit Logger)"]
    end

    subgraph AI["Multi-Agent Swarm (LangGraph + Google Gemini + OR-Tools)"]
        Orch["Central LangGraph StateGraph Orchestrator"]
        A1["Agent 1: Emergency Intelligence"]
        A2["Agent 2: Weather Monitoring"]
        A3["Agent 3: Supply Chain Intelligence"]
        A4["Agent 4: Route Intelligence"]
        A5["Agent 5: Resource Optimisation (OR-Tools)"]
        A6["Agent 6: Emergency Coordination"]
    end

    subgraph External["External Integrations & Demo Adapters"]
        Gemini["Google Gemini API (with Deterministic Fallback)"]
        Weather["Open-Meteo / WeatherAPI (with Demo Adapter)"]
        OSRM["OSRM Routing Service (with Geometric Fallback)"]
        Email["SMTP Email Adapter (with In-App Log Fallback)"]
    end

    subgraph Data["Database Layer (PostgreSQL / Supabase + Local SQLite Fallback)"]
        DB[("19 Relational Tables + RLS Policies + Transactional Locks")]
    end

    UI --> REST
    Map --> REST
    AgentCC --> REST
    WSClient <--> WSHub

    REST --> Auth --> Sec --> DB
    REST --> Orch
    Orch --> A1 --> A2 & A3 & A4
    A2 & A3 & A4 --> A5 --> A6
    A6 -->|"Human Approval Gate"| REST
    A1 & A2 & A3 & A4 & A6 -.-> Gemini
    A2 -.-> Weather
    A4 -.-> OSRM
    REST -.-> Email
    Orch --> DB
    Orch --> WSHub
```

## 2. Six-Agent Communication Architecture (LangGraph)

```mermaid
flowchart LR
    Inc["Incident / Simulation Trigger"] --> A1["1. Emergency Intelligence Agent"]
    A1 -->|"Classification, Severity, Affected Zones, Est. Needs"| A2["2. Weather Monitoring Agent"]
    A1 -->|"Required Supply Categories"| A3["3. Supply Chain Intelligence Agent"]
    A1 -->|"Origin/Destination Coordinates & Road Reports"| A4["4. Route Intelligence Agent"]
    A2 -->|"Weather Risks & Rain Alerts"| A5["5. Resource Optimisation Agent (OR-Tools MIP)"]
    A3 -->|"Available Stock & Warehouse Capacities"| A5
    A4 -->|"Candidate Routes, Travel Times & Restrictions"| A5
    A5 -->|"Optimal Allocation & Vehicle Matching"| A6["6. Emergency Coordination Agent"]
    A2 & A3 & A4 -->|"Conflicts / Missing Data"| A6
    A6 -->|"Proposed Relief Plan + Pending Approval Orders"| Gate{"Human Approval Checkpoint"}
    Gate -->|"Approved by Coordinator"| Tx["Transactional Inventory Reservation + Delivery Order"]
    Gate -->|"Rejected"| Rej["Audit Log + Notification + Re-plan"]
```

## 3. Core Architectural Invariants
1. **No Unapproved Dispatch**: Delivery orders start in `pending_approval`. Backend enforces that status transitions to `approved`, `preparing`, `dispatched`, or `in_transit` require a persisted `approved` record in `approval_requests`.
2. **Atomic Inventory Reservation**: Approving a delivery executes inside a single DB transaction (`UPDATE inventory SET quantity = quantity - :qty WHERE id = :id AND quantity >= :qty`), preventing negative stock or double-allocation.
3. **Untrusted AI Outputs**: All Gemini JSON responses are parsed strictly with Pydantic schemas, clamped to domain bounds, and verified against deterministic database state before any state proposal.
4. **Honest Labelling**: Simulated GPS coordinates, fallback weather observations, and geometric route estimates carry explicit `is_simulated` / `data_source` / `safety_status` metadata and UI badges. Never mark a route as verified safe without field confirmation.
5. **Separation of Demo vs Real Data**: Simulation tables/records use `is_simulated = True` and isolated `simulation_session_id` scopes so live operational analytics remain clean.
