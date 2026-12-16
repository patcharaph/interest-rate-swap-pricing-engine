import numpy as np
import pandas as pd
import pytest

from src.cashflows import floating_leg_cashflows, payment_times
from src.forward_rates import forward_curve, forward_rate
from src.swap_pricing import annuity, par_swap_rate
from src.yield_curve import DATA_FILE, ZeroCurve, synthetic_curve_frame


@pytest.fixture
def curve():
    return ZeroCurve.from_csv()


def flat(rate):
    return ZeroCurve([0.5, 30.0], [rate, rate])


# --- Discount factors from spot rates -------------------------------------

def test_discount_factor_matches_hand_calculation():
    c = ZeroCurve([1.0, 2.0], [0.03, 0.04])
    assert c.discount_factor(1.0) == pytest.approx(np.exp(-0.03))
    assert c.discount_factor(2.0) == pytest.approx(np.exp(-0.08))
    # midpoint: rate interpolates to 3.5%
    assert c.discount_factor(1.5) == pytest.approx(np.exp(-0.035 * 1.5))


def test_discount_factor_is_one_today_and_decreasing(curve):
    assert curve.discount_factor(0.0) == pytest.approx(1.0)
    dfs = curve.discount_factor(np.linspace(0, 30, 121))
    assert np.all(np.diff(dfs) < 0)


def test_flat_extrapolation():
    c = ZeroCurve([1.0, 2.0], [0.03, 0.04])
    assert c.zero_rate(0.25) == pytest.approx(0.03)
    assert c.zero_rate(10.0) == pytest.approx(0.04)


def test_invalid_curve_rejected():
    with pytest.raises(ValueError):
        ZeroCurve([2.0, 1.0], [0.03, 0.04])


# --- Forward rates ---------------------------------------------------------

def test_forward_rate_on_flat_curve():
    r, t1, t2 = 0.04, 1.0, 1.5
    expected = (np.exp(r * (t2 - t1)) - 1) / (t2 - t1)
    assert forward_rate(flat(r), t1, t2) == pytest.approx(expected)


def test_forward_rates_reprice_discount_factors(curve):
    """Compounding the forwards must give back the discount factor."""
    times = payment_times(10, 4)
    fwds = forward_curve(curve, times)
    rebuilt = np.cumprod(1 / (1 + fwds * 0.25))
    np.testing.assert_allclose(rebuilt, curve.discount_factor(times), rtol=1e-12)


def test_forwards_above_spot_on_upward_curve(curve):
    assert forward_rate(curve, 2.0, 3.0) > curve.zero_rate(3.0)


# --- Par swap rate ---------------------------------------------------------

def test_floating_leg_pv_telescopes(curve):
    """Single curve: PV of floating leg per unit = 1 - DF(T)."""
    pv = floating_leg_cashflows(curve, 1.0, 7, 4)["pv"].sum()
    assert pv == pytest.approx(1 - curve.discount_factor(7.0))


def test_par_rate_closed_form(curve):
    expected = (1 - curve.discount_factor(5.0)) / annuity(curve, 5, 2)
    assert par_swap_rate(curve, 5) == pytest.approx(expected)


def test_par_rate_on_flat_curve():
    """Flat continuous rate r, annual fixed -> par = e^r - 1."""
    assert par_swap_rate(flat(0.03), 10, fixed_freq=1, float_freq=1) == pytest.approx(np.exp(0.03) - 1)


def test_bad_schedule_rejected():
    with pytest.raises(ValueError):
        payment_times(1.3, 2)


# --- Data provenance -------------------------------------------------------

def test_dataset_is_the_synthetic_curve():
    """The shipped CSV is exactly the generated Nelson-Siegel curve, no market data."""
    pd.testing.assert_frame_equal(pd.read_csv(DATA_FILE), synthetic_curve_frame())
