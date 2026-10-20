"""
fill_simulator.py
=================
Realistic limit-order fill simulation for backtesting.

Fill model assumptions (documented)
=====================================
1. PRICE PRIORITY — MID-PRICE CROSSING
   Because the data source (Polymarket CLOB prices-history) returns only the
   trade price (mid/last trade), not a full level-2 order book, we use the
   candle trade price `tick.mid` as the crossing reference:

     BUY  limit fills when  tick.mid ≤ order.price
          (a trade occurred at or below our bid — someone sold at our price)

     SELL limit fills when  tick.mid ≥ order.price
          (a trade occurred at or above our ask — someone bought at our price)

   This is slightly optimistic vs. a true level-2 model (we assume 0 spread
   between trade price and our limit), which is offset by the conservative
   queue-position factor below.

2. QUEUE POSITION (time priority)
   QUEUE_POSITION_FACTOR ∈ [0, 1]:
     • 0.0 → optimistic  (we're first in queue)
     • 0.5 → conservative (half volume trades ahead of us)  ← default
     • 1.0 → pessimistic  (we're last)
   Only the fraction (1 − factor) of available volume can fill our order.

3. VOLUME — ZERO-VOLUME FALLBACK
   Polymarket candles often omit volume (only `t` and `p` are guaranteed).
   When candle volume is 0 we assume the minimum volume needed to fill one
   full order size (ORDER_SIZE × 2).  This means: any tick where the price
   crosses our limit is treated as having enough volume to fill us.
   This is documented as the most significant simplifying assumption.

4. PARTIAL FILLS
   Supported.  Remaining size stays open for future ticks.

5. MINIMUM FILL SIZE
   Fills < 0.01 USDC are discarded as rounding noise.

6. NO MARKET IMPACT
   Order sizes ($5 default) are assumed too small to move the market.

7. ONE FILL EVENT PER TICK PER ORDER
   Each candle (~60 s) generates at most one fill event per order.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from historical_feed import MarketTick

logger = logging.getLogger(__name__)

MIN_FILL_SIZE       : float = 0.01
DEFAULT_QUEUE_POS   : float = 0.50    # fraction of volume ahead of us


# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class SimOrder:
    """A limit order resting in the simulated order book."""
    order_id     : str
    token_id     : str
    side         : str       # "BUY" or "SELL"
    price        : float
    size         : float     # remaining unfilled USDC size
    orig_size    : float     # original order size (USDC)
    is_fill_sell : bool = False
    placed_at    : int  = 0  # simulation timestamp when order was placed


@dataclass
class Fill:
    """A fill event produced by the simulator."""
    order_id   : str
    token_id   : str
    side       : str
    fill_price : float
    fill_size  : float       # USDC filled
    timestamp  : int
    is_partial : bool = False


# ─────────────────────────────────────────────────────────────────────────────
class FillSimulator:
    """
    Evaluates open limit orders against each market tick and returns fills.

    Parameters
    ----------
    queue_position : float
        Fraction of same-level volume we assume trades AHEAD of us.
        0.0 = optimistic, 0.5 = conservative (default), 1.0 = pessimistic.
    """

    def __init__(self, queue_position: float = DEFAULT_QUEUE_POS):
        self._qpos = max(0.0, min(1.0, queue_position))

    @property
    def available_fraction(self) -> float:
        """Fraction of candle volume that can reach our queue position."""
        return max(0.05, 1.0 - self._qpos)

    def simulate_tick(
        self,
        open_orders : list[SimOrder],
        tick        : MarketTick,
        prev_tick   : Optional[MarketTick] = None,
    ) -> list[Fill]:
        """
        Evaluate open orders against *tick*; return any fills.

        Mutates order.size in-place for partial fills.
        Fully-filled orders (size ≤ MIN_FILL_SIZE) should be removed by caller.
        """
        import config as _cfg
        # Volume fallback: if candle has no volume, assume enough to fill one order
        raw_vol   = tick.volume if tick.volume > 0 else _cfg.ORDER_SIZE * 2
        avail_vol = raw_vol * self.available_fraction
        fills: list[Fill] = []

        for order in open_orders:
            if order.token_id != tick.token_id:
                continue
            if order.size < MIN_FILL_SIZE:
                continue
            if avail_vol < MIN_FILL_SIZE:
                break

            fill = self._try_fill(order, tick, avail_vol)
            if fill:
                fills.append(fill)
                avail_vol = max(0.0, avail_vol - fill.fill_size)

        return fills

    # ── internal ─────────────────────────────────────────────────────────────

    def _try_fill(
        self,
        order    : SimOrder,
        tick     : MarketTick,
        avail_vol: float,
    ) -> Optional[Fill]:
        """
        Attempt to fill *order* against *tick*.

        Uses mid-price crossing (see module docstring assumption #1).
        BUY  fills when trade price ≤ our bid.
        SELL fills when trade price ≥ our ask.
        """
        if order.side == "BUY":
            if tick.mid > order.price:
                return None
        else:  # SELL
            if tick.mid < order.price:
                return None

        # Price condition met – how much volume can fill us?
        fill_size  = min(order.size, avail_vol)
        if fill_size < MIN_FILL_SIZE:
            return None

        is_partial  = fill_size < (order.size - MIN_FILL_SIZE)
        order.size -= fill_size           # mutate remaining size

        return Fill(
            order_id   = order.order_id,
            token_id   = order.token_id,
            side       = order.side,
            fill_price = order.price,     # never fill worse than our limit
            fill_size  = fill_size,
            timestamp  = tick.timestamp,
            is_partial = is_partial,
        )
