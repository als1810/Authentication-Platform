from datetime import UTC, datetime
import unittest

import pyotp

from app.approval import ApprovalEngine, ApprovalPolicy, Decision
from app.audit import AuditLedger
from app.auth import AuthenticationService
from app.auth.adaptive import AdaptiveLoginService
from app.risk import LoginContext, RiskEngine


class AdaptiveLoginTests(unittest.TestCase):
    def setUp(self) -> None:
        self.auth = AuthenticationService(jwt_secret="adaptive-test-secret-that-is-long-enough-to-be-secure")
        self.user = self.auth.register(email="aarav@example.com", password="VerySecurePassword!42")
        self.secret, _ = self.auth.begin_totp_enrollment(user_id=self.user.id)
        self.auth.confirm_totp_enrollment(user_id=self.user.id, code=pyotp.TOTP(self.secret).now())
        self.approvals = ApprovalEngine(clock=lambda: datetime.now(UTC))
        self.approvals.register_policy(ApprovalPolicy("high-risk-login", "High risk login", frozenset({"priya"}), 1))
        self.audit = AuditLedger()
        self.service = AdaptiveLoginService(auth=self.auth, risk=RiskEngine(), approvals=self.approvals, audit=self.audit)

    def start(self, context: LoginContext, policy_id: str | None = None):
        return self.service.start(
            email="aarav@example.com",
            password="VerySecurePassword!42",
            totp_code=pyotp.TOTP(self.secret).now(),
            context=context,
            approval_policy_id=policy_id,
        )

    def test_low_risk_login_issues_session_and_audits_decision(self) -> None:
        result = self.start(LoginContext(trusted_device=True, known_browser=True))

        self.assertEqual(result.status, "authenticated")
        self.assertIsNotNone(result.tokens)
        self.assertTrue(self.audit.verify().valid)
        self.assertEqual([event.event_type for event in self.audit.events()], ["login.requested", "risk.calculated", "session.created"])

    def test_high_risk_login_requires_approval_before_session(self) -> None:
        pending = self.start(LoginContext(unknown_device=True, new_country=True, vpn_detected=True, failed_attempts_last_hour=2), "high-risk-login")
        self.assertEqual(pending.status, "approval_pending")
        self.assertIsNone(pending.tokens)

        completed = self.service.respond_to_approval(request_id=pending.approval_request_id or "", approver_id="priya", decision=Decision.APPROVE)
        self.assertIsNotNone(completed)
        self.assertEqual(completed.status, "authenticated")
        self.assertIsNotNone(completed.tokens)
        self.assertTrue(self.audit.verify().valid)

    def test_high_risk_login_requires_a_policy(self) -> None:
        with self.assertRaisesRegex(ValueError, "approval_policy_id"):
            self.start(LoginContext(unknown_device=True, new_country=True, vpn_detected=True, failed_attempts_last_hour=2))

    def test_medium_risk_does_not_issue_session(self) -> None:
        result = self.start(LoginContext(new_browser=True, new_country=True))
        self.assertEqual(result.status, "device_verification_required")
        self.assertIsNone(result.tokens)


if __name__ == "__main__":
    unittest.main()
