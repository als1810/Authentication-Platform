import unittest

from app.risk import LoginContext, RiskEngine, RiskLevel


class RiskEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = RiskEngine()

    def test_trusted_context_has_low_risk_and_standard_mfa(self) -> None:
        decision = self.engine.evaluate(LoginContext(trusted_device=True, known_browser=True))

        self.assertEqual(decision.score, 0)
        self.assertEqual(decision.level, RiskLevel.LOW)
        self.assertEqual(decision.required_assurance, ("password", "totp"))
        self.assertEqual([factor.code for factor in decision.factors], ["trusted_device", "known_browser"])

    def test_new_browser_requires_device_verification(self) -> None:
        decision = self.engine.evaluate(LoginContext(new_browser=True, odd_login_time=True, trusted_device=True))

        self.assertEqual(decision.score, 8)
        self.assertEqual(decision.level, RiskLevel.LOW)

        medium_decision = self.engine.evaluate(LoginContext(new_browser=True, new_country=True))
        self.assertEqual(medium_decision.score, 48)
        self.assertEqual(medium_decision.level, RiskLevel.MEDIUM)
        self.assertIn("device_verification", medium_decision.required_assurance)

    def test_suspicious_context_requires_human_approval(self) -> None:
        decision = self.engine.evaluate(
            LoginContext(unknown_device=True, new_country=True, vpn_detected=True, failed_attempts_last_hour=3)
        )

        self.assertEqual(decision.score, 90)
        self.assertEqual(decision.level, RiskLevel.HIGH)
        self.assertEqual(decision.required_assurance[-1], "human_approval")
        self.assertEqual(len(decision.factors), 4)

    def test_score_is_bounded_to_one_hundred(self) -> None:
        decision = self.engine.evaluate(
            LoginContext(
                unknown_device=True,
                new_browser=True,
                new_country=True,
                vpn_detected=True,
                failed_attempts_last_hour=1,
                odd_login_time=True,
                impossible_travel=True,
            )
        )

        self.assertEqual(decision.score, 100)

    def test_negative_failed_attempts_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.engine.evaluate(LoginContext(failed_attempts_last_hour=-1))


if __name__ == "__main__":
    unittest.main()
