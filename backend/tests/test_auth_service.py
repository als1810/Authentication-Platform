from datetime import UTC, datetime
import unittest

import pyotp

from app.auth import AuthenticationService


class AuthenticationServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = AuthenticationService(
            jwt_secret="test-secret-that-is-long-enough-for-safe-unit-tests",
            clock=lambda: datetime.now(UTC),
        )
        self.user = self.service.register(email="aarav@example.com", password="VerySecurePassword!42")
        self.secret, _ = self.service.begin_totp_enrollment(user_id=self.user.id)
        self.service.confirm_totp_enrollment(user_id=self.user.id, code=pyotp.TOTP(self.secret).now())

    def test_password_and_totp_login_issues_decodable_access_token(self) -> None:
        tokens = self.service.login(
            email="aarav@example.com",
            password="VerySecurePassword!42",
            totp_code=pyotp.TOTP(self.secret).now(),
        )

        claims = self.service.decode_access_token(tokens.access_token)
        self.assertEqual(claims["user_id"], self.user.id)
        self.assertEqual(tokens.token_type, "bearer")

    def test_invalid_password_and_invalid_totp_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid email or password"):
            self.service.login(email="aarav@example.com", password="wrong-password", totp_code="000000")
        with self.assertRaisesRegex(ValueError, "invalid TOTP"):
            self.service.login(email="aarav@example.com", password="VerySecurePassword!42", totp_code="000000")

    def test_refresh_token_is_rotated_and_old_token_cannot_be_reused(self) -> None:
        tokens = self.service.login(email="aarav@example.com", password="VerySecurePassword!42", totp_code=pyotp.TOTP(self.secret).now())
        replacement = self.service.refresh(refresh_token=tokens.refresh_token)

        self.assertNotEqual(tokens.refresh_token, replacement.refresh_token)
        with self.assertRaisesRegex(ValueError, "invalid or expired"):
            self.service.refresh(refresh_token=tokens.refresh_token)

    def test_logout_and_logout_all_revoke_refresh_tokens(self) -> None:
        first = self.service.login(email="aarav@example.com", password="VerySecurePassword!42", totp_code=pyotp.TOTP(self.secret).now())
        second = self.service.login(email="aarav@example.com", password="VerySecurePassword!42", totp_code=pyotp.TOTP(self.secret).now())
        self.service.revoke_session(refresh_token=first.refresh_token)
        self.assertEqual(self.service.revoke_all_sessions(user_id=self.user.id), 1)
        with self.assertRaises(ValueError):
            self.service.refresh(refresh_token=second.refresh_token)

    def test_password_policy_and_duplicate_email_are_enforced(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least 12"):
            self.service.register(email="new@example.com", password="short")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.service.register(email="AARAV@example.com", password="AnotherSecurePassword!42")


if __name__ == "__main__":
    unittest.main()
