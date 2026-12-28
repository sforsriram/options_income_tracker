#!/usr/bin/env python3
"""CLI report for the options income tracker.

Usage:
    python main.py                          # sample data
    python main.py data/private/trades.csv  # your real trades
    python main.py --target 900             # monthly target override

For the interactive dashboard: streamlit run app.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.tracker import MONTHLY_TARGET, load_trades, render_report

ROOT = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "csv",
        nargs="?",
        type=Path,
        default=ROOT / "data" / "sample_trades.csv",
        help="Trades CSV (default: data/sample_trades.csv)",
    )
    parser.add_argument(
        "--target",
        type=float,
        default=MONTHLY_TARGET,
        help="Monthly premium target in dollars (default: 900)",
    )
    args = parser.parse_args(argv)

    if not args.csv.exists():
        print(f"CSV not found: {args.csv}", file=sys.stderr)
        return 1

    trades = load_trades(args.csv)
    print(render_report(trades, args.target))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
