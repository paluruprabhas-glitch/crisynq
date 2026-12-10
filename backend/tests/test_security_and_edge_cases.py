import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BACKEND_ROOT / 'test_crisynq_e2e.db').as_posix()}")

from app.core.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.security.guardrails import InMemoryRateLimitMiddleware, sanitize_text  # noqa: E402


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_unauthenticated_and_tampered_tokens_rejected():
    with TestClient(app) as client:
        protected = [
            ("GET", "/api/incidents"),
            ("GET", "/api/inventory"),
            ("GET", "/api/approvals"),
            ("GET", "/api/deliveries"),
            ("GET", "/api/audit-logs"),
            ("GET", "/api/auth/users"),
            ("GET", "/api/auth/me"),
        ]
        for method, path in protected:
            res = client.request(method, path)
            assert res.status_code == 401, f"{method} {path} should require auth"

        bad_header = {"Authorization": "Bearer tampered.jwt.token"}
        assert client.get("/api/auth/me", headers=bad_header).status_code == 401


def test_privilege_escalation_weak_password_and_account_disable():
    with TestClient(app) as client:
        # Weak password rejected
        weak = client.post(
            "/api/auth/register",
            json={
                "email": "weakpass@crisynq.org",
                "full_name": "Weak User",
                "password": "onlyletters",
                "role_name": "field_responder",
            },
        )
        assert weak.status_code == 422

        # Attempting to self-register as super_admin is safely downgraded to field_responder
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "escalation-check@crisynq.org",
                "full_name": "Escalation Tester",
                "password": "ValidPassword123",
                "role_name": "super_admin",
            },
        )
        assert reg.status_code in (201, 409)
        if reg.status_code == 201:
            assert reg.json()["user"]["role"] == "field_responder"
            target_id = reg.json()["user"]["id"]
            user_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        else:
            user_headers = _login(client, "escalation-check@crisynq.org", "ValidPassword123")
            target_id = client.get("/api/auth/me", headers=user_headers).json()["id"]

        # Non-admin cannot access user management or audit logs
        assert client.get("/api/auth/users", headers=user_headers).status_code == 403
        assert client.get("/api/audit-logs", headers=user_headers).status_code == 403

        # Super Admin cannot demote/deactivate self
        admin_h = _login(client, "admin@crisynq.org", "CrisynqAdmin!2026")
        admin_id = client.get("/api/auth/me", headers=admin_h).json()["id"]
        self_lock = client.patch(
            f"/api/auth/users/{admin_id}/role",
            headers=admin_h,
            json={"role_name": "field_responder", "is_active": False},
        )
        assert self_lock.status_code == 400

        # Disable test user and verify blocked login & token usage
        disable_resp = client.patch(
            f"/api/auth/users/{target_id}/role",
            headers=admin_h,
            json={"role_name": "field_responder", "is_active": False},
        )
        assert disable_resp.status_code == 200
        assert client.get("/api/auth/me", headers=user_headers).status_code == 401
        disabled_login = client.post(
            "/api/auth/login",
            json={"email": "escalation-check@crisynq.org", "password": "ValidPassword123"},
        )
        assert disabled_login.status_code == 403


def test_security_headers_xss_sanitization_and_production_reset_masking(monkeypatch):
    cleaned = sanitize_text('<iframe src="x"></iframe><script>alert(1)</script>javascript:void(0) onerror=alert(1) Safe')
    assert "<script" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()
    assert "javascript:" not in cleaned.lower()
    assert "onerror=" not in cleaned.lower()
    assert "Safe" in cleaned

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert health.headers["Permissions-Policy"] == "geolocation=(), microphone=(), camera=()"
        assert health.headers["Cross-Origin-Opener-Policy"] == "same-origin"

        # Verify forgot-password never exposes demo_reset_token in production mode
        settings = get_settings()
        monkeypatch.setattr(settings, "APP_ENV", "production")
        forgot = client.post("/api/auth/forgot-password", json={"email": "coordinator@crisynq.org"})
        assert forgot.status_code == 200
        assert "demo_reset_token" not in forgot.json()


def test_rate_limiter_returns_clean_429_and_error_paths():
    mini_app = FastAPI()
    mini_app.add_middleware(InMemoryRateLimitMiddleware, requests_per_minute=10)

    @mini_app.get("/ping")
    def ping():
        return {"ok": True}

    with TestClient(mini_app) as mini_client:
        for _ in range(10):
            assert mini_client.get("/ping").status_code == 200
        limited = mini_client.get("/ping")
        assert limited.status_code == 429
        assert "Rate limit exceeded" in limited.json()["detail"]

    with TestClient(app) as client:
        coord_h = _login(client, "coordinator@crisynq.org", "CrisynqCoord!2026")
        assert client.get("/api/incidents/nonexistent-id", headers=coord_h).status_code == 404
        assert client.post("/api/orchestrate/nonexistent-id", headers=coord_h).status_code == 404
        assert (
            client.post(
                "/api/approvals/nonexistent-id/decide",
                headers=coord_h,
                json={"decision": "approved", "comments": "none"},
            ).status_code
            == 404
        )
        # Duplicate vehicle code rejected cleanly
        log_h = _login(client, "logistics@crisynq.org", "CrisynqLog!2026")
        dup_veh = client.post(
            "/api/vehicles",
            headers=log_h,
            json={
                "vehicle_code": "CRQ-TRK-101",
                "vehicle_type": "Truck",
                "capacity_units": 500,
                "current_location_name": "Depot",
                "latitude": 13.0,
                "longitude": 80.2,
            },
        )
        assert dup_veh.status_code == 409
