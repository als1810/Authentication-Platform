"""Deterministic, explainable authentication risk scoring.

The engine deliberately does not treat a single contextual signal as proof of
account compromise. It combines bounded, auditable signals into a score that
the authentication workflow can map to an appropriate step-up requirement.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum


class RiskLevel(StrEnum):
    """Risk categories used by the adaptive authentication workflow."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class LoginContext:
    """Trusted inputs collected for a login attempt.

    Production adapters will populate these values from device history, network
    reputation, and account activity rather than accepting them from clients.
    """

    unknown_device: bool = False
    new_browser: bool = False
    new_country: bool = False
    vpn_detected: bool = False
    failed_attempts_last_hour: int = 0
    odd_login_time: bool = False
    impossible_travel: bool = False
    trusted_device: bool = False
    known_browser: bool = False


@dataclass(frozen=True, slots=True)
class RiskFactor:
    """A single transparent contribution to a risk decision."""

    code: str
    label: str
    points: int
    explanation: str

    def to_dict(self) -> dict[str, str | int]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class RiskDecision:
    """The evaluated score plus all evidence used to derive it."""

    score: int
    level: RiskLevel
    required_assurance: tuple[str, ...]
    factors: tuple[RiskFactor, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "score": self.score,
            "level": self.level.value,
            "required_assurance": list(self.required_assurance),
            "factors": [factor.to_dict() for factor in self.factors],
        }


_ASSURANCE_BY_LEVEL: dict[RiskLevel, tuple[str, ...]] = {
    RiskLevel.LOW: ("password", "totp"),
    RiskLevel.MEDIUM: ("password", "totp", "device_verification"),
    RiskLevel.HIGH: ("password", "totp", "human_approval"),
}


class RiskEngine:
    """Evaluate an authentication context using explicit, bounded rules."""

    def evaluate(self, context: LoginContext) -> RiskDecision:
        if context.failed_attempts_last_hour < 0:
            raise ValueError("failed_attempts_last_hour cannot be negative")

        factors: list[RiskFactor] = []

        def add(condition: bool, code: str, label: str, points: int, explanation: str) -> None:
            if condition:
                factors.append(RiskFactor(code, label, points, explanation))

        add(context.unknown_device, "unknown_device", "New device", 25, "No trusted device matches this request.")
        add(context.new_browser, "new_browser", "New browser", 18, "This browser has not been verified for the account.")
        add(context.new_country, "new_country", "New country", 30, "The request originates outside known account locations.")
        add(context.vpn_detected, "vpn_detected", "VPN detected", 15, "Network reputation indicates a VPN or anonymising relay.")
        add(context.failed_attempts_last_hour > 0, "failed_attempts", "Recent failed attempts", 20, f"{context.failed_attempts_last_hour} failed attempt(s) occurred in the last hour.")
        add(context.odd_login_time, "odd_login_time", "Unusual sign-in time", 10, "The request is outside the account's normal sign-in window.")
        add(context.impossible_travel, "impossible_travel", "Impossible travel", 35, "The prior account location cannot be reached in the observed time.")
        add(context.trusted_device, "trusted_device", "Trusted device", -20, "This device has an active trusted-device record.")
        add(context.known_browser, "known_browser", "Known browser", -10, "This browser was previously verified for the account.")

        score = max(0, min(100, sum(factor.points for factor in factors)))
        level = self._level_for(score)
        return RiskDecision(
            score=score,
            level=level,
            required_assurance=_ASSURANCE_BY_LEVEL[level],
            factors=tuple(factors),
        )

    @staticmethod
    def _level_for(score: int) -> RiskLevel:
        if score <= 30:
            return RiskLevel.LOW
        if score <= 70:
            return RiskLevel.MEDIUM
        return RiskLevel.HIGH
