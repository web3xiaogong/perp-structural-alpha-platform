from __future__ import annotations

from dataclasses import dataclass

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.models import RewardEstimate


@dataclass(frozen=True)
class RewardModel:
    """Scenario-only reward estimate; never changes the base risk gate."""

    def estimate(
        self,
        venue: Venue,
        epoch: str,
        expected_points: float | None,
        token_probability: float | None,
        token_values: dict[str, float | None],
        notional: float,
        source_as_of: int | None,
    ) -> RewardEstimate:
        if notional <= 0:
            raise ValueError("notional must be positive")
        rewards = {
            scenario: (
                None
                if expected_points is None or token_probability is None or value is None
                else expected_points * token_probability * value / notional * 10_000
            )
            for scenario, value in token_values.items()
        }
        confidence = 0.0 if expected_points is None or token_probability is None else max(0.0, min(1.0, token_probability))
        return RewardEstimate(venue, epoch, expected_points, token_probability, token_values, rewards, confidence, source_as_of)

