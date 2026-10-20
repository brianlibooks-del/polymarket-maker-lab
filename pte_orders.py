"""
pte_orders.py  —  Paper Trading Engine: Order Manager
======================================================
Synchronises resting orders with the Quote Engine's desired ladder.

Algorithm (per token, per heartbeat)
--------------------------------------
For each desired level (bid or ask):
  1. Find any resting order at that level's side.
  2. Cancel it if its price drifted > REQUOTE_THRESHOLD from desired.
  3. Place a fresh order if no order is resting at that level.

ASK orders are placed unconditionally — in binary prediction markets,
quoting the ask is equivalent to offering the complementary token,
so inventory is not required to place the ask side.

BID orders are placed when available cash covers the cost.
"""
from __future__ import annotations

import config
from pte_quote import DesiredQuote, LevelQuote
from pte_models import Order, TokenInfo
from pte_exchange import ExchangeSimulator
from pte_portfolio import PortfolioManager


class OrderManager:
    """Synchronises resting orders with the Quote Engine's desired ladder."""

    def sync(
        self,
        desired   : DesiredQuote,
        token     : TokenInfo,
        exchange  : ExchangeSimulator,
        portfolio : PortfolioManager,
    ) -> tuple[list[Order], list[Order]]:
        """
        Bring all resting orders for *token* in line with *desired*.
        Returns (cancelled_orders, placed_orders).
        """
        cancelled : list[Order] = []
        placed    : list[Order] = []

        open_orders  = exchange.get_open_orders(token.token_id)
        resting_buys = {o.price: o for o in open_orders if o.side == "BUY"}
        resting_sells = {o.price: o for o in open_orders if o.side == "SELL"}

        # ── BID ladder ────────────────────────────────────────────────────────
        avail_cash = portfolio.available_cash(exchange.reserved_cash())

        for level in desired.bids:
            # Cancel any existing buy whose price drifted from this level
            stale = _find_stale(resting_buys, level.price)
            for o in stale:
                c = exchange.cancel_order(o.order_id)
                if c:
                    cancelled.append(c)
                    resting_buys.pop(o.price, None)
                    avail_cash += c.remaining * c.price  # cash freed

            # Place if no order is already resting at this level's price
            if not _has_order_near(resting_buys, level.price):
                cost = level.shares * level.price
                if avail_cash >= cost:
                    order = exchange.place_order(
                        token_id = token.token_id,
                        market   = token.market,
                        outcome  = token.outcome,
                        side     = "BUY",
                        price    = level.price,
                        shares   = level.shares,
                    )
                    placed.append(order)
                    resting_buys[order.price] = order
                    avail_cash -= cost

        # ── ASK ladder ────────────────────────────────────────────────────────
        # ASK orders placed unconditionally (no inventory check).
        # In binary markets, quoting an ask is equivalent to offering
        # to buy the complementary token — not a naked short.
        for level in desired.asks:
            stale = _find_stale(resting_sells, level.price)
            for o in stale:
                c = exchange.cancel_order(o.order_id)
                if c:
                    cancelled.append(c)
                    resting_sells.pop(o.price, None)

            if not _has_order_near(resting_sells, level.price):
                order = exchange.place_order(
                    token_id = token.token_id,
                    market   = token.market,
                    outcome  = token.outcome,
                    side     = "SELL",
                    price    = level.price,
                    shares   = level.shares,
                )
                placed.append(order)
                resting_sells[order.price] = order

        return cancelled, placed


# ── Helpers ───────────────────────────────────────────────────────────────────

def _find_stale(
    resting : dict[float, Order],
    target  : float,
) -> list[Order]:
    """Return orders whose price drifted more than REQUOTE_THRESHOLD from target."""
    return [
        o for o in resting.values()
        if abs(o.price - target) > config.REQUOTE_THRESHOLD
    ]


def _has_order_near(resting: dict[float, Order], target: float) -> bool:
    """True if an order already rests within REQUOTE_THRESHOLD of target."""
    return any(
        abs(o.price - target) <= config.REQUOTE_THRESHOLD
        for o in resting.values()
    )
