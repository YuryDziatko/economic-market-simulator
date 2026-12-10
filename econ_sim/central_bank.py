"""Quarterly, deterministic monetary policy; rates are annual fractions."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class RateDecision:
    target_rate: float
    new_rate: float
    inflation: float
    output_gap: float


def decide_rate(config, current_rate: float, inflation: float, output_gap: float) -> RateDecision:
    if not all(math.isfinite(x) for x in (current_rate, inflation, output_gap)):
        raise ValueError('Non-finite monetary observation')
    # Existing neutral_interest_rate is nominal at target inflation.
    neutral_real = config.neutral_interest_rate - config.annual_inflation
    gap_weight = config.cb_output_response if config.central_bank_mode == 'dual_mandate' else 0.0
    target = neutral_real + inflation + config.cb_inflation_response * (inflation - config.annual_inflation) + gap_weight * output_gap
    target = min(0.20, max(0.0, target))
    step = config.cb_max_quarterly_change
    new = min(0.20, max(0.0, current_rate + min(step, max(-step, target-current_rate))))
    return RateDecision(target, new, inflation, output_gap)


def lagged_rate(history: list[float], lag: int) -> float:
    """History includes the current month's rate; prehistory uses initial rate."""
    return history[max(0, len(history)-1-lag)]
