"""HTTP routes for password, TOTP, and session authentication."""

import os
from typing import Any

from fastapi import APIRouter, HTTPException

from app.auth import AuthenticationService

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
service = AuthenticationService(jwt_secret=os.getenv("ALS_JWT_SECRET", "development-only-secret-change-before-production-2026"))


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
