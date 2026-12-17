"""Interactive swap pricer.  Run:  streamlit run app.py"""
import numpy as np
import pandas as pd
import streamlit as st

from src.forward_rates import forward_curve
from src.risk_metrics import dv01, hedge_swap
from src.swap_pricing import par_swap_rate
from src.swap_valuation import InterestRateSwap, mark_to_market
from src.yield_curve import ZeroCurve

DIRECTION_LABEL = {
    "pay_fixed": "Pay Fixed — จ่ายดอกเบี้ยคงที่ / รับดอกเบี้ยลอยตัว",
    "receive_fixed": "Receive Fixed — รับดอกเบี้ยคงที่ / จ่ายดอกเบี้ยลอยตัว",
}


def money(x: float, decimals: int = 0) -> str:
    """Format a number, showing tiny values as 0 instead of -0."""
    if abs(x) < 0.5 * 10 ** -decimals:
        x = 0.0
    return f"{x:,.{decimals}f}"


def parse_notional(text: str) -> int | None:
    """'10,000,000' -> 10000000; None if it is not a whole number >= 0."""
    digits = text.replace(",", "").strip()
    return int(digits) if digits.isdecimal() else None


def add_notional_commas() -> None:
    value = parse_notional(st.session_state.notional)
    if value is not None:
        st.session_state.notional = f"{value:,}"


st.set_page_config(page_title="IRS Pricing Engine", layout="wide")
st.title("Interest Rate Swap Pricing Engine")
st.caption("Synthetic zero curve (Nelson-Siegel), continuous compounding, single-curve framework.")

with st.expander("📖 วิธีใช้ — เริ่มอ่านตรงนี้", expanded=True):
    st.markdown("""
**แอปนี้ทำอะไร:** ใช้ตีราคาสัญญา Interest Rate Swap (แลกดอกเบี้ยคงที่กับดอกเบี้ยลอยตัว)
และดูว่าถ้าดอกเบี้ยตลาดเปลี่ยน สัญญาจะกำไรหรือขาดทุนเท่าไร

**ตั้งค่าทุกอย่างที่แถบซ้ายมือ** (ถ้ามองไม่เห็นแถบซ้าย ให้กดลูกศร `>` ที่มุมซ้ายบน) แล้วดูผลด้านขวา ผลจะคำนวณใหม่ทันทีที่เปลี่ยนค่า

**ลองตามตัวอย่างนี้:** บริษัทกู้เงิน 10 ล้าน ดอกเบี้ยลอยตัว 5 ปี และกลัวดอกเบี้ยขึ้น จึงทำ Swap แบบ Pay Fixed เพื่อล็อกดอกเบี้ย

1. **Trade:** Notional `10,000,000`, Maturity `5`, Direction `Pay Fixed`
   แล้วปล่อย Fixed rate เป็นค่าเริ่มต้น (= Par rate) → **NPV จะเป็น 0** แปลว่าสัญญายุติธรรมตอนเริ่ม
2. **Scenario:** ลากแถบ Curve shock ไปที่ `+100` (ดอกเบี้ยขึ้น 1%) → ดู **MTM P&L** ว่าได้กำไรเท่าไร
   แล้วลองลากไป `-100` จะเห็นว่าขาดทุน
3. **DV01** บอกว่าถ้าดอกเบี้ยขึ้น 0.01% สัญญานี้กำไร/ขาดทุนกี่บาท (ใช้วัดความเสี่ยง)
4. **Hedge:** ถ้าอยากปิดความเสี่ยงนี้ ให้ดูกล่อง Hedge ว่าต้องทำ Swap ฝั่งตรงข้ามจำนวนเท่าไร
   (Target DV01 = 0 คือปิดความเสี่ยงทั้งหมด)
5. ลองเปลี่ยน Fixed rate เป็น `3` แล้วดูว่า NPV เปลี่ยนไปอย่างไร (จ่ายคงที่ต่ำกว่าตลาด → ได้เปรียบ → NPV เป็นบวก)

ชี้เมาส์ที่ไอคอน ❔ ข้างแต่ละช่องเพื่อดูคำอธิบาย
""")

curve = ZeroCurve.from_csv()

