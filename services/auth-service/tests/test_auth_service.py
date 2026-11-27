import sys
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient


SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_DIR))

import main as auth_main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(auth_main, "IS_SQLITE", True)
    monkeypatch.setattr(auth_main, "DB_PATH", tmp_path / "auth-test.sqlite3")
    monkeypatch.setattr(auth_main, "JWT_SECRET", "test-secret-key-for-auth-service")
    monkeypatch.setattr(auth_main, "JWT_ALGORITHM", "HS256")
    monkeypatch.setattr(auth_main, "JWT_ISSUER", "sport-court-auth-test")
    monkeypatch.setattr(auth_main, "JWT_TTL_SECONDS", 3600)
    monkeypatch.setattr(auth_main, "GOOGLE_CLIENT_ID", "")
    monkeypatch.setenv("AUTH_SEED_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("AUTH_SEED_ADMIN_PASSWORD", "AdminPassword123")
    monkeypatch.setenv("AUTH_SEED_ADMIN_NAME", "Test Admin")
    with TestClient(auth_main.app) as test_client:
        yield test_client


def register(client, email="customer@example.com", password="CustomerPass123"):
    return client.post(
        "/api/v1/auth/register",
        json={"full_name": "Test Customer", "email": email, "password": password},
    )


def login(client, email, password):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_reports_database_available(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "auth-service", "database": "ok"}


def test_register_returns_customer_and_required_jwt_claims(client):
    response = register(client)

    assert response.status_code == 201
    result = response.json()
    assert result["user"]["role"] == "CUSTOMER"
    claims = jwt.decode(
        result["access_token"],
        auth_main.JWT_SECRET,
        algorithms=["HS256"],
        issuer=auth_main.JWT_ISSUER,
    )
    assert claims["sub"] == str(result["user"]["id"])
    assert claims["role"] == "CUSTOMER"
    assert claims["full_name"] == "Test Customer"
    assert claims["email"] == "customer@example.com"
    assert "exp" in claims


def test_register_rejects_duplicate_email_case_insensitively(client):
    assert register(client).status_code == 201

    response = register(client, email="CUSTOMER@example.com")

    assert response.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"full_name": "Customer", "email": "not-an-email", "password": "CustomerPass123"},
        {"full_name": "Customer", "email": "customer@example.com", "password": "short"},
        {"full_name": "   ", "email": "customer@example.com", "password": "CustomerPass123"},
    ],
)
def test_register_rejects_invalid_input(client, payload):
    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422


def test_login_accepts_valid_credentials_and_rejects_invalid_credentials(client):
    assert register(client).status_code == 201

    valid = login(client, "customer@example.com", "CustomerPass123")
    invalid = login(client, "customer@example.com", "WrongPassword123")
    unknown = login(client, "missing@example.com", "WrongPassword123")

    assert valid.status_code == 200
    assert valid.json()["user"]["role"] == "CUSTOMER"
    assert invalid.status_code == 401
    assert unknown.status_code == 401
    assert invalid.json() == unknown.json()


def test_profile_requires_authentication_and_can_be_updated(client):
    assert client.get("/api/v1/users/me").status_code == 401
    registered = register(client).json()
    headers = bearer(registered["access_token"])

    current = client.get("/api/v1/users/me", headers=headers)
    updated = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"full_name": "Updated Customer", "phone": "+84912345678"},
    )
    invalid_phone = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"full_name": "Updated Customer", "phone": "123"},
    )

    assert current.status_code == 200
    assert current.json()["email"] == "customer@example.com"
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Updated Customer"
    assert updated.json()["phone"] == "0912345678"
    assert invalid_phone.status_code == 422


def test_admin_can_list_users_filter_roles_and_change_account_role(client):
    customer = register(client).json()
    admin = login(client, "admin@example.com", "AdminPassword123").json()
    admin_headers = bearer(admin["access_token"])

    denied = client.get("/api/v1/admin/users", headers=bearer(customer["access_token"]))
    promoted = client.patch(
        f"/api/v1/admin/users/{customer['user']['id']}/role",
        headers=admin_headers,
        json={"role": "OWNER"},
    )
    owners = client.get("/api/v1/admin/owners", headers=admin_headers)
    customers = client.get("/api/v1/admin/users?role=CUSTOMER", headers=admin_headers)

    assert denied.status_code == 403
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "OWNER"
    assert any(user["id"] == customer["user"]["id"] for user in owners.json())
    assert all(user["role"] == "CUSTOMER" for user in customers.json())


def test_admin_can_deactivate_user_and_revokes_existing_token(client):
    customer = register(client).json()
    admin = login(client, "admin@example.com", "AdminPassword123").json()
    admin_headers = bearer(admin["access_token"])

    deactivated = client.patch(
        f"/api/v1/admin/users/{customer['user']['id']}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    revoked = client.get("/api/v1/users/me", headers=bearer(customer["access_token"]))
    login_again = login(client, "customer@example.com", "CustomerPass123")

    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert revoked.status_code == 401
    assert login_again.status_code == 401


def test_admin_cannot_deactivate_or_demote_self_or_last_active_admin(client):
    admin = login(client, "admin@example.com", "AdminPassword123").json()
    headers = bearer(admin["access_token"])
    user_id = admin["user"]["id"]

    deactivate_self = client.patch(
        f"/api/v1/admin/users/{user_id}/status",
        headers=headers,
        json={"is_active": False},
    )
    demote_self = client.patch(
        f"/api/v1/admin/users/{user_id}/role",
        headers=headers,
        json={"role": "CUSTOMER"},
    )

    assert deactivate_self.status_code == 409
    assert demote_self.status_code == 409


def test_google_login_reports_unconfigured_oauth(client):
    response = client.post("/api/v1/auth/google", json={"credential": "x" * 20})

    assert response.status_code == 503
    assert response.json()["detail"] == "Google OAuth is not configured"
