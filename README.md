# Options Income Tracker

Tracks short-option premium income against a monthly target — in my
case $900/month, the cost of a car payment plus a software subscription
I want options income to cover instead of my paycheck.

Log each trade in a CSV, then either print a markdown report or open
the **Streamlit dashboard** in your browser and slice the book by
month, ticker, strategy, and status.

## Dashboard

```bash
pip install -r requirements.txt
streamlit run app.py
```

Opens at `http://localhost:8501`. Sidebar filters for month / ticker /
strategy / status; headline metrics for premium collected, realized,
at risk, and cash secured; charts for monthly premium vs target, cash
secured by ticker, and premium by strategy; and a full trade table
with breakeven and cushion at entry.

Point it at your own CSV in the sidebar, or drop your file at
`data/private/trades.csv` (gitignored — real trades never get
committed; only the sample data in `data/sample_trades.csv` is public).

## CLI report

```bash
python main.py                          # sample data
python main.py data/private/trades.csv  # your real trades
python main.py --target 900             # monthly target override
```

Sample output: [examples/sample_report.md](examples/sample_report.md)

## Trade CSV schema

```csv
date_opened,ticker,strategy,strike,expiry,contracts,premium_per_contract,spot_at_entry,status,date_closed,close_cost
2026-12-01,JKL,csp,200,2027-01-29,1,610.00,214.30,open,,
```

- `strategy`: `csp` (cash-secured put), `covered_call`, `strangle_leg`
- `premium_per_contract`: total dollars collected per contract
  ($610.00 for a $6.10 option)
- `status`: `open`, `expired`, `closed`, `assigned`
- `close_cost`: total dollars paid to buy back (all contracts)

## Math

- **Breakeven** — put: strike − premium/share; call: strike + premium
- **Cushion %** — distance from spot at entry to breakeven
- **Cash secured** — strike × 100 × contracts (CSPs; calls use shares)
- **Realized premium** — collected − close cost, for expired/closed
  trades. Assigned trades are flagged separately: their premium
  offsets the share purchase, it isn't pure income.
- **Monthly** — premium grouped by month opened, vs the target

## Project layout

```
options_income_tracker/
├── app.py                    # Streamlit dashboard
├── main.py                   # CLI markdown report
├── src/
│   └── tracker.py            # CSV loading, math, filters, report
├── data/
│   ├── sample_trades.csv     # invented sample trades (committed)
│   └── private/              # your real trades (gitignored)
├── tests/test_tracker.py     # breakeven, cushion, totals, filters
└── examples/sample_report.md
```

## Tests

```bash
pip install pytest
python -m pytest tests/ -q
```

## Roadmap

- Live prices: current cushion on open trades
- Expiry calendar view
- Premium by delta bucket / IV at entry
- Export monthly report to PDF

## Disclaimer

Personal record-keeping for my own trades. Not investment advice, and
not connected to any broker.
