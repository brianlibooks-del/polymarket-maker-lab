"""
config.py
=========
Public defaults live here. Set credentials through environment variables.
No logic – just constants.
"""

# ---------------------------------------------------------------------------
# Credentials
# ---------------------------------------------------------------------------
import os

# Credentials are never stored in tracked source files.
PRIVATE_KEY: str = os.getenv("POLYMARKET_PRIVATE_KEY", "")

# Your Polymarket proxy/funder address (the address shown on polymarket.com).
POLY_MARKET_ADDRESS: str = os.getenv("POLYMARKET_FUNDER_ADDRESS", "")


def require_live_credentials() -> None:
    if not PRIVATE_KEY or not POLY_MARKET_ADDRESS:
        raise RuntimeError(
            "Live trading requires POLYMARKET_PRIVATE_KEY and "
            "POLYMARKET_FUNDER_ADDRESS environment variables."
        )

# ---------------------------------------------------------------------------
# CLOB endpoints
# ---------------------------------------------------------------------------
# Mainnet
CLOB_HOST: str = "https://clob.polymarket.com"

# Polymarket WebSocket endpoint for real-time market data.
WS_URL: str = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

# ---------------------------------------------------------------------------
# Legacy market references. The runners discover current markets by epoch.
# ---------------------------------------------------------------------------
# Each entry maps a human-readable label to the CLOB condition ID.
MARKETS: dict[str, str] = {
    "BTC_5M": "0xb57a60443b7d449cb195bbdc942b160549436f684f2b2dc2a50c305e72b64810",
    "ETH_5M": "0x5aeaaa789ead4d668bc5cfddf3ba923a46b12636d005757108416361d3c9d847",
}

# ---------------------------------------------------------------------------
# Order sizing
# ---------------------------------------------------------------------------
# Dollar (USDC) amount per individual order leg.
ORDER_SIZE: float = 5.0

# Maximum total USDC exposure across all open positions.
MAX_POSITION: float = 100.0

# ---------------------------------------------------------------------------
# Paper Trading Engine v2 (pte_*.py)
# ---------------------------------------------------------------------------
# Starting cash for the paper portfolio.
INITIAL_CASH: float = 1000.0

# Shares per order leg.
ORDER_SIZE_SHARES: float = 10.0

# ---------------------------------------------------------------------------
# Quoting parameters  –  ladder configuration
# ---------------------------------------------------------------------------
# Offset of the innermost (tightest) bid/ask level from mid.
QUOTE_OFFSET: float = 0.005

# Additional spacing between each successive ladder level.
# Level k is placed at mid ± (QUOTE_OFFSET + k * LEVEL_SPACING), k = 0..N-1
LEVEL_SPACING: float = 0.005

# Number of bid levels and ask levels to maintain per token.
# 5 levels × 2 sides × 4 tokens = up to 40 resting orders.
QUOTE_LEVELS: int = 5

# Minimum price change before a resting level is cancelled and replaced.
REQUOTE_THRESHOLD: float = 0.003

# Target profit when selling a filled position.
# E.g. 0.02 → sell 2 cents above the fill price.
PROFIT_TARGET: float = 0.02

# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------
# How often (seconds) the quote engine refreshes all resting orders.
# At 0.5 s this produces ~600 heartbeats per 5-minute epoch.
QUOTE_INTERVAL: float = 0.5

# Legacy alias kept for any references in other modules.
LOOP_INTERVAL: float = 2.0

# How long (seconds) to wait for the WebSocket to deliver its first snapshot
# before giving up.
WS_TIMEOUT: float = 10.0
