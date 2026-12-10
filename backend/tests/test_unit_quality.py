import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BACKEND_ROOT / 'test_crisynq_e2e.db').as_posix()}")

from fastapi.testclient import TestClient  # noqa: E402

from app.integrations.routing_client import compute_candidate_routes, haversine_km  # noqa: E402
from app.integrations.weather_client import fetch_weather_observation  # noqa: E402
from app.main import app  # noqa: E402
from app.security.guardrails import sanitize_text, sanitize_untrusted_dict  # noqa: E402


def test_guardrails_sanitize_untrusted_payloads():
    raw = "  <script>alert(1)</script>Flood sector\x00\x07  "
    cleaned = sanitize_text(raw, max_len=100)
    assert "<script>" not in cleaned.lower()
    assert "\x00" not in cleaned
    assert cleaned.endswith("Flood sector")

    nested = sanitize_untrusted_dict({"note": "<script>bad</script>ok", "items": ["<script>x</script>a"]})
    assert nested["note"] == "badok"
    assert nested["items"][0] == "xa"


def test_haversine_and_simulated_external_adapters():
    dist = haversine_km(13.0827, 80.2707, 13.0012, 80.2565)
    assert 8.0 <= dist <= 11.0

    import asyncio

    weather = asyncio.run(fetch_weather_observation("Test Basin", 13.0, 80.2, force_simulated=True))
    assert weather["is_simulated"] is True
    assert "Simulated" in weather["data_source"]

    routes = asyncio.run(
        compute_candidate_routes(
            origin_name="Hub A",
            orig_lat=13.1,
            orig_lng=80.2,
            dest_name="Zone B",
            dest_lat=13.0,
            dest_lng=80.25,
            road_disruptions=[{"road": "Main Causeway"}],
            force_simulated=True,
        )
    )
    assert len(routes) == 2
    assert all(r["safety_status"] != "VERIFIED_SAFE" for r in routes)
    assert any(r["is_recommended"] for r in routes)


def test_password_recovery_and_negative_inventory_guard():
    with TestClient(app) as client:
        # Register a temporary responder and verify forgot/reset password flow
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "recovery-test@crisynq.org",
                "full_name": "Recovery Tester",
                "password": "InitialPassword!1",
                "role_name": "field_responder",
                "organization": "Test Unit",
            },
        )
        assert reg.status_code in (201, 409)

        forgot = client.post("/api/auth/forgot-password", json={"email": "recovery-test@crisynq.org"})
        assert forgot.status_code == 200
        token = forgot.json()["demo_reset_token"]

        reset = client.post(
            "/api/auth/reset-password",
            json={
                "email": "recovery-test@crisynq.org",
                "reset_token": token,
                "new_password": "UpdatedPassword!2",
            },
        )
        assert reset.status_code == 200

        login = client.post(
            "/api/auth/login",
            json={"email": "recovery-test@crisynq.org", "password": "UpdatedPassword!2"},
        )
        assert login.status_code == 200

        # Verify negative inventory adjustment is strictly blocked
        wh_login = client.post(
            "/api/auth/login",
            json={"email": "warehouse@crisynq.org", "password": "CrisynqWare!2026"},
        )
        wh_headers = {"Authorization": f"Bearer {wh_login.json()['access_token']}"}
        inv = client.get("/api/inventory", headers=wh_headers).json()
        over_deduct = client.patch(
            f"/api/inventory/{inv[0]['id']}/adjust",
            headers=wh_headers,
            json={"delta_quantity": -(inv[0]["quantity"] + 100), "reason": "Should fail"},
        )
        assert over_deduct.status_code == 409
