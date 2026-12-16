"""Cash-flow schedules for the fixed and floating legs of a spot-starting swap.

Accrual fraction = difference of payment times in years (idealised day count).
Single-curve framework: the same zero curve projects forwards and discounts.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .forward_rates import forward_rate
from .yield_curve import ZeroCurve


def payment_times(maturity: float, frequency: int) -> np.ndarray:
    """Payment times in years, e.g. (2, 2) -> [0.5, 1.0, 1.5, 2.0]."""
    n = maturity * frequency
    if n <= 0 or abs(n - round(n)) > 1e-9:
        raise ValueError("maturity * frequency must be a positive whole number")
    return np.arange(1, int(round(n)) + 1) / frequency


def _schedule(maturity: float, frequency: int) -> pd.DataFrame:
    end = payment_times(maturity, frequency)
    start = np.concatenate(([0.0], end[:-1]))
    return pd.DataFrame({"start": start, "end": end, "accrual": end - start})


def fixed_leg_cashflows(curve: ZeroCurve, notional: float, fixed_rate: float,
                        maturity: float, frequency: int) -> pd.DataFrame:
    cf = _schedule(maturity, frequency)
    cf["rate"] = fixed_rate
    cf["cashflow"] = notional * fixed_rate * cf["accrual"]
    cf["discount_factor"] = curve.discount_factor(cf["end"].to_numpy())
    cf["pv"] = cf["cashflow"] * cf["discount_factor"]
    return cf


def floating_leg_cashflows(curve: ZeroCurve, notional: float,
                           maturity: float, frequency: int) -> pd.DataFrame:
    cf = _schedule(maturity, frequency)
    cf["rate"] = forward_rate(curve, cf["start"].to_numpy(), cf["end"].to_numpy())
    cf["cashflow"] = notional * cf["rate"] * cf["accrual"]
    cf["discount_factor"] = curve.discount_factor(cf["end"].to_numpy())
    cf["pv"] = cf["cashflow"] * cf["discount_factor"]
    return cf
