"""Core math for the options income tracker.

Pure functions over a list of trade dicts loaded from CSV, so the same
logic powers the CLI report, the Streamlit dashboard, and the tests.

Trade CSV schema:
    date_opened, ticker, strategy (csp / covered_call / strangle_leg),
    strike, expiry, contracts, premium_per_contract, spot_at_entry,
    status (open / expired / closed / assigned), date_closed, close_cost

premium_per_contract is total dollars collected per contract
(e.g. 555.00 for a $5.55 option), close_cost likewise total dollars
paid to buy back (all contracts). Real trade files live in
data/private/ and are gitignored; only sample data is committed.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

MONTHLY_TARGET = 900.0  # Tesla payment $798.82 + $100 FSD, rounded
REALIZED_STATUSES = {"expired", "closed"}
OPEN_STATUS = "open"
ASSIGNED_STATUS = "assigned"


@dataclass
class Trade:
    date_opened: date
    ticker: str
    strategy: str
    strike: float
    expiry: date
    contracts: int
    premium_per_contract: float
    spot_at_entry: float
    status: str = OPEN_STATUS
    date_closed: date | None = None
    close_cost: float = 0.0
    delta_at_entry: float | None = None
    iv_at_entry: float | None = None

    @property
    def premium_collected(self) -> float:
        return self.premium_per_contract * self.contracts

    @property
    def premium_per_share(self) -> float:
        return self.premium_per_contract / 100.0

    @property
    def breakeven(self) -> float:
        """Put: strike - premium. Call: strike + premium (cap)."""
        if self.strategy == "covered_call":
            return self.strike + self.premium_per_share
        return self.strike - self.premium_per_share

    @property
    def cushion_pct(self) -> float:
        """Distance from spot at entry to breakeven, as % of spot.

        Positive means spot was on the safe side of breakeven at entry.
        """
        if self.spot_at_entry == 0:
            return 0.0
        if self.strategy == "covered_call":
            return (self.breakeven - self.spot_at_entry) / self.spot_at_entry * 100
        return (self.spot_at_entry - self.breakeven) / self.spot_at_entry * 100

    @property
    def cash_secured(self) -> float:
        """Cash tied up securing the trade (CSPs only; calls use shares)."""
        if self.strategy == "covered_call":
            return 0.0
        return self.strike * 100 * self.contracts

    @property
    def realized_premium(self) -> float:
        """Premium kept for finished trades; 0 while open/assigned.

        Assigned trades are flagged separately: the premium offsets the
        share purchase, it is not pure income.
        """
        if self.status in REALIZED_STATUSES:
            return self.premium_collected - self.close_cost
        return 0.0

    @property
    def at_risk_premium(self) -> float:
        return self.premium_collected if self.status == OPEN_STATUS else 0.0

    @property
    def month_opened(self) -> str:
        return self.date_opened.strftime("%Y-%m")

    def days_to_expiry(self, today: date | None = None) -> int:
        return (self.expiry - (today or date.today())).days

    @property
    def holding_days(self) -> int:
        """Planned holding period: opened to expiry (or close)."""
        end = self.date_closed or self.expiry
        return max((end - self.date_opened).days, 1)

    @property
    def annualized_return_pct(self) -> float:
        """Premium as % of cash secured, scaled to a year (CSPs)."""
        if not self.cash_secured:
            return 0.0
        return (
            self.premium_collected
            / self.cash_secured
            * 365
            / self.holding_days
            * 100
        )


def _parse_date(value: str) -> date:
    return date.fromisoformat(value.strip())


def load_trades(path: str | Path) -> list[Trade]:
    trades: list[Trade] = []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if not row.get("ticker"):
                continue
            trades.append(
                Trade(
                    date_opened=_parse_date(row["date_opened"]),
                    ticker=row["ticker"].strip().upper(),
                    strategy=row["strategy"].strip(),
                    strike=float(row["strike"]),
                    expiry=_parse_date(row["expiry"]),
                    contracts=int(row["contracts"]),
                    premium_per_contract=float(row["premium_per_contract"]),
                    spot_at_entry=float(row["spot_at_entry"]),
                    status=(row.get("status") or OPEN_STATUS).strip(),
                    date_closed=(
                        _parse_date(row["date_closed"])
                        if row.get("date_closed")
                        else None
                    ),
                    close_cost=float(row.get("close_cost") or 0.0),
                    delta_at_entry=(
                        float(row["delta_at_entry"])
                        if row.get("delta_at_entry")
                        else None
                    ),
                    iv_at_entry=(
                        float(row["iv_at_entry"])
                        if row.get("iv_at_entry")
                        else None
                    ),
                )
            )
    return trades


def filter_trades(
    trades: list[Trade],
    months: list[str] | None = None,
    tickers: list[str] | None = None,
    strategies: list[str] | None = None,
    statuses: list[str] | None = None,
) -> list[Trade]:
    """Slice the book. Empty/None filter means 'all'."""
    result = trades
    if months:
        result = [t for t in result if t.month_opened in months]
    if tickers:
        result = [t for t in result if t.ticker in tickers]
    if strategies:
        result = [t for t in result if t.strategy in strategies]
    if statuses:
        result = [t for t in result if t.status in statuses]
    return result


def monthly_summary(
    trades: list[Trade], target: float = MONTHLY_TARGET
) -> list[dict]:
    """Premium collected per month opened, vs the monthly target."""
    by_month: dict[str, dict] = defaultdict(
        lambda: {"premium": 0.0, "realized": 0.0, "trades": 0}
    )
    for trade in trades:
        bucket = by_month[trade.month_opened]
        bucket["premium"] += trade.premium_collected
        bucket["realized"] += trade.realized_premium
        bucket["trades"] += 1
    return [
        {
            "month": month,
            "premium_collected": round(values["premium"], 2),
            "realized": round(values["realized"], 2),
            "trades": values["trades"],
            "target": target,
            "pct_of_target": round(values["premium"] / target * 100, 1)
            if target
            else 0.0,
        }
        for month, values in sorted(by_month.items())
    ]


def totals(trades: list[Trade]) -> dict:
    collected = sum(t.premium_collected for t in trades)
    realized = sum(t.realized_premium for t in trades)
    at_risk = sum(t.at_risk_premium for t in trades)
    secured = sum(t.cash_secured for t in trades if t.status == OPEN_STATUS)
    assigned = [t for t in trades if t.status == ASSIGNED_STATUS]
    return {
        "trades": len(trades),
        "premium_collected": round(collected, 2),
        "premium_realized": round(realized, 2),
        "premium_at_risk": round(at_risk, 2),
        "cash_secured_open": round(secured, 2),
        "premium_pct_of_secured": round(at_risk / secured * 100, 2)
        if secured
        else 0.0,
        "assigned_count": len(assigned),
        "assigned_premium": round(
            sum(t.premium_collected for t in assigned), 2
        ),
    }


def cash_secured_by_ticker(trades: list[Trade]) -> list[dict]:
    by_ticker: dict[str, float] = defaultdict(float)
    for trade in trades:
        if trade.status == OPEN_STATUS and trade.cash_secured:
            by_ticker[trade.ticker] += trade.cash_secured
    return [
        {"ticker": ticker, "cash_secured": round(amount, 2)}
        for ticker, amount in sorted(
            by_ticker.items(), key=lambda item: -item[1]
        )
    ]


def extra_stats(trades: list[Trade]) -> dict:
    """Averages, win rate, and discipline checks (delta/IV when logged)."""
    closed = [t for t in trades if t.status != OPEN_STATUS]
    expired = [t for t in trades if t.status == "expired"]
    csps = [t for t in trades if t.cash_secured]
    deltas = [abs(t.delta_at_entry) for t in trades if t.delta_at_entry]
    ivs = [t.iv_at_entry for t in trades if t.iv_at_entry]
    return {
        "avg_premium_per_trade": round(
            sum(t.premium_collected for t in trades) / len(trades), 2
        )
        if trades
        else 0.0,
        "avg_premium_per_contract": round(
            sum(t.premium_collected for t in trades)
            / sum(t.contracts for t in trades),
            2,
        )
        if trades and sum(t.contracts for t in trades)
        else 0.0,
        "win_rate_pct": round(len(expired) / len(closed) * 100, 1)
        if closed
        else None,
        "avg_annualized_return_pct": round(
            sum(t.annualized_return_pct for t in csps) / len(csps), 1
        )
        if csps
        else 0.0,
        "avg_delta_at_entry": round(sum(deltas) / len(deltas), 2)
        if deltas
        else None,
        "avg_iv_at_entry": round(sum(ivs) / len(ivs), 1) if ivs else None,
    }


def render_report(trades: list[Trade], target: float = MONTHLY_TARGET) -> str:
    summary = totals(trades)
    lines = [
        "# Options Income Report",
        "",
        f"- Trades: {summary['trades']}",
        f"- Premium collected: ${summary['premium_collected']:,.2f}",
        f"- Premium realized: ${summary['premium_realized']:,.2f}",
        f"- Premium at risk (open): ${summary['premium_at_risk']:,.2f}",
        f"- Cash secured (open CSPs): ${summary['cash_secured_open']:,.2f} "
        f"({summary['premium_pct_of_secured']}% premium)",
        f"- Assigned: {summary['assigned_count']} trade(s), "
        f"${summary['assigned_premium']:,.2f} premium offsetting share cost",
        "",
        "## Monthly vs target",
        "",
        "| Month | Collected | Realized | Target | % of target | Trades |",
        "|---|---|---|---|---|---|",
    ]
    for row in monthly_summary(trades, target):
        lines.append(
            f"| {row['month']} | ${row['premium_collected']:,.2f} "
            f"| ${row['realized']:,.2f} | ${row['target']:,.0f} "
            f"| {row['pct_of_target']}% | {row['trades']} |"
        )
    return "\n".join(lines) + "\n"
