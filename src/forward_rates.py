"""Forward rates implied by a zero curve."""
from __future__ import annotations

import numpy as np

from .yield_curve import ZeroCurve


def forward_rate(curve: ZeroCurve, t1, t2):
    """Simply compounded forward rate for the period [t1, t2].

    F(t1, t2) = (DF(t1) / DF(t2) - 1) / (t2 - t1)
    This is the rate a floating coupon for that period is projected at.
    """
    t1 = np.asarray(t1, dtype=float)
    t2 = np.asarray(t2, dtype=float)
    if np.any(t2 <= t1):
        raise ValueError("t2 must be after t1")
    return (curve.discount_factor(t1) / curve.discount_factor(t2) - 1) / (t2 - t1)


def forward_curve(curve: ZeroCurve, times):
    """Forward rates for consecutive periods 0 -> times[0] -> times[1] -> ..."""
    times = np.asarray(times, dtype=float)
    starts = np.concatenate(([0.0], times[:-1]))
    return forward_rate(curve, starts, times)
