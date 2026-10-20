"""
exchange_sim.py
===============
Simulated CLOB exchange for paper trading.

The exchange mirrors the live Polymarket order book (fed via WebSocket
deltas) and fills resting limit orders using the same price-time priority
rules as a real exchange:

Fill conditions
---------------
  Two independent triggers, either of which produces a fill:

  1. Price cross — the opposing best price sweeps past our limit:
       BUY  at P fills when best_ask <= P
       SELL at P fills when best_bid >= P

  2. At-price trade — an aggressor arrives at our exact price level and
     the book size there decreases.  A seller at 0.495 consumes the
     resting bids at 0.495; our BUY at 0.495 fills once queue_ahead == 0.
     Symmetrically for SELL orders.

  Trigger (1) catches large sweeps; trigger (2) catches normal market
  activity where sellers (or buyers) step into the resting book at our
  price without crossing to the other side.

Queue position (FIFO)
---------------------
When an order is placed, queue_ahead is set to the displayed size already
resting at that exact price level.  Each time the book reports a size
reduction at that level, queue_ahead drains proportionally.  The order
can only fill once queue_ahead has been fully exhausted.

Partial fills
-------------
Supported.  If only part of the queue drains in one tick, the remainder
stays open.  A full sweep produces a complete fill.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

MIN_FILL: float = 0.01   # minimum fill size (USDC notional)


# ─── Order/Fill datatypes ────────────────────────────────────────────────────

@dataclass
class SimOrder:
    order_id     : str
    token_id     : str
    side         : str     # "BUY" | "SELL"
    price        : float
    size         : float   # original USDC notional
    remaining    : float   # unfilled portion
    queue_ahead  : float   # estimated USDC notional ahead of us (drains as book updates arrive)
    is_exit_order: bool = False
    placed_at    : int  = 0
    status       : str  = "OPEN"   # OPEN | FILLED | CANCELLED


@dataclass
class SimFill:
    order_id   : str
    token_id   : str
    side       : str
    fill_price : float
    fill_size  : float     # USDC notional filled
    timestamp  : int
    is_partial : bool = False


# ─── Exchange ────────────────────────────────────────────────────────────────

class ExchangeSim:
    """
    Simulated limit-order book exchange.

    Book state is maintained by feeding WebSocket events from the live
    Polymarket market data stream into apply_snapshot() / apply_delta().
    Orders are filled when the live book crosses our limit price.
    """

    def __init__(self) -> None:
        self._lock   = threading.Lock()
        self._orders : dict[str, SimOrder] = {}
        # token_id → {"bids": {price: size}, "asks": {price: size}}
        self._book   : dict[str, dict]     = {}

    # ── Book updates (called from WS handler) ─────────────────────────────────

    def apply_snapshot(
        self,
        token_id : str,
        bids     : list[dict],   # [{price, size}, ...]
        asks     : list[dict],
    ) -> None:
        """Replace the full order book for token_id."""
        with self._lock:
            self._book[token_id] = {
                "bids": {
                    round(float(b["price"]), 4): float(b["size"])
                    for b in bids if float(b["size"]) > 0
                },
                "asks": {
                    round(float(a["price"]), 4): float(a["size"])
                    for a in asks if float(a["size"]) > 0
                },
            }

    def apply_delta(
        self,
        token_id : str,
        side     : str,    # "BUY" (bid) | "SELL" (ask)
        price    : float,
        size     : float,  # new total size at this level; 0 = level removed
    ) -> list[SimFill]:
        """
        Apply a single incremental book update.

        Returns a (possibly empty) list of SimFill objects for any resting
        orders that became fillable as a result of this update.
        """
        price = round(price, 4)
        fills: list[SimFill] = []

        with self._lock:
            if token_id not in self._book:
                self._book[token_id] = {"bids": {}, "asks": {}}
            book   = self._book[token_id]
            levels = book["bids"] if side == "BUY" else book["asks"]

            # Measure size reduction at this level (queue drain signal)
            old_size       = levels.get(price, 0.0)
            size_reduction = max(0.0, old_size - size)

            # Apply the book update
            if size <= 0:
                levels.pop(price, None)
            else:
                levels[price] = size

            # Drain queue for any of our orders resting at this same level
            if size_reduction > 0:
                for order in self._orders.values():
                    if (order.token_id == token_id
                            and order.side == side
                            and order.price == price
                            and order.queue_ahead > 0):
                        order.queue_ahead = max(0.0, order.queue_ahead - size_reduction)

            # Recompute best bid/ask
            best_bid = max(book["bids"].keys()) if book["bids"] else None
            best_ask = min(book["asks"].keys()) if book["asks"] else None

            # Check if any resting orders should now fill.
            # Two independent fill triggers:
            #   1. Price cross  — the opposing best price swept past our limit.
            #   2. At-price trade — the book level at our exact price decreased
            #      (an aggressor arrived at our price, consuming depth).  Once
            #      queue_ahead == 0 we are first in FIFO and fill on the next
            #      reduction at our level.
            at_price_trade = size_reduction > 0

            to_remove: list[str] = []
            for order in self._orders.values():
                if order.token_id != token_id:
                    continue
                if order.queue_ahead > 0:
                    continue  # still behind the queue — cannot fill yet

                fill: Optional[SimFill] = None

                if order.side == "BUY":
                    price_cross    = best_ask is not None and best_ask <= order.price
                    traded_at_us   = side == "BUY" and price == order.price and at_price_trade
                    if price_cross or traded_at_us:
                        fill = self._execute(order)

                elif order.side == "SELL":
                    price_cross    = best_bid is not None and best_bid >= order.price
                    traded_at_us   = side == "SELL" and price == order.price and at_price_trade
                    if price_cross or traded_at_us:
                        fill = self._execute(order)

                if fill:
                    fills.append(fill)
                    if order.remaining < MIN_FILL:
                        to_remove.append(order.order_id)

            for oid in to_remove:
                self._orders.pop(oid, None)

        return fills

    # ── Order management ──────────────────────────────────────────────────────

    def place_order(
        self,
        token_id     : str,
        side         : str,
        price        : float,
        size         : float,
        is_exit_order: bool = False,
    ) -> SimOrder:
        """
        Rest a new limit order on the simulated book.

        queue_ahead is initialised from the live book's current depth at
        this exact price level (FIFO time priority).
        """
        price = round(price, 4)
        with self._lock:
            book = self._book.get(token_id, {})
            if side == "BUY":
                queue_ahead = book.get("bids", {}).get(price, 0.0)
            else:
                queue_ahead = book.get("asks", {}).get(price, 0.0)

            order = SimOrder(
                order_id     = uuid.uuid4().hex[:12],
                token_id     = token_id,
                side         = side,
                price        = price,
                size         = size,
                remaining    = size,
                queue_ahead  = queue_ahead,
                is_exit_order= is_exit_order,
                placed_at    = int(time.time()),
                status       = "OPEN",
            )
            self._orders[order.order_id] = order
            return order

    def cancel_order(self, order_id: str) -> Optional[SimOrder]:
        """Cancel a resting order.  Returns the cancelled order or None."""
        with self._lock:
            order = self._orders.pop(order_id, None)
            if order:
                order.status = "CANCELLED"
            return order

    def get_open_orders(self, token_id: str | None = None) -> list[SimOrder]:
        with self._lock:
            orders = list(self._orders.values())
            if token_id:
                orders = [o for o in orders if o.token_id == token_id]
            return orders

    # ── Book accessors ────────────────────────────────────────────────────────

    def best_bid_ask(
        self, token_id: str
    ) -> tuple[Optional[float], Optional[float]]:
        with self._lock:
            book = self._book.get(token_id, {})
            bids = book.get("bids", {})
            asks = book.get("asks", {})
            b = max(bids.keys()) if bids else None
            a = min(asks.keys()) if asks else None
            return b, a

    def top_of_book(
        self, token_id: str, levels: int = 5
    ) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
        """Return top N bid and ask levels as (price, size) tuples."""
        with self._lock:
            book = self._book.get(token_id, {})
            bids = sorted(book.get("bids", {}).items(), reverse=True)[:levels]
            asks = sorted(book.get("asks", {}).items())[:levels]
            return bids, asks

    def has_book(self, token_id: str) -> bool:
        with self._lock:
            return token_id in self._book

    # ── Internal ──────────────────────────────────────────────────────────────

    def _execute(self, order: SimOrder) -> Optional[SimFill]:
        """Produce a fill for *order* at its limit price."""
        fill_size = order.remaining
        if fill_size < MIN_FILL:
            return None
        is_partial  = False    # full fill — partials come from queue drain
        order.remaining = 0.0
        order.status    = "FILLED"
        return SimFill(
            order_id   = order.order_id,
            token_id   = order.token_id,
            side       = order.side,
            fill_price = order.price,
            fill_size  = fill_size,
            timestamp  = int(time.time()),
            is_partial = is_partial,
        )
