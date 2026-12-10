# CRISYNQ — Six-Agent LangGraph Workflow & Database ERD

## 1. Agent Collaboration Flowchart

```mermaid
flowchart TD
    Start(["Incident or Flood Simulation Triggered"]) --> A1["Agent 1: Emergency Intelligence Agent\n(Severity Rubric, Risks, Missing Info)"]
    A1 --> A2["Agent 2: Weather Monitoring Agent\n(Open-Meteo / Demo Adapter, Rain & Wind Risk)"]
    A2 --> A3["Agent 3: Supply Chain Intelligence Agent\n(Live DB Stock, Deficits, Regional Suppliers)"]
    A3 --> A4["Agent 4: Route Intelligence Agent\n(OSRM / Geometric Corridors, Road Closures, Safety Uncertainty)"]
    A4 --> A5["Agent 5: Resource Optimisation Agent\n(Google OR-Tools CBC MILP: Conservation & Vehicle Cap)"]
    A5 --> A6["Agent 6: Emergency Coordination Agent\n(Conflict Detection, Pending Delivery Orders, Approval Requests)"]
    A6 --> Gate{"Human Coordinator Approval Gate"}
    Gate -->|"Approved"| Reserve["Transactional Inventory Reservation + Delivery Dispatch Ready"]
    Gate -->|"Rejected"| Cancel["Order Cancelled + Audit Log Recorded"]
```

## 2. Database Entity Relationship Diagram (19 Tables)

```mermaid
erDiagram
    roles ||--o{ users : "assigned"
    users ||--o{ emergency_incidents : "reports"
    emergency_incidents ||--o{ affected_locations : "contains"
    emergency_incidents ||--o{ weather_observations : "tracks"
    emergency_incidents ||--o{ supply_requests : "receives"
    emergency_incidents ||--o{ route_options : "evaluates"
    emergency_incidents ||--o{ agent_runs : "executes"
    emergency_incidents ||--o{ agent_messages : "exchanges"
    warehouses ||--o{ inventory : "stocks"
    warehouses ||--o{ vehicles : "bases"
    warehouses ||--o{ delivery_orders : "originates"
    supply_requests ||--o{ resource_allocations : "fulfilled_by"
    inventory ||--o{ resource_allocations : "allocated_from"
    vehicles ||--o{ delivery_orders : "carries"
    delivery_orders ||--o{ delivery_tracking : "logged_by"
    delivery_orders ||--o{ approval_requests : "gated_by"
    users ||--o{ approval_requests : "decides"
    users ||--o{ notifications : "notified"
    users ||--o{ audit_logs : "audited"
```
