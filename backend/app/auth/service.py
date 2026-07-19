"""Password, TOTP, and rotating-token authentication service."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Callable
from uuid import uuid4

import pyotp
from jose import JWTError, jwt
from passlib.context import CryptContext
from pathlib import Path
import sqlite3
from sqlite3 import Connection

PASSWORD_CONTEXT = CryptContext(schemes=["argon2"], deprecated="auto")
JWT_ALGORITHM = "HS256"


@dataclass(slots=True)
class User:
    id: str
    email: str
    password_hash: str
    totp_secret: str | None = None
    totp_enabled: bool = False


@dataclass(slots=True)
class RefreshSession:
    id: str
    user_id: str
    token_hash: str
    expires_at: datetime
    revoked: bool = False


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int

    def to_dict(self) -> dict[str, str | int]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "token_type": self.token_type,
            "expires_in": self.expires_in,
        }


class AuthenticationService:
    """Authentication MVP with safe password and refresh-token handling."""

    def __init__(
        self,
        *,
        jwt_secret: str,
        clock: Callable[[], datetime] | None = None,
        access_token_minutes: int = 15,
        refresh_token_days: int = 7,
        db_path: str | None = None,
    ) -> None:
        if len(jwt_secret) < 32:
            raise ValueError("jwt_secret must be at least 32 characters")
        self._jwt_secret = jwt_secret
        self._clock = clock or (lambda: datetime.now(UTC))
        self._access_token_minutes = access_token_minutes
        self._refresh_token_days = refresh_token_days
        self._users_by_id: dict[str, User] = {}
        self._user_ids_by_email: dict[str, str] = {}
        self._refresh_sessions: dict[str, RefreshSession] = {}
        self._lock = Lock()
        # SQLite persistence for users is enabled only when a db_path is provided.
        self._db_path = db_path
        self._conn: Connection | None = None
        if self._db_path:
            try:
                self._ensure_db()
                self._load_users_from_db()
            except Exception:
                # If persistence setup fails, continue with in-memory store
                self._conn = None

    def register(self, *, email: str, password: str) -> User:
        normalised_email = email.strip().lower()
        if "@" not in normalised_email:
            raise ValueError("a valid email address is required")
        if len(password) < 12:
            raise ValueError("password must be at least 12 characters")
        with self._lock:
            if normalised_email in self._user_ids_by_email:
                raise ValueError("an account with this email already exists")
            user = User(str(uuid4()), normalised_email, PASSWORD_CONTEXT.hash(password))
            self._users_by_id[user.id] = user
            self._user_ids_by_email[normalised_email] = user.id
            if self._conn:
                self._save_user_to_db(user)
            return user

    def begin_totp_enrollment(self, *, user_id: str) -> tuple[str, str]:
        """Generate a new secret. It becomes active only after verification."""
        with self._lock:
            user = self._get_user(user_id)
            secret = pyotp.random_base32()
            user.totp_secret = secret
            if self._conn:
                self._save_user_to_db(user)
            uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Project ALS")
            return secret, uri

    def confirm_totp_enrollment(self, *, user_id: str, code: str) -> None:
        with self._lock:
            user = self._get_user(user_id)
            if not user.totp_secret or not self._verify_totp(user.totp_secret, code):
                raise ValueError("invalid TOTP verification code")
            user.totp_enabled = True
            if self._conn:
                self._save_user_to_db(user)

    def login(self, *, email: str, password: str, totp_code: str) -> TokenPair:
        with self._lock:
            user = self._verify_primary_authentication(email=email, password=password, totp_code=totp_code)
            return self._issue_tokens(user.id)

    def verify_primary_authentication(self, *, email: str, password: str, totp_code: str) -> User:
        """Verify password and TOTP without issuing a session yet.

        Adaptive login uses this boundary before applying risk-based controls.
        """
        with self._lock:
            return self._verify_primary_authentication(email=email, password=password, totp_code=totp_code)

    def issue_session_for_user(self, *, user_id: str) -> TokenPair:
        """Issue tokens after an external assurance workflow has completed."""
        with self._lock:
            self._get_user(user_id)
            return self._issue_tokens(user_id)

    def refresh(self, *, refresh_token: str) -> TokenPair:
        with self._lock:
            token_hash = self._hash_token(refresh_token)
            session = next((item for item in self._refresh_sessions.values() if secrets.compare_digest(item.token_hash, token_hash)), None)
            if session is None or session.revoked or self._clock() >= session.expires_at:
                raise ValueError("refresh token is invalid or expired")
            session.revoked = True
            return self._issue_tokens(session.user_id)

    def revoke_session(self, *, refresh_token: str) -> None:
        with self._lock:
            token_hash = self._hash_token(refresh_token)
            for session in self._refresh_sessions.values():
                if secrets.compare_digest(session.token_hash, token_hash):
                    session.revoked = True
                    return

    def revoke_all_sessions(self, *, user_id: str) -> int:
        with self._lock:
            self._get_user(user_id)
            revoked = 0
            for session in self._refresh_sessions.values():
                if session.user_id == user_id and not session.revoked:
                    session.revoked = True
                    revoked += 1
            return revoked

    def decode_access_token(self, token: str) -> dict[str, str]:
        try:
            claims = jwt.decode(token, self._jwt_secret, algorithms=[JWT_ALGORITHM], audience="project-als")
        except JWTError as error:
            raise ValueError("access token is invalid or expired") from error
        if claims.get("type") != "access" or not claims.get("sub"):
            raise ValueError("access token claims are invalid")
        return {"user_id": str(claims["sub"]), "session_id": str(claims["sid"])}

    def _issue_tokens(self, user_id: str) -> TokenPair:
        now = self._clock()
        refresh_token = secrets.token_urlsafe(48)
        session = RefreshSession(
            id=str(uuid4()),
            user_id=user_id,
            token_hash=self._hash_token(refresh_token),
            expires_at=now + timedelta(days=self._refresh_token_days),
        )
        self._refresh_sessions[session.id] = session
        access_expires_at = now + timedelta(minutes=self._access_token_minutes)
        access_token = jwt.encode(
            {
                "sub": user_id,
                "sid": session.id,
                "type": "access",
                "aud": "project-als",
                "iat": int(now.timestamp()),
                "exp": int(access_expires_at.timestamp()),
            },
            self._jwt_secret,
            algorithm=JWT_ALGORITHM,
        )
        return TokenPair(access_token, refresh_token, "bearer", self._access_token_minutes * 60)

    def _get_user(self, user_id: str) -> User:
        user = self._users_by_id.get(user_id)
        if user is None:
            raise ValueError("user was not found")
        return user

    # --- SQLite persistence helpers ---
    def _ensure_db(self) -> None:
        path = Path(self._db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        cur = self._conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                totp_secret TEXT,
                totp_enabled INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        self._conn.commit()

    def _load_users_from_db(self) -> None:
        if not self._conn:
            return
        cur = self._conn.cursor()
        cur.execute("SELECT id, email, password_hash, totp_secret, totp_enabled FROM users")
        rows = cur.fetchall()
        for id_, email, password_hash, totp_secret, totp_enabled in rows:
            user = User(id_, email, password_hash, totp_secret, bool(totp_enabled))
            self._users_by_id[id_] = user
            self._user_ids_by_email[email] = id_

    def _save_user_to_db(self, user: User) -> None:
        if not self._conn:
            return
        cur = self._conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO users (id, email, password_hash, totp_secret, totp_enabled) VALUES (?, ?, ?, ?, ?)",
            (user.id, user.email, user.password_hash, user.totp_secret, 1 if user.totp_enabled else 0),
        )
        self._conn.commit()

    def _verify_primary_authentication(self, *, email: str, password: str, totp_code: str) -> User:
        user_id = self._user_ids_by_email.get(email.strip().lower())
        user = self._users_by_id.get(user_id) if user_id else None
        if user is None or not PASSWORD_CONTEXT.verify(password, user.password_hash):
            raise ValueError("invalid email or password")
        if not user.totp_enabled or not user.totp_secret:
            raise ValueError("TOTP enrollment is required before login")
        if not self._verify_totp(user.totp_secret, totp_code):
            raise ValueError("invalid TOTP verification code")
        return user

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _verify_totp(secret: str, code: str) -> bool:
        return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
