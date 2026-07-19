"""Hash-linked, tamper-evident audit event ledger.

This module provides integrity within the application ledger. In production the
latest hash should additionally be anchored in external durable storage (for
example, a SIEM or object-lock bucket) to detect full-ledger replacement.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any, Callable
from uuid import uuid4

GENESIS_HASH = "0" * 64


@dataclass(frozen=True, slots=True)
class AuditEvent:
    """An immutable security event linked to its predecessor by a SHA-256 hash."""

    id: str
    sequence: int
    occurred_at: datetime
    actor_id: str
    event_type: str
    payload: dict[str, Any]
    previous_hash: str
    event_hash: str

    def canonical_content(self) -> str:
        """Return the stable event representation used for integrity hashing."""
        return json.dumps(
            {
                "actor_id": self.actor_id,
                "event_type": self.event_type,
                "id": self.id,
                "occurred_at": self.occurred_at.isoformat(),
                "payload": self.payload,
                "previous_hash": self.previous_hash,
                "sequence": self.sequence,
            },
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "sequence": self.sequence,
            "occurred_at": self.occurred_at.isoformat(),
            "actor_id": self.actor_id,
            "event_type": self.event_type,
            "payload": self.payload,
            "previous_hash": self.previous_hash,
            "event_hash": self.event_hash,
        }


@dataclass(frozen=True, slots=True)
class ChainVerification:
    valid: bool
    checked_events: int
    broken_sequence: int | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "checked_events": self.checked_events,
            "broken_sequence": self.broken_sequence,
            "reason": self.reason,
        }


class AuditLedger:
    """In-memory audit ledger with concurrency-safe append and verification.

    The interface is persistence-ready: a repository can later load events and
    preserve the same canonical hashing contract in PostgreSQL.
    """

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._events: list[AuditEvent] = []
        self._lock = Lock()
        self._clock = clock or (lambda: datetime.now(UTC))

    def append(self, *, actor_id: str, event_type: str, payload: dict[str, Any] | None = None) -> AuditEvent:
        """Append an event and cryptographically bind it to the preceding event."""
        if not actor_id.strip():
            raise ValueError("actor_id is required")
        if not event_type.strip():
            raise ValueError("event_type is required")

        with self._lock:
            sequence = len(self._events) + 1
            previous_hash = self._events[-1].event_hash if self._events else GENESIS_HASH
            occurred_at = self._clock()
            # Ensure strictly increasing timestamps for sequential events
            if self._events and occurred_at <= self._events[-1].occurred_at:
                occurred_at = self._events[-1].occurred_at + timedelta(microseconds=1)
            draft = AuditEvent(
                id=str(uuid4()),
                sequence=sequence,
                occurred_at=occurred_at,
                actor_id=actor_id,
                event_type=event_type,
                payload=payload or {},
                previous_hash=previous_hash,
                event_hash="",
            )
            event = replace(draft, event_hash=self._hash(draft.canonical_content()))
            self._events.append(event)
            return event

    def events(self) -> tuple[AuditEvent, ...]:
        """Return an immutable snapshot ordered by sequence."""
        with self._lock:
            return tuple(self._events)

    def verify(self) -> ChainVerification:
        """Verify sequence, predecessor links, and event content hashes."""
        with self._lock:
            expected_previous_hash = GENESIS_HASH
            for expected_sequence, event in enumerate(self._events, start=1):
                if event.sequence != expected_sequence:
                    return ChainVerification(False, expected_sequence - 1, event.sequence, "Event sequence is not contiguous.")
                if event.previous_hash != expected_previous_hash:
                    return ChainVerification(False, expected_sequence - 1, event.sequence, "Previous hash does not match the ledger chain.")
                expected_hash = self._hash(event.canonical_content())
                if event.event_hash != expected_hash:
                    return ChainVerification(False, expected_sequence - 1, event.sequence, "Event content hash does not match.")
                expected_previous_hash = event.event_hash
            return ChainVerification(True, len(self._events))

    @staticmethod
    def _hash(content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()
