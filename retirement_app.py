import streamlit as st
import pandas as pd
import yfinance as yf
import plotly.graph_objects as go

st.set_page_config(page_title="5-Year Retirement Simulator", layout="wide")
st.title("5-Year Retirement, Dividend/ROC & Crash Simulator")

@st.cache_data(ttl=3600)
def get_price(ticker: str) -> float:
    try:
        return float(yf.Ticker(ticker.upper().strip()).fast_info["last_price"])
    except Exception:
        return 0.0

@st.cache_data(ttl=3600)
def get_ttm_dividend_stats(ticker: str) -> dict:
    try:
        divs = yf.Ticker(ticker.upper().strip()).dividends
        if divs.empty:
            return {"freq": 0, "ttm_total": 0.0, "low_ann": 0.0, "avg_ann": 0.0, "high_ann": 0.0}
        cutoff = pd.Timestamp.now(tz=divs.index.tz) - pd.Timedelta(days=365)
        ttm = divs[divs.index >= cutoff]
        if ttm.empty:
            return {"freq": 0, "ttm_total": 0.0, "low_ann": 0.0, "avg_ann": 0.0, "high_ann": 0.0}
        count = len(ttm)
        freq = 12 if 10 <= count <= 14 else (4 if 3 <= count <= 5 else count)
        return {
            "freq": freq,
            "ttm_total": round(float(ttm.sum()), 4),
            "low_ann": round(float(ttm.min() * freq), 4),
            "avg_ann": round(float(ttm.mean() * freq), 4),
            "high_ann": round(float(ttm.max() * freq), 4),
        }
    except Exception:
        return {"freq": 0, "ttm_total": 0.0, "low_ann": 0.0, "avg_ann": 0.0, "high_ann": 0.0}

# --- Session State ---
if "holdings" not in st.session_state:
    st.session_state.holdings = pd.DataFrame([
        {"Ticker": "VOO", "Shares": 100.0, "Cost Basis ($)": 45000.0, "Account": "Taxable", "ROC (%)": 0.0},
        {"Ticker": "SCHD", "Shares": 300.0, "Cost Basis ($)": 8000.0, "Account": "Roth", "ROC (%)": 0.0},
    ])

if "hypotheticals" not in st.session_state:
    st.session_state.hypotheticals = []

# --- Sidebar Controls ---
st.sidebar.header("1. Goal & Timeline")
years = st.sidebar.slider("Years to Retirement", 1, 15, 5)
goal_amount = st.sidebar.slider("Target Retirement Goal ($)", 250_000, 5_000_000, 1_500_000, 50_000, format="$%d")
monthly_contrib = st.sidebar.number_input("Monthly New Contribution ($)", value=2000, step=100)
price_growth = st.sidebar.slider("Expected Annual Price Growth (%)", -5.0, 15.0, 5.0, 0.5) / 100

st.sidebar.divider()
st.sidebar.header("2. DRIP, Dividends & Tax")
drip_on = st.sidebar.toggle("Enable DRIP (Reinvest Dividends)", value=True)
payout_mode = st.sidebar.radio(
    "Dividend Assumption (Past 12 Mo)",
    ["low_ann", "avg_ann", "high_ann"],
    index=1,
    format_func=lambda k: {"low_ann": "Lowest Payout", "avg_ann": "12-Mo Average", "high_ann": "Highest Payout"}[k],
)
div_tax_rate = st.sidebar.slider("Dividend Tax Rate (Taxable Acct, %)", 0, 37, 15) / 100
ltcg_rate = st.sidebar.slider("Capital Gains Tax Rate (%)", 0, 20, 15) / 100

st.sidebar.divider()
st.sidebar.header("3. Market Crash Stress Test")
crash_pct = st.sidebar.slider("Market Drop (%)", 10, 60, 30, 5) / 100
crash_year = st.sidebar.slider("Year Crash Hits (0 = Today)", 0, years, min(3, years))

