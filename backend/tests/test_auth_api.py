from datetime import UTC, datetime

import pyotp
from fastapi.testclient import TestClient

from app.main import app


def test_register_totp_enrollment_and_confirmation_flow() -> None:
    client = TestClient(app)

    email = "newuser@example.com"
    password = "Str0ngPassword!42"

    register_response = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert register_response.status_code == 201
    user_data = register_response.json()
    assert user_data["email"] == email
    user_id = user_data["id"]

    enroll_response = client.post("/api/v1/auth/totp/enroll", json={"user_id": user_id})
    assert enroll_response.status_code == 200
    enrollment = enroll_response.json()
    assert enrollment["secret"]
    assert enrollment["provisioning_uri"]

    totp = pyotp.TOTP(enrollment["secret"]).now()
    confirm_response = client.post("/api/v1/auth/totp/confirm", json={"user_id": user_id, "code": totp})
    assert confirm_response.status_code == 204

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "totp_code": pyotp.TOTP(enrollment["secret"]).now()},
    )
    assert login_response.status_code == 200
    login_data = login_response.json()
    assert "access_token" in login_data
    assert "refresh_token" in login_data
    assert login_data["token_type"] == "bearer"


def test_totp_confirm_rejects_invalid_code() -> None:
    client = TestClient(app)

    email = "invalidcode@example.com"
    password = "AnotherSecurePass!42"

    register_response = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert register_response.status_code == 201
    user_id = register_response.json()["id"]

    enroll_response = client.post("/api/v1/auth/totp/enroll", json={"user_id": user_id})
    assert enroll_response.status_code == 200

    confirm_response = client.post("/api/v1/auth/totp/confirm", json={"user_id": user_id, "code": "000000"})
    assert confirm_response.status_code == 422
    assert "invalid TOTP" in confirm_response.text
