"""Par swap rate: the fixed rate that makes a new swap worth zero."""
from __future__ import annotations

from .cashflows import fixed_leg_cashflows, floating_leg_cashflows
from .yield_curve import ZeroCurve


def annuity(curve: ZeroCurve, maturity: float, fixed_freq: int = 2) -> float:
    """PV of 1 unit of fixed rate on 1 unit of notional: sum(accrual * DF)."""
    cf = fixed_leg_cashflows(curve, 1.0, 1.0, maturity, fixed_freq)
    return float(cf["pv"].sum())


def par_swap_rate(curve: ZeroCurve, maturity: float,
                  fixed_freq: int = 2, float_freq: int = 4) -> float:
    """Par rate = PV(floating leg) / annuity, both per unit notional."""
    pv_float = floating_leg_cashflows(curve, 1.0, maturity, float_freq)["pv"].sum()
    return float(pv_float / annuity(curve, maturity, fixed_freq))