st.sidebar.divider()
st.sidebar.header("4. Add Hypothetical Stock")
with st.sidebar.form("hypo_form", clear_on_submit=True):
    h_ticker = st.text_input("Ticker (e.g., QQQI, JEPI, VTI)").upper().strip()
    h_mode = st.radio("Add By", ["Dollars ($)", "Shares"], horizontal=True)
    h_amt = st.number_input("Amount (negative to sell)", value=10000.0, step=500.0)
    h_acct = st.selectbox("Account", ["Taxable", "Roth", "Traditional"])
    h_roc = st.number_input("Est. ROC (%)", min_value=0.0, max_value=100.0, value=0.0, step=5.0)
    if st.form_submit_button("Add to Sandbox") and h_ticker:
        p = get_price(h_ticker)
        if p > 0:
            sh = (h_amt / p) if h_mode == "Dollars ($)" else h_amt
            st.session_state.hypotheticals.append({
                "Ticker": h_ticker,
                "Shares": round(sh, 4),
                "Cost Basis ($)": round(sh * p, 2),
                "Account": h_acct,
                "ROC (%)": h_roc,
            })
        else:
            st.sidebar.error(f"Could not find ticker '{h_ticker}'.")

if st.session_state.hypotheticals and st.sidebar.button("Clear Hypotheticals"):
    st.session_state.hypotheticals = []
    st.rerun()

# --- Main Area: Holdings & Sandbox ---
c1, c2 = st.columns([3, 2])
with c1:
    st.subheader("Your Current Holdings")

    with st.expander("Add or Update a Holding (iPad-Friendly)", expanded=True):
        with st.form("holding_form", clear_on_submit=True):
            f1, f2, f3 = st.columns(3)
            n_ticker = f1.text_input("Ticker").upper().strip()
            n_shares = f2.number_input("Shares", min_value=0.0, step=1.0, format="%.4f")
            n_basis = f3.number_input("Cost Basis ($)", min_value=0.0, step=100.0, format="%.2f")

            f4, f5 = st.columns(2)
            n_acct = f4.selectbox("Account", ["Taxable", "Roth", "Traditional"])
            n_roc = f5.number_input("ROC (%)", min_value=0.0, max_value=100.0, value=0.0, step=5.0)

            if st.form_submit_button("Save Holding") and n_ticker:
                df = st.session_state.holdings.copy()
                ticker_col = df["Ticker"].astype(str).str.upper().str.strip() if "Ticker" in df.columns else pd.Series(dtype=str)
                mask = ticker_col == n_ticker
                new_row = {
                    "Ticker": n_ticker,
                    "Shares": float(n_shares),
                    "Cost Basis ($)": float(n_basis),
                    "Account": n_acct,
                    "ROC (%)": float(n_roc),
                }
                if mask.any():
                    for k, v in new_row.items():
                        df.loc[mask, k] = v
                else:
                    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
                st.session_state.holdings = df
                st.rerun()

    st.session_state.holdings = st.data_editor(
        st.session_state.holdings,
        key="holdings_editor",
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "Ticker": st.column_config.TextColumn("Ticker"),
            "Shares": st.column_config.NumberColumn("Shares", min_value=0.0, step=0.01),
            "Cost Basis ($)": st.column_config.NumberColumn("Cost Basis ($)", min_value=0.0, step=1.0),
            "Account": st.column_config.SelectboxColumn("Account", options=["Taxable", "Roth", "Traditional"]),
            "ROC (%)": st.column_config.NumberColumn("ROC (%)", min_value=0.0, max_value=100.0, step=1.0),
        },
    )

with c2:
    st.subheader("Hypothetical Trades")
    if st.session_state.hypotheticals:
        st.dataframe(pd.DataFrame(st.session_state.hypotheticals), use_container_width=True)
    else:
        st.info("Use the sidebar to add hypothetical stocks.")

