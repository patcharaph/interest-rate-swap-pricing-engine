"""Swap NPV and mark-to-market."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .cashflows import fixed_leg_cashflows, floating_leg_cashflows
from .swap_pricing import par_swap_rate
from .yield_curve import ZeroCurve

Direction = Literal["pay_fixed", "receive_fixed"]


@dataclass(frozen=True)
class InterestRateSwap:
    notional: float
    fixed_rate: float
    maturity: float
    direction: Direction = "pay_fixed"
    fixed_freq: int = 2
    float_freq: int = 4

    def __post_init__(self):
        if self.direction not in ("pay_fixed", "receive_fixed"):
            raise ValueError("direction must be 'pay_fixed' or 'receive_fixed'")

    @classmethod
    def at_par(cls, curve: ZeroCurve, notional: float, maturity: float,
               direction: Direction = "pay_fixed", fixed_freq: int = 2,
               float_freq: int = 4) -> "InterestRateSwap":
        rate = par_swap_rate(curve, maturity, fixed_freq, float_freq)
        return cls(notional, rate, maturity, direction, fixed_freq, float_freq)

    @property
    def sign(self) -> int:
        """+1 for pay fixed (receive float), -1 for receive fixed."""
        return 1 if self.direction == "pay_fixed" else -1

    def fixed_leg(self, curve: ZeroCurve) -> pd.DataFrame:
        return fixed_leg_cashflows(curve, self.notional, self.fixed_rate, self.maturity, self.fixed_freq)

    def floating_leg(self, curve: ZeroCurve) -> pd.DataFrame:
        return floating_leg_cashflows(curve, self.notional, self.maturity, self.float_freq)

    def npv(self, curve: ZeroCurve) -> float:
        pv_float = self.floating_leg(curve)["pv"].sum()
        pv_fixed = self.fixed_leg(curve)["pv"].sum()
        return float(self.sign * (pv_float - pv_fixed))


def mark_to_market(swap: InterestRateSwap, base_curve: ZeroCurve,
                   shocked_curve: ZeroCurve) -> dict:
    """Revalue the swap on a shocked curve and report the P&L."""
    npv_base = swap.npv(base_curve)
    npv_shocked = swap.npv(shocked_curve)
    return {"npv_base": npv_base, "npv_shocked": npv_shocked, "pnl": npv_shocked - npv_base}
