"""Streamlit dashboard for the options income tracker.

Run locally:
    streamlit run app.py

Then point the sidebar at your private CSV (data/private/trades.csv)
or explore with the committed sample data. Nothing leaves your machine.
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from src.tracker import (
    MONTHLY_TARGET,
    cash_secured_by_ticker,
    extra_stats,
    filter_trades,
    load_trades,
    monthly_summary,
    totals,
)

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "data" / "sample_trades.csv"
PRIVATE = ROOT / "data" / "private" / "trades.csv"

GREEN = "#00e676"
BLUE = "#4da3ff"
GREY = "#8b98a9"
CHART_HEIGHT = 260


def bar_chart(df: pd.DataFrame, x: str, y: str, color: str = GREEN,
              y_title: str = "") -> alt.Chart:
    """Consistent dark-terminal bar chart, sorted descending."""
    return (
        alt.Chart(df)
        .mark_bar(color=color, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X(f"{x}:N", sort="-y", title=None,
                    axis=alt.Axis(labelAngle=0, labelColor=GREY)),
            y=alt.Y(f"{y}:Q", title=y_title,
                    axis=alt.Axis(labelColor=GREY, gridColor="#1f2a3a")),
            tooltip=[x, y],
        )
        .properties(height=CHART_HEIGHT)
        .configure_view(strokeWidth=0)
        .configure_axis(domainColor="#1f2a3a", tickColor="#1f2a3a")
    )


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
    h2, h3 { color: #00e676; font-size: 1.1rem; }
    [data-testid="stSidebar"] { background-color: #0d1219; }
    hr { border-color: #1f2a3a; }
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
total_contracts = sum(t.contracts for t in view)
open_contracts = sum(t.contracts for t in view if t.status == "open")
cols = st.columns(6)
cols[0].metric("Premium collected", f"${summary['premium_collected']:,.0f}")
cols[1].metric("Realized", f"${summary['premium_realized']:,.0f}")
cols[2].metric("At risk (open)", f"${summary['premium_at_risk']:,.0f}")
cols[3].metric("Cash secured", f"${summary['cash_secured_open']:,.0f}")
cols[4].metric(
    "Premium / secured", f"{summary['premium_pct_of_secured']:.2f}%"
)
cols[5].metric(
    "Contracts traded",
    f"{total_contracts}",
    delta=f"{open_contracts} open",
    delta_color="off",
)
stats = extra_stats(view)
scols = st.columns(5)
scols[0].metric(
    "Avg premium / trade", f"${stats['avg_premium_per_trade']:,.0f}"
)
scols[1].metric(
    "Avg premium / contract",
    f"${stats['avg_premium_per_contract']:,.0f}",
)
scols[2].metric(
    "Annualized return (CSPs)",
    f"{stats['avg_annualized_return_pct']:.0f}%",
)
scols[3].metric(
    "Win rate (expired worthless)",
    f"{stats['win_rate_pct']:.0f}%"
    if stats["win_rate_pct"] is not None
    else "—",
)
scols[4].metric(
    "Avg |delta| at entry",
    f"{stats['avg_delta_at_entry']:.2f}"
    if stats["avg_delta_at_entry"] is not None
    else "not logged",
)
if summary["assigned_count"]:
    st.info(
        f"{summary['assigned_count']} assigned trade(s) — "
        f"${summary['assigned_premium']:,.0f} premium offsets share cost, "
        "not counted as realized income."
    )

st.divider()

# --- Row 1: monthly vs target | premium by ticker ----------------------
row1_left, row1_right = st.columns(2)

with row1_left:
    st.subheader("Monthly premium vs target")
    monthly = pd.DataFrame(monthly_summary(view, target))
    if not monthly.empty:
        melted = monthly.melt(
            id_vars="month",
            value_vars=["premium_collected", "target"],
            var_name="series",
            value_name="amount",
        )
        chart = (
            alt.Chart(melted)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("month:N", title=None,
                        axis=alt.Axis(labelAngle=0, labelColor=GREY)),
                y=alt.Y("amount:Q", title="$",
                        axis=alt.Axis(labelColor=GREY, gridColor="#1f2a3a")),
                color=alt.Color(
                    "series:N",
                    scale=alt.Scale(
                        domain=["premium_collected", "target"],
                        range=[GREEN, BLUE],
                    ),
                    legend=alt.Legend(title=None, labelColor=GREY),
                ),
                xOffset="series:N",
                tooltip=["month", "series", "amount"],
            )
            .properties(height=CHART_HEIGHT)
            .configure_view(strokeWidth=0)
            .configure_axis(domainColor="#1f2a3a", tickColor="#1f2a3a")
        )
        st.altair_chart(chart, use_container_width=True)
        st.dataframe(monthly, use_container_width=True, hide_index=True)
    else:
        st.write("No trades match the filters.")

with row1_right:
    st.subheader("Premium by ticker (% of total)")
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
        by_ticker["pct"] = (
            (by_ticker["premium"] / total_premium * 100).round(1)
            if total_premium
            else 0.0
        )
        donut = (
            alt.Chart(by_ticker)
            .mark_arc(innerRadius=70, outerRadius=115, stroke="#0a0e14",
                      strokeWidth=2)
            .encode(
                theta=alt.Theta("premium:Q"),
                color=alt.Color(
                    "ticker:N",
                    scale=alt.Scale(
                        range=["#00e676", "#4da3ff", "#ffd54d",
                               "#ff8a65", "#ba68c8", "#4db6ac"]
                    ),
                    legend=alt.Legend(title=None, labelColor=GREY),
                ),
                tooltip=["ticker", "premium", "pct"],
            )
            .properties(height=CHART_HEIGHT)
            .configure_view(strokeWidth=0)
        )
        st.altair_chart(donut, use_container_width=True)
        st.dataframe(
            by_ticker.rename(columns={"pct": "% of premium"}),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.write("No trades match the filters.")

st.divider()

# --- Row 2: cash secured | premium by strategy -------------------------
row2_left, row2_right = st.columns(2)

with row2_left:
    st.subheader("Cash secured by ticker (open CSPs)")
    secured = pd.DataFrame(cash_secured_by_ticker(view))
    if not secured.empty:
        st.altair_chart(
            bar_chart(secured, "ticker", "cash_secured", color=BLUE,
                      y_title="$ secured"),
            use_container_width=True,
        )
        st.dataframe(secured, use_container_width=True, hide_index=True)
    else:
        st.write("No open cash-secured puts in this view.")

with row2_right:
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
        st.altair_chart(
            bar_chart(by_strategy, "strategy", "premium", y_title="$ premium"),
            use_container_width=True,
        )
        st.dataframe(by_strategy, use_container_width=True, hide_index=True)
    else:
        st.write("No trades match the filters.")

st.divider()

# --- Trade timeline ------------------------------------------------------
st.subheader("Trade timeline — contracts opened vs expiring")
if view:
    timeline_rows = []
    for t in view:
        timeline_rows.append(
            {"date": t.date_opened, "event": "Opened",
             "contracts": t.contracts, "ticker": t.ticker}
        )
        end_date = t.date_closed or t.expiry
        end_label = "Expired/closed" if t.status != "open" else "Expiring"
        timeline_rows.append(
            {"date": end_date, "event": end_label,
             "contracts": t.contracts, "ticker": t.ticker}
        )
    timeline = pd.DataFrame(timeline_rows)
    timeline["date"] = pd.to_datetime(timeline["date"])
    agg = (
        timeline.groupby(["date", "event"], as_index=False)["contracts"]
        .sum()
    )
    chart = (
        alt.Chart(agg)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X("date:T", title=None,
                    axis=alt.Axis(format="%b %d", labelColor=GREY)),
            y=alt.Y("contracts:Q", title="contracts",
                    axis=alt.Axis(labelColor=GREY, gridColor="#1f2a3a")),
            color=alt.Color(
                "event:N",
                scale=alt.Scale(
                    domain=["Opened", "Expiring", "Expired/closed"],
                    range=[GREEN, BLUE, GREY],
                ),
                legend=alt.Legend(title=None, labelColor=GREY),
            ),
            xOffset="event:N",
            tooltip=["date:T", "event", "contracts"],
        )
        .properties(height=CHART_HEIGHT)
        .configure_view(strokeWidth=0)
        .configure_axis(domainColor="#1f2a3a", tickColor="#1f2a3a")
    )
    st.altair_chart(chart, use_container_width=True)
    st.caption(
        "Green = contracts opened that day · Blue = contracts expiring "
        "that day (open) · Grey = already expired/closed."
    )
else:
    st.write("No trades match the filters.")

st.divider()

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
                "Cap": round(t.breakeven, 2),
                "Spot at entry": t.spot_at_entry,
                "Cushion %": round(t.cushion_pct, 1),
                "Status": t.status,
            }
            for t in sorted(calls, key=lambda t: t.premium_collected, reverse=True)
        ]
    )
    call_left, call_right = st.columns(2)
    with call_left:
        st.altair_chart(
            bar_chart(call_table, "Ticker", "Premium", y_title="$ premium"),
            use_container_width=True,
        )
    with call_right:
        st.dataframe(call_table, use_container_width=True, hide_index=True)
    st.caption(
        f"Covered-call premium: ${sum(t.premium_collected for t in calls):,.0f} "
        f"across {len(calls)} position(s) — no cash secured, shares already held."
    )
else:
    st.write("No covered calls in this view.")

st.divider()


def trade_table(rows) -> pd.DataFrame:
    return pd.DataFrame(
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
                "Days to expiry": t.days_to_expiry()
                if t.status == "open"
                else None,
                "Delta": t.delta_at_entry,
                "IV %": t.iv_at_entry,
                "Status": t.status,
                "Closed": t.date_closed,
                "Close cost": t.close_cost,
                "Realized": t.realized_premium,
            }
            for t in sorted(rows, key=lambda t: t.date_opened, reverse=True)
        ]
    )


# --- Open trades --------------------------------------------------------
open_trades = [t for t in view if t.status == "open"]
st.subheader(f"Open trades ({len(open_trades)})")
if open_trades:
    st.dataframe(
        trade_table(open_trades), use_container_width=True, hide_index=True
    )
else:
    st.write("No open trades in this view.")

# --- Closed / expired / assigned ---------------------------------------
closed_trades = [t for t in view if t.status != "open"]
st.subheader(f"Closed trades ({len(closed_trades)})")
if closed_trades:
    st.dataframe(
        trade_table(closed_trades), use_container_width=True, hide_index=True
    )
    st.caption(
        "Realized premium here is what you kept: premium collected minus "
        "close cost. Assigned trades show premium as cost offset, not income."
    )
else:
    st.write(
        "Nothing closed yet. When a contract expires, is bought back, or "
        "assigns, update its status in the CSV (expired / closed / "
        "assigned) with date_closed and close_cost — it will move here "
        "and its premium will count as Realized up top."
    )