# --- Combine Portfolio & Fetch Live Data ---
combined = pd.concat([st.session_state.holdings, pd.DataFrame(st.session_state.hypotheticals)], ignore_index=True)
positions = []
for _, r in combined.iterrows():
    tkr = str(r.get("Ticker", "")).upper().strip()
    sh = float(r.get("Shares", 0) or 0)
    if not tkr or sh == 0:
        continue
    price = get_price(tkr)
    if price <= 0:
        continue
    dstats = get_ttm_dividend_stats(tkr)
    positions.append({
        "ticker": tkr,
        "shares": sh,
        "price": price,
        "basis": float(r.get("Cost Basis ($)", sh * price) or 0),
        "account": str(r.get("Account", "Taxable")),
        "roc_pct": float(r.get("ROC (%)", 0) or 0) / 100.0,
        "div_per_sh": dstats[payout_mode],
        "low_ann": dstats["low_ann"],
        "avg_ann": dstats["avg_ann"],
        "high_ann": dstats["high_ann"],
    })

if not positions:
    st.warning("Add at least one valid stock ticker to see projections.")
    st.stop()

# --- Year-by-Year Simulation ---
def run_sim(apply_crash: bool, mode_override: str = None):
    sim_pos = [dict(p) for p in positions]
    cash = 0.0
    if apply_crash and crash_year == 0:
        for p in sim_pos:
            p["price"] *= (1 - crash_pct)

    def get_div_ps(p):
        return p[mode_override] if mode_override else p["div_per_sh"]

    vals = [sum(p["shares"] * p["price"] for p in sim_pos) + cash]
    divs_yr = [sum(p["shares"] * get_div_ps(p) for p in sim_pos)]
    total_tax_paid = 0.0

    for y in range(1, years + 1):
        yr_div_total = 0.0
        for p in sim_pos:
            gross_div = max(0.0, p["shares"] * get_div_ps(p))
            yr_div_total += gross_div
            roc_amt = gross_div * p["roc_pct"]
            taxable_div = gross_div - roc_amt

            if p["account"] == "Taxable":
                tax = taxable_div * div_tax_rate
                if roc_amt <= p["basis"]:
                    p["basis"] -= roc_amt
                else:
                    tax += (roc_amt - p["basis"]) * ltcg_rate
                    p["basis"] = 0.0
            else:
                tax = 0.0

            total_tax_paid += tax
            net_div = max(0.0, gross_div - tax)
            p["price"] *= (1 + price_growth)

            if drip_on and p["price"] > 0:
                p["shares"] += net_div / p["price"]
                if p["account"] == "Taxable":
                    p["basis"] += net_div
            else:
                cash += net_div

        if apply_crash and y == crash_year:
            for p in sim_pos:
                p["price"] *= (1 - crash_pct)

        cash += monthly_contrib * 12
        vals.append(sum(p["shares"] * p["price"] for p in sim_pos) + cash)
        divs_yr.append(yr_div_total)

    return vals, divs_yr, total_tax_paid

norm_vals, norm_divs, norm_tax = run_sim(apply_crash=False)
crash_vals, crash_divs, crash_tax = run_sim(apply_crash=True)
_, low_divs, _ = run_sim(apply_crash=False, mode_override="low_ann")
_, avg_divs, _ = run_sim(apply_crash=False, mode_override="avg_ann")
_, high_divs, _ = run_sim(apply_crash=False, mode_override="high_ann")
years_x = list(range(years + 1))

# --- Warning Banner ---
if crash_vals[-1] < goal_amount:
    shortfall = goal_amount - crash_vals[-1]
    st.error(
        f"**Crash Warning (-{int(crash_pct*100)}% in Year {crash_year}):** "
        f"Your projected balance drops to **${crash_vals[-1]:,.0f}** — **${shortfall:,.0f} short** of your ${goal_amount:,.0f} goal."
    )
else:
    st.success(
        f"**On Track (Crash-Resilient):** Even after a **-{int(crash_pct*100)}%** drop in Year {crash_year}, "
        f"you finish at **${crash_vals[-1]:,.0f}**, above your ${goal_amount:,.0f} goal."
    )