with st.sidebar:
    st.header("1. Trade (สัญญา)")
    # number_input cannot show thousands separators, so use text and reformat on change
    st.session_state.setdefault("notional", "10,000,000")
    notional = parse_notional(st.text_input(
        "Notional (เงินต้นอ้างอิง)", key="notional", on_change=add_notional_commas,
        help="ยอดเงินต้นที่ใช้คำนวณดอกเบี้ย ไม่มีการแลกเงินต้นจริง · พิมพ์มี , หรือไม่มีก็ได้"))
    if notional is None:
        st.error("Notional ต้องเป็นจำนวนเต็มตั้งแต่ 0 ขึ้นไป เช่น 10,000,000")
        st.stop()
    maturity = st.selectbox("Maturity (อายุสัญญา, ปี)", [1, 2, 3, 5, 7, 10, 15, 20, 30], index=3)
    direction = st.radio("Direction (ฝั่งของคุณ)", list(DIRECTION_LABEL), format_func=DIRECTION_LABEL.get,
                         help="Pay Fixed ได้กำไรเมื่อดอกเบี้ยขึ้น / Receive Fixed ได้กำไรเมื่อดอกเบี้ยลง")
    par = par_swap_rate(curve, maturity)
    fixed_pct = st.number_input("Fixed rate (%)", value=par * 100, step=0.05, format="%.6f",
                                help=f"อัตราดอกเบี้ยคงที่ในสัญญา ค่าเริ่มต้นคือ Par rate ({par:.4%}) "
                                     "ซึ่งทำให้ NPV = 0 · เปลี่ยนอายุสัญญาแล้วค่านี้จะรีเซ็ตเป็น Par ใหม่")
    st.header("2. Scenario (สมมติดอกเบี้ยเปลี่ยน)")
    shock_bp = st.slider("Parallel curve shock (bp)", -200, 200, 25,
                         help="ขยับดอกเบี้ยทุกช่วงอายุเท่ากัน · 1bp = 0.01%, 100bp = 1%")
    st.header("3. Hedge (ปิดความเสี่ยง)")
    hedge_maturity = st.selectbox("Hedge swap maturity (ปี)", [2, 5, 10, 30], index=2,
                                  help="อายุของ Swap ที่จะใช้ปิดความเสี่ยง")
    target_dv01 = st.number_input("Target DV01", value=0.0, step=100.0,
                                  help="DV01 ที่ต้องการหลัง Hedge · 0 = ปิดความเสี่ยงดอกเบี้ยทั้งหมด")

swap = InterestRateSwap(notional, fixed_pct / 100, maturity, direction)
shocked = curve.shifted(shock_bp)
mtm = mark_to_market(swap, curve, shocked)
trade_dv01 = dv01(swap, curve)
hedge = hedge_swap(curve, trade_dv01, hedge_maturity, target_dv01)

st.subheader("ผลลัพธ์")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Par swap rate", f"{par:.4%}")
c1.caption(f"ดอกเบี้ยคงที่ที่ยุติธรรมสำหรับสัญญา {maturity} ปี")
c2.metric("NPV (มูลค่าสัญญาวันนี้)", money(mtm["npv_base"]))
c2.caption("เป็นบวก = สัญญาได้เปรียบคุณ · ติดลบ = เสียเปรียบ · 0 = ยุติธรรม")
c3.metric(f"MTM P&L ถ้าดอกเบี้ย {shock_bp:+d}bp", money(mtm["pnl"]))
c3.caption(f"กำไร(+)/ขาดทุน(−) ถ้าดอกเบี้ยเปลี่ยน {shock_bp / 100:+.2f}% · NPV ใหม่ = {money(mtm['npv_shocked'])}")
c4.metric("DV01", money(trade_dv01, 2))
c4.caption("กำไร/ขาดทุน ต่อดอกเบี้ยขึ้น 1bp (0.01%)")

st.subheader("Hedge (ปิดความเสี่ยง)")
hedge_side = "Pay Fixed" if hedge.direction == "pay_fixed" else "Receive Fixed"
st.info(
    f"ทำ Swap **{hedge_side}** จำนวน **{money(hedge.notional)}** อายุ {hedge_maturity} ปี "
    f"ที่ {hedge.fixed_rate:.4%}\n\n"
    f"DV01 ก่อน Hedge: {money(trade_dv01, 2)} → หลัง Hedge: "
    f"{money(trade_dv01 + dv01(hedge, curve), 2)} (เป้าหมาย {money(target_dv01, 2)})"
)

st.subheader("Curves (เส้นอัตราดอกเบี้ย)")
st.caption("แกนนอน = อายุ (ปี), แกนตั้ง = อัตราดอกเบี้ย (0.04 = 4%) · เส้น shocked คือหลังขยับตาม Scenario")
grid = np.arange(0.25, 30.01, 0.25)
st.line_chart(pd.DataFrame({
    "zero rate": curve.zero_rate(grid),
    "zero rate (shocked)": shocked.zero_rate(grid),
    "3M forward": forward_curve(curve, grid),
}, index=grid))

st.subheader("Cash flows (กระแสเงินสดแต่ละงวด)")
st.caption("rate = ดอกเบี้ยงวดนั้น · cashflow = ดอกเบี้ยที่จ่าย · discount_factor = ตัวคิดลดเป็นมูลค่าวันนี้ · pv = มูลค่าปัจจุบัน")
left, right = st.columns(2)
left.markdown("Fixed leg (ขาดอกเบี้ยคงที่)")
left.dataframe(swap.fixed_leg(curve).round(6), use_container_width=True)
right.markdown("Floating leg (ขาดอกเบี้ยลอยตัว, ประมาณจาก forward rate)")
right.dataframe(swap.floating_leg(curve).round(6), use_container_width=True)
