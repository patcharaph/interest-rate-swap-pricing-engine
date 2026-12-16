import pytest
from openpyxl import load_workbook

from src.excel_check import build_workbook
from src.risk_metrics import dv01, hedge_notional, hedge_swap
from src.swap_valuation import InterestRateSwap, mark_to_market
from src.yield_curve import ZeroCurve

N = 10_000_000


@pytest.fixture
def curve():
    return ZeroCurve.from_csv()


@pytest.mark.parametrize("maturity", [1, 2, 5, 10, 30])
def test_npv_zero_at_par(curve, maturity):
    swap = InterestRateSwap.at_par(curve, N, maturity)
    assert abs(swap.npv(curve)) < 1e-6


def test_pay_and_receive_are_opposite(curve):
    pay = InterestRateSwap(N, 0.03, 5, "pay_fixed")
    rec = InterestRateSwap(N, 0.03, 5, "receive_fixed")
    assert pay.npv(curve) == pytest.approx(-rec.npv(curve))
    assert pay.npv(curve) != pytest.approx(0)


def test_off_market_sign(curve):
    """Paying 3% when par is ~3.75% is an asset."""
    assert InterestRateSwap(N, 0.03, 5, "pay_fixed").npv(curve) > 0


def test_mark_to_market_after_shock(curve):
    swap = InterestRateSwap.at_par(curve, N, 5, "pay_fixed")
    up = mark_to_market(swap, curve, curve.shifted(50))
    down = mark_to_market(swap, curve, curve.shifted(-50))
    assert up["pnl"] > 0 > down["pnl"]
    assert up["pnl"] == pytest.approx(up["npv_shocked"] - up["npv_base"])


def test_non_parallel_shock(curve):
    steepener = [-10] * 5 + [0] + [10] * 5  # short end down, long end up
    swap = InterestRateSwap.at_par(curve, N, 10, "pay_fixed")
    assert mark_to_market(swap, curve, curve.shifted(steepener))["pnl"] != 0


def test_dv01_sign_and_linearity(curve):
    pay = InterestRateSwap.at_par(curve, N, 5, "pay_fixed")
    rec = InterestRateSwap.at_par(curve, N, 5, "receive_fixed")
    big = InterestRateSwap.at_par(curve, 2 * N, 5, "pay_fixed")
    assert dv01(pay, curve) > 0
    assert dv01(rec, curve) == pytest.approx(-dv01(pay, curve))
    assert dv01(big, curve) == pytest.approx(2 * dv01(pay, curve))


def test_dv01_matches_one_bp_revaluation(curve):
    swap = InterestRateSwap(N, 0.03, 5, "pay_fixed")
    one_bp = mark_to_market(swap, curve, curve.shifted(1))["pnl"]
    assert dv01(swap, curve) == pytest.approx(one_bp, rel=1e-3)


def test_dv01_rough_magnitude(curve):
    """DV01 of a par swap ~ notional * annuity * 1bp (about 4.5 years for 5Y)."""
    swap = InterestRateSwap.at_par(curve, N, 5)
    assert 4_000 < dv01(swap, curve) < 5_000


@pytest.mark.parametrize("target", [0.0, 1_000.0, -2_500.0])
def test_hedge_reaches_target_dv01(curve, target):
    trade = InterestRateSwap(N, 0.03, 5, "pay_fixed")
    trade_dv01 = dv01(trade, curve)
    hedge = hedge_swap(curve, trade_dv01, 10, target)
    assert trade_dv01 + dv01(hedge, curve) == pytest.approx(target, abs=1e-6)


def test_hedge_direction(curve):
    """Long DV01 (pay fixed) is hedged by receiving fixed."""
    trade_dv01 = dv01(InterestRateSwap.at_par(curve, N, 5, "pay_fixed"), curve)
    assert hedge_notional(curve, trade_dv01, 10) < 0
    assert hedge_swap(curve, trade_dv01, 10).direction == "receive_fixed"


def test_excel_workbook_builds(curve, tmp_path):
    path = build_workbook(curve, tmp_path / "check.xlsx")
    wb = load_workbook(path)
    assert {"Summary", "Curve", "Trade_base", "Hedge_base"} <= set(wb.sheetnames)
    assert wb["Summary"]["B12"].value == "=Trade_base!B10"


def test_invalid_direction():
    with pytest.raises(ValueError):
        InterestRateSwap(N, 0.03, 5, "long")