# --- KPI Row ---
m1, m2, m3, m4 = st.columns(4)
m1.metric("Starting Portfolio", f"${norm_vals[0]:,.0f}")
m2.metric(f"Projected (Year {years})", f"${norm_vals[-1]:,.0f}", f"${norm_vals[-1] - goal_amount:,.0f} vs goal")
m3.metric(f"After -{int(crash_pct*100)}% Crash", f"${crash_vals[-1]:,.0f}", f"${crash_vals[-1] - norm_vals[-1]:,.0f}")
m4.metric("Est. Monthly Income (Now)", f"${norm_divs[0]/12:,.0f}/mo", f"${norm_divs[0]:,.0f}/yr | Tax ({years}y): ${norm_tax:,.0f}")

# --- Portfolio Value Chart ---
fig = go.Figure()
fig.add_trace(go.Scatter(x=years_x, y=norm_vals, name="Baseline Growth", line=dict(width=3)))
fig.add_trace(go.Scatter(
    x=years_x, y=crash_vals,
    name=f"-{int(crash_pct*100)}% Crash (Year {crash_year})",
    line=dict(width=3, dash="dash", color="crimson"),
))
fig.add_hline(y=goal_amount, line_dash="dot", line_color="green", annotation_text=f"Goal: ${goal_amount:,.0f}")
fig.update_layout(
    title="Projected Portfolio Value (DRIP + ROC Basis Adjusted)",
    xaxis_title="Years From Today",
    yaxis_title="Portfolio Value ($)",
    hovermode="x unified",
    template="plotly_white",
)
st.plotly_chart(fig, use_container_width=True)

# --- Monthly Income Chart (Low / Avg / High) ---
fig_inc = go.Figure()
fig_inc.add_trace(go.Scatter(
    x=years_x, y=[d / 12 for d in low_divs],
    name="Lowest Payout (Monthly)",
    line=dict(width=2.5, dash="dot", color="orange"),
))
fig_inc.add_trace(go.Scatter(
    x=years_x, y=[d / 12 for d in avg_divs],
    name="12-Mo Average (Monthly)",
    line=dict(width=3, color="#1f77b4"),
))
fig_inc.add_trace(go.Scatter(
    x=years_x, y=[d / 12 for d in high_divs],
    name="Highest Payout (Monthly)",
    line=dict(width=2.5, dash="dash", color="green"),
))
fig_inc.update_layout(
    title="Projected Monthly Dividend Income (Low vs. Avg vs. High)",
    xaxis_title="Years From Today",
    yaxis_title="Est. Monthly Income ($/mo)",
    hovermode="x unified",
    template="plotly_white",
)
st.plotly_chart(fig_inc, use_container_width=True)

# --- Dollar-Split Allocator ---
st.divider()
st.subheader("Dollar-Split Allocator")
split_amt = st.number_input("Amount to Split ($)", value=float(monthly_contrib), step=100.0)
if "allocs" not in st.session_state:
    st.session_state.allocs = pd.DataFrame([
        {"Ticker": "VOO", "Weight (%)": 60.0},
        {"Ticker": "SCHD", "Weight (%)": 40.0},
    ])
st.session_state.allocs = st.data_editor(
    st.session_state.allocs,
    key="allocs_editor",
    num_rows="dynamic",
    use_container_width=True,
)
tot_w = st.session_state.allocs["Weight (%)"].sum()
if abs(tot_w - 100.0) > 0.01:
    st.warning(f"Weights total **{tot_w:.1f}%** — adjust to equal **100%**.")
else:
    split_rows = []
    for _, r in st.session_state.allocs.iterrows():
        tkr = str(r["Ticker"]).upper().strip()
        w = float(r["Weight (%)"])
        if tkr:
            p = get_price(tkr)
            d = split_amt * (w / 100.0)
            split_rows.append({
                "Ticker": tkr,
                "Weight (%)": w,
                "Dollars": f"${d:,.2f}",
                "Price": f"${p:,.2f}" if p > 0 else "N/A",
                "Shares to Buy": round(d / p, 4) if p > 0 else 0.0,
            })
    st.dataframe(pd.DataFrame(split_rows), use_container_width=True)
