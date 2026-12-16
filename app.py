"""Interactive swap pricer.  Run:  streamlit run app.py"""
import numpy as np
import pandas as pd
import streamlit as st

from src.forward_rates import forward_curve
from src.risk_metrics import dv01, hedge_swap
from src.swap_pricing import par_swap_rate
from src.swap_valuation import InterestRateSwap, mark_to_market
from src.yield_curve import ZeroCurve

st.set_page_config(page_title="IRS Pricing Engine", layout="wide")
st.title("Interest Rate Swap Pricing Engine")
st.caption("Synthetic zero curve (Nelson-Siegel), continuous compounding, single-curve framework.")

curve = ZeroCurve.from_csv()

with st.sidebar:
    st.header("Trade")
    notional = st.number_input("Notional", value=10_000_000, step=1_000_000, min_value=0)
    maturity = st.selectbox("Maturity (years)", [1, 2, 3, 5, 7, 10, 15, 20, 30], index=3)
    direction = st.radio("Direction", ["pay_fixed", "receive_fixed"])
    par = par_swap_rate(curve, maturity)
    fixed_pct = st.number_input("Fixed rate (%)", value=par * 100, step=0.05, format="%.6f")
    st.header("Scenario")
    shock_bp = st.slider("Parallel curve shock (bp)", -200, 200, 25)
    st.header("Hedge")
    hedge_maturity = st.selectbox("Hedge swap maturity", [2, 5, 10, 30], index=2)
    target_dv01 = st.number_input("Target DV01", value=0.0, step=100.0)

swap = InterestRateSwap(notional, fixed_pct / 100, maturity, direction)
shocked = curve.shifted(shock_bp)
mtm = mark_to_market(swap, curve, shocked)
trade_dv01 = dv01(swap, curve)
hedge = hedge_swap(curve, trade_dv01, hedge_maturity, target_dv01)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Par swap rate", f"{par:.4%}")
c2.metric("NPV", f"{mtm['npv_base']:,.0f}")
c3.metric(f"MTM P&L ({shock_bp:+d}bp)", f"{mtm['pnl']:,.0f}")
c4.metric("DV01", f"{trade_dv01:,.2f}")

st.subheader("Hedge")
st.write(
    f"**{hedge.direction.replace('_', ' ')}** {hedge.notional:,.0f} of a {hedge_maturity}Y par swap "
    f"at {hedge.fixed_rate:.4%}. Portfolio DV01 after hedge: "
    f"{trade_dv01 + dv01(hedge, curve):,.2f} (target {target_dv01:,.2f})."
)

st.subheader("Curves")
grid = np.arange(0.25, 30.01, 0.25)
st.line_chart(pd.DataFrame({
    "zero rate": curve.zero_rate(grid),
    "zero rate (shocked)": shocked.zero_rate(grid),
    "3M forward": forward_curve(curve, grid),
}, index=grid))

st.subheader("Cash flows")
left, right = st.columns(2)
left.markdown("Fixed leg")
left.dataframe(swap.fixed_leg(curve).round(6), use_container_width=True)
right.markdown("Floating leg (projected)")
right.dataframe(swap.floating_leg(curve).round(6), use_container_width=True)
