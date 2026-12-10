import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Ensure backend/app is importable and use an isolated test SQLite DB
BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
TEST_DB_PATH = BACKEND_ROOT / "test_crisynq_e2e.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

from app.main import app  # noqa: E402
from app.optimisation.solver import (  # noqa: E402
    InventoryInput,
    RequestInput,
    VehicleInput,
    optimise_resource_allocation,
)


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_crisynq_complete_e2e_workflow():
    with TestClient(app) as client:
        # Authenticate all 5 roles (TEST 13 setup)
        admin_h = _login(client, "admin@crisynq.org", "CrisynqAdmin!2026")
        coord_h = _login(client, "coordinator@crisynq.org", "CrisynqCoord!2026")
        wh_h = _login(client, "warehouse@crisynq.org", "CrisynqWare!2026")
        log_h = _login(client, "logistics@crisynq.org", "CrisynqLog!2026")
        field_h = _login(client, "responder@crisynq.org", "CrisynqField!2026")

        # TEST 1: Create a flood incident and verify database storage
        inc_resp = client.post(
            "/api/incidents",
            headers=field_h,
            json={
                "title": "Test North Basin Flash Flood",
                "disaster_type": "flood",
                "location_name": "Ennore Creek Sector 4",
                "latitude": 13.2167,
                "longitude": 80.3203,
                "description": "Levee overflow affecting coastal wards; road bridge partially submerged.",
                "affected_population": 3600,
                "severity": "critical",
                "infrastructure_damage": "Feeder substation flooded",
                "reported_road_disruptions": [{"road": "Ennore High Road Bridge", "status": "closed"}],
                "required_supplies": ["drinking_water", "food_packets", "medical_kits"],
            },
        )
        assert inc_resp.status_code == 201, inc_resp.text
        incident = inc_resp.json()
        inc_id = incident["id"]

        get_inc = client.get(f"/api/incidents/{inc_id}", headers=coord_h)
        assert get_inc.status_code == 200
        assert get_inc.json()["title"] == "Test North Basin Flash Flood"

        # TEST 6: Submit multiple supply requests and verify prioritisation
        r1 = client.post(
            "/api/requests",
            headers=field_h,
            json={
                "incident_id": inc_id,
                "location_name": "Ennore North Camp",
                "latitude": 13.2180,
                "longitude": 80.3210,
                "supply_category": "drinking_water",
                "required_quantity": 500,
                "urgency": "critical",
                "people_affected": 2500,
            },
        )
        r2 = client.post(
            "/api/requests",
            headers=field_h,
            json={
                "incident_id": inc_id,
                "location_name": "Ennore South Shelter",
                "latitude": 13.2110,
                "longitude": 80.3150,
                "supply_category": "food_packets",
                "required_quantity": 400,
                "urgency": "medium",
                "people_affected": 600,
            },
        )
        assert r1.status_code == 201 and r2.status_code == 201
        assert r1.json()["priority_score"] > r2.json()["priority_score"]

        # TEST 2, 3, 4, 5, 9: Run 6-Agent LangGraph Orchestration
        orch_resp = client.post(f"/api/orchestrate/{inc_id}", headers=coord_h)
        assert orch_resp.status_code == 200, orch_resp.text
        orch = orch_resp.json()
        agents = orch["agents"]

        # TEST 2: Emergency Intelligence Agent structured results
        assert agents["emergency_intelligence"]["preliminary_severity"] == "critical"
        assert len(agents["emergency_intelligence"]["identified_risks"]) >= 1

        # TEST 3: Weather Monitoring Agent output
        assert agents["weather_monitoring"]["risk_classification"] in ("low", "moderate", "high", "severe")
        assert len(agents["weather_monitoring"]["weather_observations"]) >= 1

        # TEST 4: Supply Chain Agent retrieves accurate inventory
        assert len(agents["supply_chain_intelligence"]["available_inventory"]) >= 1

        # TEST 5: Route Intelligence Agent produces candidate routes & identifies restrictions & never claims verified safe
        routes = agents["route_intelligence"]["candidate_routes"]
        assert len(routes) >= 2
        assert any(len(rt.get("reported_restrictions", [])) > 0 for rt in routes)
        assert all(rt["safety_status"] != "VERIFIED_SAFE" for rt in routes)

        # TEST 9: Coordination Agent generates proposed relief plan awaiting approval
        coord_plan = agents["emergency_coordination"]
        assert coord_plan["execution_status"] == "awaiting_human_approval"
        assert len(coord_plan["proposed_delivery_schedule"]) >= 1
        assert len(coord_plan["required_approvals"]) >= 1

        # Verify all 6 agent runs and inter-agent messages persisted
        runs_resp = client.get(f"/api/agents/runs?incident_id={inc_id}", headers=coord_h)
        assert runs_resp.status_code == 200
        assert len(runs_resp.json()) == 6

        msgs_resp = client.get(f"/api/agents/messages?incident_id={inc_id}", headers=coord_h)
        assert msgs_resp.status_code == 200
        assert len(msgs_resp.json()) >= 6

        # TEST 10: Unapproved delivery CANNOT be dispatched
        deliveries = client.get("/api/deliveries", headers=coord_h).json()
        pending_delivery = next(d for d in deliveries if d["incident_id"] == inc_id)
        blocked_dispatch = client.patch(
            f"/api/deliveries/{pending_delivery['id']}/status",
            headers=log_h,
            json={"delivery_status": "dispatched", "status_note": "Attempt unapproved dispatch"},
        )
        assert blocked_dispatch.status_code == 403

        # TEST 13: Role permission checks
        # Field responder cannot approve dispatch
        approvals = client.get("/api/approvals?status_filter=pending", headers=coord_h).json()
        target_approval = next(
            a for a in approvals if a["incident_id"] == inc_id and a["delivery_order_id"] == pending_delivery["id"]
        )
        forbidden_approve = client.post(
            f"/api/approvals/{target_approval['id']}/decide",
            headers=field_h,
            json={"decision": "approved", "comments": "Unauthorized attempt"},
        )
        assert forbidden_approve.status_code == 403

        # Logistics operator cannot adjust warehouse stock directly
        inv_before = client.get("/api/inventory", headers=wh_h).json()
        forbidden_inv = client.patch(
            f"/api/inventory/{inv_before[0]['id']}/adjust",
            headers=log_h,
            json={"delta_quantity": -10, "reason": "Unauthorized"},
        )
        assert forbidden_inv.status_code == 403

        # Warehouse manager cannot approve dispatch
        forbidden_wh_approve = client.post(
            f"/api/approvals/{target_approval['id']}/decide",
            headers=wh_h,
            json={"decision": "approved", "comments": "Wrong role"},
        )
        assert forbidden_wh_approve.status_code == 403

        # TEST 11: Coordinator approves delivery -> transactional inventory reservation
        inv_before_map = {item["id"]: item for item in inv_before}
        approve_resp = client.post(
            f"/api/approvals/{target_approval['id']}/decide",
            headers=coord_h,
            json={"decision": "approved", "comments": "Verified bypass route with field team"},
        )
        assert approve_resp.status_code == 200, approve_resp.text
        assert approve_resp.json()["status"] == "approved"

        inv_after = client.get("/api/inventory", headers=wh_h).json()
        inv_after_map = {item["id"]: item for item in inv_after}
        reserved_increased = any(
            inv_after_map[iid]["reserved_quantity"] > inv_before_map[iid]["reserved_quantity"]
            for iid in inv_after_map
        )
        assert reserved_increased

        # TEST 12: Update delivery status and verify analytics dashboard updates
        disp_resp = client.patch(
            f"/api/deliveries/{pending_delivery['id']}/status",
            headers=log_h,
            json={"delivery_status": "in_transit", "status_note": "Convoy departed via bypass", "progress_percent": 55},
        )
        assert disp_resp.status_code == 200

        done_resp = client.patch(
            f"/api/deliveries/{pending_delivery['id']}/status",
            headers=field_h,
            json={"delivery_status": "delivered", "status_note": "Supplies handed over at shelter", "progress_percent": 100},
        )
        assert done_resp.status_code == 200

        analytics = client.get("/api/analytics/overview", headers=admin_h).json()
        assert analytics["kpis"]["completed_deliveries"] >= 1
        assert analytics["kpis"]["agent_executions"] >= 6

        # TEST 14 & 15: Complete Flood Emergency Simulation & Operational Report
        sim_start = client.post("/api/simulation/start", headers=coord_h)
        assert sim_start.status_code == 200, sim_start.text
        sim_data = sim_start.json()
        assert sim_data["simulation_state"]["status"] == "awaiting_approval"

        sim_state = client.get("/api/simulation/state", headers=coord_h).json()
        assert len(sim_state["agent_runs"]) == 6
        sim_approvals = [a for a in sim_state["approvals"] if a["status"] == "pending"]
        assert len(sim_approvals) >= 1

        # Approve simulated orders
        for appr in sim_approvals:
            dec = client.post(
                f"/api/approvals/{appr['id']}/decide",
                headers=coord_h,
                json={"decision": "approved", "comments": "Simulation human approval"},
            )
            assert dec.status_code == 200

        # Advance simulated GPS deliveries to completion
        for _ in range(4):
            adv = client.post("/api/simulation/advance", headers=coord_h)
            assert adv.status_code == 200

        rep = client.get("/api/simulation/report", headers=coord_h)
        assert rep.status_code == 200
        report_json = rep.json()
        assert report_json["is_simulated"] is True
        assert report_json["total_allocated_units"] > 0
        assert len(report_json["delivery_orders"]) >= 1

        # Cleanup simulation without affecting real operational records
        reset_resp = client.post("/api/simulation/reset", headers=coord_h)
        assert reset_resp.status_code == 200
        real_analytics = client.get("/api/analytics/overview", headers=admin_h).json()
        assert real_analytics["kpis"]["completed_deliveries"] >= 1


def test_optimisation_constraints_no_over_allocation_and_vehicle_cap():
    """TEST 7 & TEST 8: Deterministic verification of inventory conservation and vehicle capacity constraints."""
    reqs = [
        RequestInput("r1", "Zone 1", 13.01, 80.22, "drinking_water", 1000, "critical", 4000),
        RequestInput("r2", "Zone 2", 13.05, 80.25, "drinking_water", 800, "high", 1500),
    ]
    # Only 900 available total in inventory!
    invs = [
        InventoryInput("i1", "w1", "Hub 1", 13.10, 80.20, "Water", "drinking_water", 900),
    ]
    # Only one vehicle with capacity 600!
    vehs = [
        VehicleInput("v1", "TRK-TEST-1", "Truck", 600, "w1", 13.10, 80.20),
    ]
    res = optimise_resource_allocation(reqs, invs, vehs)
    total_allocated = sum(a["allocated_quantity"] for a in res["allocations"])
    assert total_allocated <= 900  # Never over-allocates inventory (TEST 7)
    assert total_allocated <= 600  # Never exceeds vehicle capacity (TEST 8)
    assert total_allocated == 600
    assert len(res["unfulfilled_demand"]) >= 1
