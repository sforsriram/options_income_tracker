"""Tests for tracker math: breakeven, cushion, totals, monthly, filters."""

from datetime import date
from pathlib import Path

from src.tracker import (
    Trade,
    cash_secured_by_ticker,
    filter_trades,
    load_trades,
    monthly_summary,
    totals,
)

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_trades.csv"


def make_trade(**overrides) -> Trade:
    base = dict(
        date_opened=date(2026, 12, 1),
        ticker="XYZ",
        strategy="csp",
        strike=100.0,
        expiry=date(2027, 1, 29),
        contracts=1,
        premium_per_contract=500.0,
        spot_at_entry=108.0,
        status="open",
    )
    base.update(overrides)
    return Trade(**base)


def test_put_breakeven_and_cushion():
    trade = make_trade()
    assert trade.breakeven == 95.0  # 100 - 5.00
    assert round(trade.cushion_pct, 2) == round((108 - 95) / 108 * 100, 2)


def test_call_breakeven_is_cap():
    trade = make_trade(strategy="covered_call", strike=110.0, spot_at_entry=104.0)
    assert trade.breakeven == 115.0
    assert trade.cash_secured == 0.0


def test_cash_secured_scales_with_contracts():
    assert make_trade(contracts=3).cash_secured == 30_000.0


def test_realized_vs_at_risk_vs_assigned():
    expired = make_trade(status="expired")
    closed = make_trade(status="closed", close_cost=150.0)
    assigned = make_trade(status="assigned")
    open_trade = make_trade(status="open")
    summary = totals([expired, closed, assigned, open_trade])
    assert summary["premium_collected"] == 2000.0
    assert summary["premium_realized"] == 500.0 + 350.0
    assert summary["premium_at_risk"] == 500.0
    assert summary["assigned_count"] == 1
    assert summary["assigned_premium"] == 500.0


def test_monthly_summary_vs_target():
    trades = [
        make_trade(date_opened=date(2026, 11, 3)),
        make_trade(date_opened=date(2026, 12, 1), premium_per_contract=400.0),
        make_trade(date_opened=date(2026, 12, 15), premium_per_contract=500.0),
    ]
    rows = monthly_summary(trades, target=900.0)
    assert [r["month"] for r in rows] == ["2026-11", "2026-12"]
    assert rows[1]["premium_collected"] == 900.0
    assert rows[1]["pct_of_target"] == 100.0


def test_filters_slice():
    trades = [
        make_trade(ticker="XYZ", strategy="csp", status="open"),
        make_trade(ticker="ABC", strategy="covered_call", status="expired"),
    ]
    assert len(filter_trades(trades, tickers=["XYZ"])) == 1
    assert len(filter_trades(trades, strategies=["covered_call"])) == 1
    assert len(filter_trades(trades, statuses=["open", "expired"])) == 2
    assert len(filter_trades(trades)) == 2


def test_cash_secured_by_ticker_open_only():
    trades = [
        make_trade(ticker="XYZ", contracts=2),
        make_trade(ticker="ABC", strike=50.0),
        make_trade(ticker="XYZ", status="expired"),
    ]
    rows = cash_secured_by_ticker(trades)
    assert rows[0] == {"ticker": "XYZ", "cash_secured": 20_000.0}
    assert rows[1] == {"ticker": "ABC", "cash_secured": 5_000.0}


def test_sample_csv_loads_and_totals():
    trades = load_trades(SAMPLE)
    assert len(trades) == 10
    summary = totals(trades)
    assert summary["premium_collected"] > 0
    assert summary["assigned_count"] == 1
