"""DV01 by bump-and-revalue, and DV01 hedging."""
from __future__ import annotations

from .swap_valuation import InterestRateSwap
from .yield_curve import ZeroCurve


def dv01(swap: InterestRateSwap, curve: ZeroCurve, bump_bp: float = 1.0) -> float:
    """Change in NPV for a +1bp parallel shift of the zero curve.

    Central difference: (NPV(+bump) - NPV(-bump)) / (2 * bump).
    Sign convention: pay fixed -> positive DV01 (gains when rates rise).
    """
    up = swap.npv(curve.shifted(bump_bp))
    down = swap.npv(curve.shifted(-bump_bp))
    return (up - down) / (2 * bump_bp)


def hedge_notional(curve: ZeroCurve, current_dv01: float, hedge_maturity: float,
                   target_dv01: float = 0.0) -> float:
    """Notional of a par pay-fixed swap that moves DV01 from current to target.

    Positive result -> pay fixed that notional; negative -> receive fixed.
    """
    probe = InterestRateSwap.at_par(curve, 1_000_000, hedge_maturity, "pay_fixed")
    dv01_per_unit = dv01(probe, curve) / probe.notional
    return (target_dv01 - current_dv01) / dv01_per_unit


def hedge_swap(curve: ZeroCurve, current_dv01: float, hedge_maturity: float,
               target_dv01: float = 0.0) -> InterestRateSwap:
    """The par hedge swap itself, with direction taken from the sign of the notional."""
    n = hedge_notional(curve, current_dv01, hedge_maturity, target_dv01)
    direction = "pay_fixed" if n >= 0 else "receive_fixed"
    return InterestRateSwap.at_par(curve, abs(n), hedge_maturity, direction)
