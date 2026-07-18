from datetime import UTC, datetime, timedelta
import unittest

from app.approval import ApprovalEngine, ApprovalPolicy, ApprovalStatus, Decision


class ApprovalEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 7, 19, 10, 0, tzinfo=UTC)
        self.engine = ApprovalEngine(clock=lambda: self.now)
        self.engine.register_policy(
            ApprovalPolicy(
                id="production-deploy",
                name="Production deployment",
                approver_ids=frozenset({"priya", "rahul", "neha"}),
                required_approvals=2,
                expires_in_minutes=10,
            )
        )

    def create_request(self):
        return self.engine.create_request(
            policy_id="production-deploy",
            requester_id="aarav",
            action_type="deployment.production",
            action_payload={"service": "payments", "version": "v1.4.0"},
        )

    def test_two_distinct_approvals_complete_threshold(self) -> None:
        request = self.create_request()
        self.engine.respond(request_id=request.id, approver_id="priya", decision=Decision.APPROVE)
        result = self.engine.respond(request_id=request.id, approver_id="rahul", decision=Decision.APPROVE, comment="Reviewed rollback plan")

        self.assertEqual(result.status, ApprovalStatus.APPROVED)
        self.assertEqual(result.approval_count, 2)
        self.assertEqual(len(result.action_hash), 64)

    def test_rejection_immediately_closes_request(self) -> None:
        request = self.create_request()
        result = self.engine.respond(request_id=request.id, approver_id="priya", decision=Decision.REJECT)

        self.assertEqual(result.status, ApprovalStatus.REJECTED)
        with self.assertRaisesRegex(ValueError, "can no longer be changed"):
            self.engine.respond(request_id=request.id, approver_id="rahul", decision=Decision.APPROVE)

    def test_unauthorised_and_duplicate_responses_are_rejected(self) -> None:
        request = self.create_request()
        with self.assertRaisesRegex(ValueError, "not permitted"):
            self.engine.respond(request_id=request.id, approver_id="mallory", decision=Decision.APPROVE)
        self.engine.respond(request_id=request.id, approver_id="priya", decision=Decision.APPROVE)
        with self.assertRaisesRegex(ValueError, "already responded"):
            self.engine.respond(request_id=request.id, approver_id="priya", decision=Decision.APPROVE)

    def test_requester_cannot_be_an_approver(self) -> None:
        with self.assertRaisesRegex(ValueError, "cannot approve"):
            self.engine.create_request(
                policy_id="production-deploy",
                requester_id="priya",
                action_type="deployment.production",
                action_payload={},
            )

    def test_pending_request_expires(self) -> None:
        request = self.create_request()
        self.now += timedelta(minutes=10)

        self.assertEqual(self.engine.get_request(request.id).status, ApprovalStatus.EXPIRED)
        with self.assertRaisesRegex(ValueError, "can no longer be changed"):
            self.engine.respond(request_id=request.id, approver_id="priya", decision=Decision.APPROVE)


if __name__ == "__main__":
    unittest.main()
