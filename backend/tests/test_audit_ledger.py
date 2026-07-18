from dataclasses import replace
from datetime import UTC, datetime, timedelta
import unittest

from app.audit import AuditLedger


class AuditLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        start = datetime(2026, 7, 19, 9, 0, tzinfo=UTC)
        self.times = iter((start, start + timedelta(seconds=1), start + timedelta(seconds=2)))
        self.ledger = AuditLedger(clock=lambda: next(self.times))

    def test_events_are_hash_linked_and_verify(self) -> None:
        first = self.ledger.append(actor_id="user_aarav", event_type="login.requested", payload={"ip": "203.0.113.5"})
        second = self.ledger.append(actor_id="system", event_type="risk.calculated", payload={"score": 78})

        self.assertEqual(first.sequence, 1)
        self.assertEqual(second.previous_hash, first.event_hash)
        self.assertTrue(self.ledger.verify().valid)
        self.assertEqual(self.ledger.verify().checked_events, 2)

    def test_modified_payload_breaks_chain_verification(self) -> None:
        self.ledger.append(actor_id="user_aarav", event_type="login.requested", payload={"country": "IN"})
        original = self.ledger.append(actor_id="system", event_type="risk.calculated", payload={"score": 20})
        self.ledger._events[1] = replace(original, payload={"score": 0})

        result = self.ledger.verify()
        self.assertFalse(result.valid)
        self.assertEqual(result.broken_sequence, 2)
        self.assertEqual(result.reason, "Event content hash does not match.")

    def test_reordered_events_break_chain_verification(self) -> None:
        first = self.ledger.append(actor_id="user_aarav", event_type="login.requested")
        second = self.ledger.append(actor_id="system", event_type="risk.calculated")
        self.ledger._events[:] = [second, first]

        result = self.ledger.verify()
        self.assertFalse(result.valid)
        self.assertEqual(result.broken_sequence, 2)

    def test_actor_and_event_type_are_required(self) -> None:
        with self.assertRaises(ValueError):
            self.ledger.append(actor_id=" ", event_type="login.requested")
        with self.assertRaises(ValueError):
            self.ledger.append(actor_id="user_aarav", event_type=" ")


if __name__ == "__main__":
    unittest.main()
