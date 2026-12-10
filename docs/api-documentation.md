# CRISYNQ — API Documentation

Base URL (local): `http://127.0.0.1:8000`
Interactive OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`

## Authentication & RBAC (`/api/auth`)
| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/api/auth/register` | Public | Register user (`field_responder`, `logistics_operator`, `warehouse_manager`, `emergency_coordinator`) |
| POST | `/api/auth/login` | Public | Obtain JWT Bearer token & user profile |
| POST | `/api/auth/logout` | Authenticated | Record logout audit event |
| POST | `/api/auth/forgot-password` | Public | Issue password reset token |
| POST | `/api/auth/reset-password` | Public | Reset password with valid token |
| GET | `/api/auth/me` | Authenticated | Current user profile |
| GET | `/api/auth/users` | `super_admin` | List all registered users |
| PATCH | `/api/auth/users/{id}/role` | `super_admin` | Update user role or active status |

## Incidents & Orchestration
| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/api/incidents` | Authenticated | List emergency incidents (`include_simulated` toggle) |
| POST | `/api/incidents` | `emergency_coordinator`, `field_responder` | Create incident + primary affected zone |
| PATCH | `/api/incidents/{id}` | `emergency_coordinator` | Update incident status/severity/disruptions |
| POST | `/api/orchestrate/{incident_id}` | `emergency_coordinator`, `field_responder` | Execute all 6 LangGraph agents & create approval-gated plan |
| GET | `/api/agents/runs` | Authenticated | List persisted agent runs with I/O, evidence, confidence |
| GET | `/api/agents/messages` | Authenticated | List inter-agent structured messages |

## Supply Chain, Weather, Routes & Vehicles
| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/api/warehouses` | Authenticated | List regional depots |
| GET/POST | `/api/inventory` | Auth / `warehouse_manager` | View or add stock items |
| PATCH | `/api/inventory/{id}/adjust` | `warehouse_manager` | Safe stock adjustment (blocks negative or below reserved) |
| GET/POST | `/api/suppliers` | Auth / `warehouse_manager` | Regional supplier directory |
| GET/POST | `/api/vehicles` | Auth / `logistics_operator` | Relief fleet inventory (`gps_is_simulated=true`) |
| GET/POST | `/api/requests` | Auth / `field_responder` | Priority-ranked emergency supply requests |
| GET / POST | `/api/weather`, `/api/weather/fetch` | Authenticated | Open-Meteo / OpenWeatherMap / labelled Demo Adapter |
| GET / POST | `/api/routes`, `/api/routes/compare` | Authenticated | OSRM / Geometric corridors with safety uncertainty |

## Approvals, Deliveries, Simulation & Analytics
| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/api/approvals` | Authenticated | Pending & historical human approval items |
| POST | `/api/approvals/{id}/decide` | `emergency_coordinator` | Approve/reject dispatch; transactionally reserves inventory |
| GET | `/api/deliveries` | Authenticated | Delivery orders & tracking history |
| PATCH | `/api/deliveries/{id}/status` | `logistics_operator`, `warehouse_manager`, `field_responder` | Update delivery status (strictly blocks unapproved dispatch with `403`) |
| GET | `/api/analytics/overview` | Authenticated | KPIs, supply breakdown, agent execution stats |
| POST | `/api/simulation/start` | `emergency_coordinator` | Seed 3-zone flood scenario & run 6-agent swarm |
| POST | `/api/simulation/pause`, `/resume`, `/advance`, `/reset` | `emergency_coordinator` | Control flood simulation & simulated GPS convoy progression |
| GET | `/api/simulation/report` | Authenticated | Final labelled simulated operational report |
| WS | `/ws/live` | Public/Client | Live WebSocket stream for agent steps, deliveries & simulation GPS |
