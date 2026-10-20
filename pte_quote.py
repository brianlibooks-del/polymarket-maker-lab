"""
pte_quote.py  —  Paper Trading Engine: Quote Engine
====================================================
Computes a ladder of desired bid and ask levels from the live order book.

Strategy: symmetric mid-price market making with N levels per side.
  Level k offset = QUOTE_OFFSET + k * LEVEL_SPACING  (k = 0 … QUOTE_LEVELS-1)

  bid[k] = mid − offset[k]
  ask[k] = mid + offset[k]

This produces QUOTE_LEVELS bids and QUOTE_LEVELS asks per token,
giving up to 2 × QUOTE_LEVELS × 4 tokens = 40 resting orders.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import config
from pte_models import OrderBook, TokenInfo


@dataclass
class LevelQuote:
    """One desired price level (bid or ask) for a single token."""
    token_id : str
    side     : str    # "BUY" | "SELL"
    price    : float
    shares   : float
    level    : int    # 0 = innermost (tightest spread)


@dataclass
class DesiredQuote:
    """Full ladder of desired bids and asks for one token."""
    token_id : str
    bids     : list[LevelQuote] = field(default_factory=list)
    asks     : list[LevelQuote] = field(default_factory=list)

    def all_levels(self) -> list[LevelQuote]:
        return self.bids + self.asks


class QuoteEngine:
    """
    Symmetric multi-level market-making quote strategy.

    Maintains QUOTE_LEVELS bid levels and QUOTE_LEVELS ask levels per token.
    Ask levels are always placed regardless of inventory — in binary markets,
    quoting the ask side is equivalent to buying the complementary token.
    """

    def compute(
        self,
        token : TokenInfo,
        book  : OrderBook,
    ) -> Optional[DesiredQuote]:
        """
        Compute the full desired ladder for one token.
        Returns None when no book data is available.
        """
        mid = book.mid()
        if mid is None:
            return None

        desired = DesiredQuote(token_id=token.token_id)

        for k in range(config.QUOTE_LEVELS):
            offset = config.QUOTE_OFFSET + k * config.LEVEL_SPACING

            bid_px = round(max(0.01, min(0.98, mid - offset)), 4)
            ask_px = round(max(0.02, min(0.99, mid + offset)), 4)

            if bid_px >= ask_px:
                continue  # degenerate level — skip

            desired.bids.append(LevelQuote(
                token_id = token.token_id,
                side     = "BUY",
                price    = bid_px,
                shares   = config.ORDER_SIZE_SHARES,
                level    = k,
            ))
            desired.asks.append(LevelQuote(
                token_id = token.token_id,
                side     = "SELL",
                price    = ask_px,
                shares   = config.ORDER_SIZE_SHARES,
                level    = k,
            ))

        if not desired.bids and not desired.asks:
            return None

        return desired
