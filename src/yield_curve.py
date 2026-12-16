"""Zero curve: spot rates -> discount factors.

Conventions (kept deliberately simple so every number can be re-done in Excel):
- Zero rates are continuously compounded, in decimals (0.03 = 3%).
- Time is measured in years (no day-count / calendar adjustments).
- Zero rates are linearly interpolated between pillars, flat outside them.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "synthetic_zero_curve.csv"
PILLARS = (0.25, 0.5, 1, 2, 3, 5, 7, 10, 15, 20, 30)


@dataclass(frozen=True)
class ZeroCurve:
    tenors: np.ndarray
    rates: np.ndarray

    def __post_init__(self):
        tenors = np.asarray(self.tenors, dtype=float)
        rates = np.asarray(self.rates, dtype=float)
        if tenors.shape != rates.shape or tenors.ndim != 1:
            raise ValueError("tenors and rates must be 1-D arrays of the same length")
        if np.any(tenors <= 0) or np.any(np.diff(tenors) <= 0):
            raise ValueError("tenors must be positive and strictly increasing")
        object.__setattr__(self, "tenors", tenors)
        object.__setattr__(self, "rates", rates)

    @classmethod
    def from_csv(cls, path: str | Path = DATA_FILE) -> "ZeroCurve":
        df = pd.read_csv(path)
        return cls(df["tenor_years"].to_numpy(), df["zero_rate"].to_numpy())

    def zero_rate(self, t):
        return np.interp(t, self.tenors, self.rates)

    def discount_factor(self, t):
        """DF(t) = exp(-r(t) * t)."""
        t = np.asarray(t, dtype=float)
        return np.exp(-self.zero_rate(t) * t)

    def shifted(self, shift_bp) -> "ZeroCurve":
        """New curve with rates shifted by `shift_bp` basis points.

        A scalar gives a parallel shift; an array (one value per pillar) gives
        any non-parallel shock (steepener, flattener, ...).
        """
        return ZeroCurve(self.tenors, self.rates + np.asarray(shift_bp, dtype=float) / 1e4)


def nelson_siegel(t, beta0=0.040, beta1=-0.015, beta2=0.010, tau=2.0):
    """Nelson-Siegel zero rate. Used only to generate the synthetic dataset."""
    t = np.asarray(t, dtype=float)
    x = t / tau
    loading = (1 - np.exp(-x)) / x
    return beta0 + beta1 * loading + beta2 * (loading - np.exp(-x))


def synthetic_curve_frame() -> pd.DataFrame:
    """The synthetic zero curve stored in data/synthetic_zero_curve.csv."""
    tenors = np.array(PILLARS, dtype=float)
    return pd.DataFrame({"tenor_years": tenors, "zero_rate": np.round(nelson_siegel(tenors), 6)})


if __name__ == "__main__":
    # Regenerate the dataset: python -m src.yield_curve
    synthetic_curve_frame().to_csv(DATA_FILE, index=False)
    print(f"wrote {DATA_FILE}")
