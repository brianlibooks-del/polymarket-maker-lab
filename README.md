# Polymarket Market Maker Lab

An experimental Python workspace for studying order books, passive quotes, paper trading, and backtests on Polymarket's short-duration markets.

**Start with paper mode.** It observes public market data and simulates fills locally. It does not place real orders or require a wallet.

## What's inside

| Area | Entry point | Purpose |
| --- | --- | --- |
| Paper trading | `pte_gui.py` | Watch a simulated portfolio and quotes against live market data |
| Backtesting | `backtest_window.py` | Explore historical-market simulations in a desktop window |
| Live trading prototype | `main.py` or `gui.py` | Submit real orders through the CLOB client; use only after reviewing the code and risks |

The `pte_*` modules implement the paper engine. `market_data.py` handles public order-book updates; `order_manager.py` handles live order submission. This is a research prototype, not a validated profitable strategy.

## Run the paper interface

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python pte_gui.py
```

The interface uses Tkinter. On systems where it is packaged separately, install your system's Tk support first. The paper interface needs network access to read public market data.

## Live mode

Live mode can place and cancel real orders. Credentials are read only from your environment:

```bash
export POLYMARKET_PRIVATE_KEY="your private key"
export POLYMARKET_FUNDER_ADDRESS="your proxy or funder address"
python main.py
```

Never commit credentials or put them in `config.py`. Both variables must be present before the live client starts. Review the default settings in `config.py`, especially size and exposure limits. Live execution has not been independently audited.

## Project status

This repository is a readable experiment. Market interfaces, dependencies, and exchange rules may have changed since it was written. Check the current Polymarket API and test with paper trading before relying on any live path.
