"""Build an Excel workbook that re-does the calculations with plain formulas.

Every number in the Summary sheet is computed twice: by Excel formulas (from the
curve only) and by this Python library. The Diff column should be ~0.

    python -m src.excel_check            -> excel/swap_verification.xlsx
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from .risk_metrics import dv01, hedge_notional
from .swap_pricing import par_swap_rate
from .swap_valuation import InterestRateSwap, mark_to_market
from .yield_curve import ZeroCurve

OUTPUT = Path(__file__).resolve().parent.parent / "excel" / "swap_verification.xlsx"

# Example trade checked in the workbook.
NOTIONAL = 10_000_000
TRADE_MATURITY = 5
TRADE_FIXED_RATE = 0.0300
SHOCK_BP = 25
HEDGE_MATURITY = 10
TARGET_DV01 = 0.0
FIXED_FREQ, FLOAT_FREQ = 2, 4
FIRST_ROW = 14  # first cash-flow row in the swap sheets


def _interp(time_cell: str, n_pillars: int) -> str:
    """Excel formula: linear interpolation of the zero rate at `time_cell`."""
    t = f"Curve!$A$2:$A${n_pillars + 1}"
    r = f"Curve!$B$2:$B${n_pillars + 1}"
    k = f"MATCH({time_cell},{t},1)"
    return (f"INDEX({r},{k})+({time_cell}-INDEX({t},{k}))"
            f"*(INDEX({r},{k}+1)-INDEX({r},{k}))/(INDEX({t},{k}+1)-INDEX({t},{k}))")


def _curve_sheet(wb: Workbook, curve: ZeroCurve) -> None:
    ws = wb.create_sheet("Curve")
    ws.append(["tenor_years", "zero_rate", "DF (Excel)", "DF (Python)", "Diff"])
    for i, (t, r) in enumerate(zip(curve.tenors, curve.rates), start=2):
        ws.append([float(t), float(r), f"=EXP(-B{i}*A{i})",
                   float(curve.discount_factor(t)), f"=C{i}-D{i}"])


def _swap_sheet(wb: Workbook, name: str, maturity: float, shock, fixed_rate,
                notional, sign, n_pillars: int) -> None:
    """One swap revalued by formulas. Key results: B7 PV float, B8 annuity,
    B9 PV fixed, B10 par rate, B11 NPV."""
    ws = wb.create_sheet(name)
    for row, (label, value) in enumerate([
        ("maturity (years)", maturity), ("shock (bp)", shock), ("notional", notional),
        ("fixed rate", fixed_rate), ("sign (+1 pay fixed)", sign)], start=1):
        ws.cell(row, 1, label)
        ws.cell(row, 2, value)

    n_float, n_fixed = int(maturity * FLOAT_FREQ), int(maturity * FIXED_FREQ)
    last_float, last_fixed = FIRST_ROW + n_float - 1, FIRST_ROW + n_fixed - 1
    for row, (label, formula) in enumerate([
        ("PV floating leg", f"=SUM(I{FIRST_ROW}:I{last_float})"),
        ("annuity (per unit)", f"=SUM(Q{FIRST_ROW}:Q{last_fixed})"),
        ("PV fixed leg", f"=SUM(P{FIRST_ROW}:P{last_fixed})"),
        ("par swap rate", "=B7/(B3*B8)"),
        ("NPV", "=B5*(B7-B9)")], start=7):
        ws.cell(row, 1, label).font = Font(bold=True)
        ws.cell(row, 2, formula)

    ws.append([])
    header = FIRST_ROW - 1
    for col, label in enumerate(["start", "end", "accrual", "zero", "DF end", "DF start",
                                 "forward", "float CF", "float PV"], start=1):
        ws.cell(header, col, label).font = Font(bold=True)
    for col, label in enumerate(["end", "accrual", "zero", "DF", "fixed CF", "fixed PV",
                                 "accrual*DF"], start=11):
        ws.cell(header, col, label).font = Font(bold=True)

    for i in range(n_float):
        r = FIRST_ROW + i
        ws[f"A{r}"] = 0 if i == 0 else f"=B{r - 1}"
        ws[f"B{r}"] = (i + 1) / FLOAT_FREQ
        ws[f"C{r}"] = f"=B{r}-A{r}"
        ws[f"D{r}"] = f"={_interp(f'B{r}', n_pillars)}+$B$2/10000"
        ws[f"E{r}"] = f"=EXP(-D{r}*B{r})"
        ws[f"F{r}"] = 1 if i == 0 else f"=E{r - 1}"
        ws[f"G{r}"] = f"=(F{r}/E{r}-1)/C{r}"
        ws[f"H{r}"] = f"=$B$3*G{r}*C{r}"
        ws[f"I{r}"] = f"=H{r}*E{r}"
    for i in range(n_fixed):
        r = FIRST_ROW + i
        ws[f"K{r}"] = (i + 1) / FIXED_FREQ
        ws[f"L{r}"] = f"=K{r}" if i == 0 else f"=K{r}-K{r - 1}"
        ws[f"M{r}"] = f"={_interp(f'K{r}', n_pillars)}+$B$2/10000"
        ws[f"N{r}"] = f"=EXP(-M{r}*K{r})"
        ws[f"O{r}"] = f"=$B$3*$B$4*L{r}"
        ws[f"P{r}"] = f"=O{r}*N{r}"
        ws[f"Q{r}"] = f"=L{r}*N{r}"


def build_workbook(curve: ZeroCurve, path: str | Path = OUTPUT) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(curve.tenors)

    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    inputs = [("notional", NOTIONAL), ("trade maturity (fixed in sheets)", TRADE_MATURITY),
              ("trade fixed rate", TRADE_FIXED_RATE), ("sign (+1 pay fixed)", 1),
              ("curve shock (bp)", SHOCK_BP), ("hedge maturity (fixed in sheets)", HEDGE_MATURITY),
              ("target DV01", TARGET_DV01)]
    summary["A1"] = "Inputs"
    summary["A1"].font = Font(bold=True)
    for row, (label, value) in enumerate(inputs, start=2):
        summary.cell(row, 1, label)
        summary.cell(row, 2, value)

    _curve_sheet(wb, curve)
    trade = dict(maturity=TRADE_MATURITY, fixed_rate="=Summary!$B$4",
                 notional="=Summary!$B$2", sign="=Summary!$B$5", n_pillars=n)
    _swap_sheet(wb, "Trade_base", shock=0, **trade)
    _swap_sheet(wb, "Trade_up", shock=1, **trade)
    _swap_sheet(wb, "Trade_dn", shock=-1, **trade)
    _swap_sheet(wb, "Trade_shock", shock="=Summary!$B$6", **trade)
    hedge = dict(maturity=HEDGE_MATURITY, fixed_rate="=Hedge_base!$B$10",
                 notional=1_000_000, sign=1, n_pillars=n)
    _swap_sheet(wb, "Hedge_base", shock=0, **hedge)
    _swap_sheet(wb, "Hedge_up", shock=1, **hedge)
    _swap_sheet(wb, "Hedge_dn", shock=-1, **hedge)

    # Python side of every check.
    swap = InterestRateSwap(NOTIONAL, TRADE_FIXED_RATE, TRADE_MATURITY, "pay_fixed")
    receiver = InterestRateSwap(NOTIONAL, TRADE_FIXED_RATE, TRADE_MATURITY, "receive_fixed")
    par_swap = InterestRateSwap.at_par(curve, NOTIONAL, TRADE_MATURITY)
    mtm = mark_to_market(swap, curve, curve.shifted(SHOCK_BP))
    trade_dv01 = dv01(swap, curve)
    hedge_probe = InterestRateSwap.at_par(curve, 1_000_000, HEDGE_MATURITY)

    checks = [
        ("5Y par swap rate", "=Trade_base!B10", par_swap_rate(curve, TRADE_MATURITY)),
        ("NPV of 5Y swap struck at par", "=Trade_base!B7-Trade_base!B3*Trade_base!B10*Trade_base!B8",
         par_swap.npv(curve)),
        ("Trade NPV (pay fixed)", "=Trade_base!B11", swap.npv(curve)),
        ("Trade NPV (receive fixed)", "=-Trade_base!B11", receiver.npv(curve)),
        ("Trade NPV after shock", "=Trade_shock!B11", mtm["npv_shocked"]),
        ("Mark-to-market P&L", "=Trade_shock!B11-Trade_base!B11", mtm["pnl"]),
        ("Trade DV01 (central, 1bp)", "=(Trade_up!B11-Trade_dn!B11)/2", trade_dv01),
        ("10Y hedge par rate", "=Hedge_base!B10", par_swap_rate(curve, HEDGE_MATURITY)),
        ("Hedge DV01 per unit notional", "=(Hedge_up!B11-Hedge_dn!B11)/2/Hedge_base!B3",
         dv01(hedge_probe, curve) / hedge_probe.notional),
        ("Hedge notional (+ pay / - receive)", "=(B8-B18)/B20",  # target, trade DV01, hedge DV01/unit
         hedge_notional(curve, trade_dv01, HEDGE_MATURITY, TARGET_DV01)),
    ]
    start = 11
    for col, label in enumerate(["Check", "Excel", "Python", "Diff"], start=1):
        summary.cell(start, col, label).font = Font(bold=True)
    for row, (label, formula, value) in enumerate(checks, start=start + 1):
        summary.cell(row, 1, label)
        summary.cell(row, 2, formula)
        summary.cell(row, 3, float(value))
        summary.cell(row, 4, f"=B{row}-C{row}")
    summary.column_dimensions["A"].width = 36
    for col in "BCD":
        summary.column_dimensions[col].width = 18

    wb.save(path)
    return path


if __name__ == "__main__":
    print(f"wrote {build_workbook(ZeroCurve.from_csv())}")
