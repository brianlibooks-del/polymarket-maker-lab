"""
pte_models.py  —  Paper Trading Engine: shared data types
==========================================================
All dataclasses used across components live here to avoid circular imports.
No logic; no side effects.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional


# ── Market identity ───────────────────────────────────────────────────────────

@dataclass
class TokenInfo:
    """One Polymarket outcome token (YES or NO for a single market)."""
    token_id : str
    market   : str   # e.g. "BTC_5M"
    outcome  : str   # "YES" | "NO"

    @property
    def label(self) -> str:
        return f"{self.market}-{self.outcome}"


# ── Order book ────────────────────────────────────────────────────────────────

@dataclass
class OrderBook:
    """Live order book for one token, maintained by the Market Data Engine."""
    token_id     : str
    bids         : dict[float, float] = field(default_factory=dict)  # price → shares
    asks         : dict[float, float] = field(default_factory=dict)
    last_updated : float              = field(default_factory=time.time)

    def best_bid(self) -> Optional[float]:
        return max(self.bids) if self.bids else None

    def best_ask(self) -> Optional[float]:
        return min(self.asks) if self.asks else None

    def mid(self) -> Optional[float]:
        b = self.best_bid()
        a = self.best_ask()
        if b is not None and a is not None:
            # In Polymarket binary books the ask side contains complementary NO
            # orders expressed as YES prices (ask 0.97 = NO bid 0.03), creating
            # an artificial spread of ~1.0.  When spread > 0.5 the true market
            # price is best_bid (≈ 1 − best_ask), so use that directly.
            if a - b > 0.5:
                return b
            return (b + a) / 2.0
        if b is not None:
            return b
        if a is not None:
            return round(1.0 - a, 4)   # complement: no bids → mid = 1 − best_ask
        return None

    def spread(self) -> Optional[float]:
        b, a = self.best_bid(), self.best_ask()
        if b is None or a is None:
            return None
        raw = a - b
        # Report synthetic tight spread for complementary binary books
        return round(raw if raw <= 0.5 else 1.0 - raw, 4)

    def top_bids(self, n: int = 5) -> list[tuple[float, float]]:
        return sorted(self.bids.items(), reverse=True)[:n]

    def top_asks(self, n: int = 5) -> list[tuple[float, float]]:
        return sorted(self.asks.items())[:n]


# ── Strategy outputs ──────────────────────────────────────────────────────────

@dataclass
class DesiredQuote:
    """
    What the Quote Engine wants maintained for one token.
    The Order Manager reads this and issues cancel/place instructions.
    """
    token_id   : str
    bid_price  : float
    bid_shares : float
    ask_price  : float
    ask_shares : float


# ── Exchange types ────────────────────────────────────────────────────────────

@dataclass
class Order:
    """A resting limit order held by the Exchange Simulator."""
    order_id    : str
    token_id    : str
    market      : str
    outcome     : str
    side        : str    # "BUY" | "SELL"
    price       : float
    size        : float  # original shares
    remaining   : float  # shares not yet filled
    queue_ahead : float  # shares ahead of us at this price level (FIFO)
    status      : str    # "OPEN" | "FILLED" | "PARTIAL" | "CANCELLED"
    placed_at   : float  # unix timestamp

    @property
    def label(self) -> str:
        return f"{self.market}-{self.outcome}"


@dataclass
class Fill:
    """An execution event produced by the Exchange Simulator."""
    fill_id    : str
    order_id   : str
    token_id   : str
    market     : str
    outcome    : str
    side       : str     # "BUY" | "SELL"
    price      : float
    shares     : float   # shares executed
    usdc       : float   # = shares × price
    timestamp  : float
    is_partial : bool = False

    @property
    def label(self) -> str:
        return f"{self.market}-{self.outcome}"


# ── GUI messaging ─────────────────────────────────────────────────────────────

@dataclass
class EngineUpdate:
    """
    A message placed on the engine's out_queue for the GUI to consume.
    kind  : string tag identifying the message type
    data  : arbitrary payload dict
    """
    kind : str
    data : dict = field(default_factory=dict)
