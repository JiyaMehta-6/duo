"""Local prioritisation and experiment scoring (Phase 9).

Dependency-free maths with the calculation exposed, never hidden:

- **RICE** = (reach x impact x confidence) / effort — inputs are stored on the
  feature request, the score is recomputed here on every write so the number
  on screen always equals the formula (ADR-023).
- **Two-proportion z-test** for A/B variants — pooled standard error and
  `p = erfc(|z| / sqrt(2))` (two-sided) from the standard library's `math`,
  so significance is computed locally, not asserted.
"""

from __future__ import annotations

import math

RICE_FORMULA = "(reach x impact x confidence) / effort"
CONFIDENCE_MIN = 0.0
CONFIDENCE_MAX = 1.0


class InvalidScore(ValueError):
    """An input outside the documented range; callers turn this into 422."""


def rice(reach: float, impact: float, confidence: float, effort: float) -> float:
    """RICE score, rounded to 4 dp. Raises `InvalidScore` on bad inputs."""
    if reach < 0:
        raise InvalidScore("reach must be >= 0 (people per period).")
    if impact <= 0:
        raise InvalidScore("impact must be > 0 (0.25 / 0.5 / 1 / 2 / 3 scale).")
    if not CONFIDENCE_MIN < confidence <= CONFIDENCE_MAX:
        raise InvalidScore("confidence must be > 0 and <= 1 (0.5 = 50%).")
    if effort <= 0:
        raise InvalidScore("effort must be > 0 (person-months); RICE divides by it.")
    return round((reach * impact * confidence) / effort, 4)


def two_proportion_z_test(
    control_rate: float, control_n: int, variant_rate: float, variant_n: int
) -> tuple[float | None, float | None, bool]:
    """`(lift, p_value, significant)` for variant vs control.

    - `lift` = variant_rate - control_rate (absolute, in rate units).
    - Pooled two-proportion z-test; two-sided p via `erfc(|z| / sqrt(2))`.
    - Returns `(None, None, False)` when either arm has no sample — an
      undefined p-value is never reported as 0 or 1 (ADR-004).
    - `significant` = p < 0.05.
    """
    lift = round(variant_rate - control_rate, 6)
    if control_n <= 0 or variant_n <= 0:
        return lift, None, False
    pooled = (control_rate * control_n + variant_rate * variant_n) / (control_n + variant_n)
    variance = pooled * (1 - pooled) * (1 / control_n + 1 / variant_n)
    if variance <= 0:
        # Every observation identical in both arms: no evidence of a difference.
        return lift, 1.0, False
    z = lift / math.sqrt(variance)
    p_value = float(math.erfc(abs(z) / math.sqrt(2)))
    return lift, round(p_value, 6), p_value < 0.05


def quadrant(effort: float, impact: float, median_effort: float, median_impact: float) -> str:
    """Impact/effort quadrant from the current set's medians (see ADR-023)."""
    if effort <= median_effort and impact >= median_impact:
        return "quick_win"
    if effort > median_effort and impact >= median_impact:
        return "big_bet"
    if effort <= median_effort and impact < median_impact:
        return "fill_in"
    return "time_sink"
