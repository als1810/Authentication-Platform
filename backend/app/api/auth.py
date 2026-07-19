"""HTTP routes for password, TOTP, and session authentication."""

import os
from pathlib import Path
from typing import Any

import pyotp
from fastapi import APIRouter, HTTPException

from app.auth import AuthenticationService

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
service = AuthenticationService(
    jwt_secret=os.getenv("ALS_JWT_SECRET", "development-only-secret-change-before-production-2026"),
    db_path=str(Path(__file__).resolve().parents[2] / "data" / "users.db"),
)

DEMO_EMAIL = "aarav@example.com"
DEMO_PASSWORD = "Password@123"
DEMO_USER_ID: str | None = None
DEMO_TOTP_SECRET: str | None = None
DEMO_PROVISIONING_URI: str | None = None


def _load_demo_account() -> None:
    global DEMO_USER_ID, DEMO_TOTP_SECRET, DEMO_PROVISIONING_URI
    try:
        user = service.register(email=DEMO_EMAIL, password=DEMO_PASSWORD)
        secret, uri = service.begin_totp_enrollment(user_id=user.id)
        service.confirm_totp_enrollment(user_id=user.id, code=pyotp.TOTP(secret).now())
        DEMO_USER_ID = user.id
        DEMO_TOTP_SECRET = secret
        DEMO_PROVISIONING_URI = uri
    except ValueError:
        user_id = service._user_ids_by_email.get(DEMO_EMAIL)
        if user_id:
            DEMO_USER_ID = user_id
            user = service._users_by_id[user_id]
            DEMO_TOTP_SECRET = user.totp_secret
            if DEMO_TOTP_SECRET:
                DEMO_PROVISIONING_URI = pyotp.TOTP(DEMO_TOTP_SECRET).provisioning_uri(name=user.email, issuer_name="Project ALS")


_load_demo_account()


def _error(error: ValueError) -> HTTPException:
    return HTTPException(status_code=422, detail=str(error))


@router.post("/register", status_code=201)
def register(payload: dict[str, Any]) -> dict[str, str]:
    try:
        user = service.register(email=str(payload.get("email", "")), password=str(payload.get("password", "")))
        return {"id": user.id, "email": user.email}
    except ValueError as error:
        raise _error(error) from error


@router.post("/totp/enroll")
def enroll_totp(payload: dict[str, Any]) -> dict[str, str]:
    try:
        secret, provisioning_uri = service.begin_totp_enrollment(user_id=str(payload.get("user_id", "")))
        return {"secret": secret, "provisioning_uri": provisioning_uri}
    except ValueError as error:
        raise _error(error) from error


@router.post("/totp/confirm", status_code=204)
def confirm_totp(payload: dict[str, Any]) -> None:
    try:
        service.confirm_totp_enrollment(user_id=str(payload.get("user_id", "")), code=str(payload.get("code", "")))
    except ValueError as error:
        raise _error(error) from error


@router.post("/login")
def login(payload: dict[str, Any]) -> dict[str, str | int]:
    try:
        return service.login(
            email=str(payload.get("email", "")),
            password=str(payload.get("password", "")),
            totp_code=str(payload.get("totp_code", "")),
        ).to_dict()
    except ValueError as error:
        raise _error(error) from error


@router.post("/refresh")
def refresh(payload: dict[str, Any]) -> dict[str, str | int]:
    try:
        return service.refresh(refresh_token=str(payload.get("refresh_token", ""))).to_dict()
    except ValueError as error:
        raise _error(error) from error


@router.post("/logout", status_code=204)
def logout(payload: dict[str, Any]) -> None:
    service.revoke_session(refresh_token=str(payload.get("refresh_token", "")))


@router.get("/demo")
def demo_credentials() -> dict[str, str | None]:
    if DEMO_TOTP_SECRET is None:
        raise HTTPException(status_code=500, detail="Demo account is not available")
    return {
        "email": DEMO_EMAIL,
        "password": DEMO_PASSWORD,
        "totp_secret": DEMO_TOTP_SECRET,
        "current_totp_code": pyotp.TOTP(DEMO_TOTP_SECRET).now(),
        "provisioning_uri": DEMO_PROVISIONING_URI,
    }
