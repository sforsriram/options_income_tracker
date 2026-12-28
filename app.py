"""Streamlit dashboard for the options income tracker.

Run locally:
    streamlit run app.py

Then point the sidebar at your private CSV (data/private/trades.csv)
or explore with the committed sample data. Nothing leaves your machine.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.tracker import (
    MONTHLY_TARGET,
    cash_secured_by_ticker,
    filter_trades,
    load_trades,
    monthly_summary,
    totals,
)

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "data" / "sample_trades.csv"
PRIVATE = ROOT / "data" / "private" / "trades.csv"

st.set_page_config(page_title="Options Income Tracker", layout="wide")
st.markdown(
    """
    <style>
    .stApp { background-color: #0a0e14; }
    [data-testid="stMetric"] {
        background-color: #121822;
        border: 1px solid #1f2a3a;
        border-left: 3px solid #00e676;
        border-radius: 6px;
        padding: 12px 16px;
    }
    [data-testid="stMetricValue"] {
        color: #00e676;
        font-family: monospace;
        font-size: 1.9rem;
    }
    [data-testid="stMetricLabel"] {
        color: #8b98a9;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        font-size: 0.75rem;
    }
    h1, h2, h3 { font-family: monospace; }
    h1 { color: #e6edf3; }
    h2, h3 { color: #00e676; }
    [data-testid="stSidebar"] { background-color: #0d1219; }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("📈 Options Income Tracker")
st.caption("Premium collected vs the $900/month Tesla target — slice and dice.")

# --- Data source -------------------------------------------------------
default_path = PRIVATE if PRIVATE.exists() else SAMPLE
with st.sidebar:
    st.header("Data")
    path_text = st.text_input("Trades CSV path", value=str(default_path))
    uploaded = st.file_uploader("…or upload a CSV", type="csv")
    target = st.number_input(
        "Monthly target ($)", value=MONTHLY_TARGET, step=50.0
    )

if uploaded is not None:
    tmp = ROOT / "data" / "private" / "uploaded.csv"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(uploaded.getvalue())
    trades = load_trades(tmp)
    source_label = f"uploaded file ({uploaded.name})"
else:
    trades = load_trades(path_text)
    source_label = path_text
st.caption(f"Source: {source_label} · {len(trades)} trades")

# --- Filters -----------------------------------------------------------
months = sorted({t.month_opened for t in trades})
tickers = sorted({t.ticker for t in trades})
strategies = sorted({t.strategy for t in trades})
statuses = sorted({t.status for t in trades})

with st.sidebar:
    st.header("Filters")
    sel_months = st.multiselect("Month opened", months, default=months)
    sel_tickers = st.multiselect("Ticker", tickers, default=tickers)
    sel_strategies = st.multiselect("Strategy", strategies, default=strategies)
    sel_statuses = st.multiselect("Status", statuses, default=statuses)

view = filter_trades(
    trades,
    months=sel_months,
    tickers=sel_tickers,
    strategies=sel_strategies,
    statuses=sel_statuses,
)

# --- Headline metrics --------------------------------------------------
summary = totals(view)
cols = st.columns(5)
cols[0].metric("Premium collected", f"${summary['premium_collected']:,.0f}")
cols[1].metric("Realized", f"${summary['premium_realized']:,.0f}")
cols[2].metric("At risk (open)", f"${summary['premium_at_risk']:,.0f}")
cols[3].metric("Cash secured", f"${summary['cash_secured_open']:,.0f}")
cols[4].metric(
    "Premium / secured", f"{summary['premium_pct_of_secured']:.2f}%"
)
if summary["assigned_count"]:
    st.info(
        f"{summary['assigned_count']} assigned trade(s) — "
        f"${summary['assigned_premium']:,.0f} premium offsets share cost, "
        "not counted as realized income."
    )

# --- Charts ------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Monthly premium vs target")
    monthly = pd.DataFrame(monthly_summary(view, target))
    if not monthly.empty:
        chart = monthly.set_index("month")[["premium_collected", "target"]]
        st.bar_chart(chart)
        st.dataframe(monthly, use_container_width=True, hide_index=True)
    else:
        st.write("No trades match the filters.")

with right:
    st.subheader("Cash secured by ticker (open CSPs)")
    secured = pd.DataFrame(cash_secured_by_ticker(view))
    if not secured.empty:
        st.bar_chart(secured.set_index("ticker"))
    else:
        st.write("No open cash-secured puts in this view.")

    st.subheader("Premium by strategy")
    by_strategy = (
        pd.DataFrame(
            [
                {"strategy": t.strategy, "premium": t.premium_collected}
                for t in view
            ]
        )
        .groupby("strategy", as_index=False)["premium"]
        .sum()
        if view
        else pd.DataFrame(columns=["strategy", "premium"])
    )
    if not by_strategy.empty:
        st.bar_chart(by_strategy.set_index("strategy"))
        st.dataframe(by_strategy, use_container_width=True, hide_index=True)

# --- Premium share by ticker -------------------------------------------
st.subheader("Premium by ticker")
if view:
    by_ticker = (
        pd.DataFrame(
            [
                {"ticker": t.ticker, "premium": t.premium_collected}
                for t in view
            ]
        )
        .groupby("ticker", as_index=False)["premium"]
        .sum()
        .sort_values("premium", ascending=False)
    )
    total_premium = by_ticker["premium"].sum()
    by_ticker["% of premium"] = (
        (by_ticker["premium"] / total_premium * 100).round(1)
        if total_premium
        else 0.0
    )
    tick_left, tick_right = st.columns(2)
    with tick_left:
        st.bar_chart(by_ticker.set_index("ticker")[["% of premium"]])
    with tick_right:
        st.dataframe(by_ticker, use_container_width=True, hide_index=True)
else:
    st.write("No trades match the filters.")

# --- Covered calls ------------------------------------------------------
st.subheader("Covered calls")
calls = [t for t in view if t.strategy == "covered_call"]
if calls:
    call_table = pd.DataFrame(
        [
            {
                "Ticker": t.ticker,
                "Strike": t.strike,
                "Expiry": t.expiry,
                "Contracts": t.contracts,
                "Premium": t.premium_collected,
                "Cap (strike + premium/share)": round(t.breakeven, 2),
                "Spot at entry": t.spot_at_entry,
                "Cushion %": round(t.cushion_pct, 1),
                "Status": t.status,
            }
            for t in sorted(calls, key=lambda t: t.premium_collected, reverse=True)
        ]
    )
    call_left, call_right = st.columns(2)
    with call_left:
        st.bar_chart(
            call_table.set_index("Ticker")[["Premium"]],
        )
    with call_right:
        st.dataframe(call_table, use_container_width=True, hide_index=True)
    st.caption(
        f"Covered-call premium: ${sum(t.premium_collected for t in calls):,.0f} "
        f"across {len(calls)} position(s) — no cash secured, shares already held."
    )
else:
    st.write("No covered calls in this view.")

# --- Trade table -------------------------------------------------------
st.subheader("Trades")
table = pd.DataFrame(
    [
        {
            "Opened": t.date_opened,
            "Ticker": t.ticker,
            "Strategy": t.strategy,
            "Strike": t.strike,
            "Expiry": t.expiry,
            "Contracts": t.contracts,
            "Premium": t.premium_collected,
            "Spot at entry": t.spot_at_entry,
            "Breakeven": round(t.breakeven, 2),
            "Cushion %": round(t.cushion_pct, 1),
            "Cash secured": t.cash_secured,
            "Status": t.status,
            "Realized": t.realized_premium,
        }
        for t in sorted(view, key=lambda t: t.date_opened, reverse=True)
    ]
)
st.dataframe(table, use_container_width=True, hide_index=True)
