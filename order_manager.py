"""
order_manager.py
================
Responsible for:
  - Placing limit orders via the py-clob-client.
  - Cancelling orders.
  - Tracking every active (open) order.
  - Detecting fills by polling the REST API.

This file does NOT decide what price to quote – that is main.py's job.
"""

import logging
from dataclasses import dataclass
from typing import Optional

from py_clob_client_v2 import ClobClient, OrderArgs
from py_clob_client_v2.clob_types import OrderType

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class TrackedOrder:
    """
    Everything we need to remember about one of our live orders.

    order_id   – the CLOB's unique ID for this order
    token_id   – which token (YES or NO)
    side       – "BUY" or "SELL"
    price      – limit price we submitted
    size       – USDC size of the order
    is_fill_sell – True when this order is the profit-taking sell
                   placed after a buy fill.
    """
    order_id: str
    token_id: str
    side: str          # "BUY" or "SELL"
    price: float
    size: float
    is_fill_sell: bool = False


# ---------------------------------------------------------------------------
# OrderManager
# ---------------------------------------------------------------------------

class OrderManager:
    """
    Thin wrapper around py-clob-client that keeps track of our orders.

    All state is kept in `self._active: dict[str, TrackedOrder]`
    keyed on order_id.
    """

    def __init__(self) -> None:
        config.require_live_credentials()
        # Build the CLOB client once; it is reused for every API call.
        self._client = ClobClient(
            host=config.CLOB_HOST,
            key=config.PRIVATE_KEY,
            chain_id=137,
            signature_type=1,
            funder=config.POLY_MARKET_ADDRESS,
        )
        self._client.set_api_creds(self._client.create_or_derive_api_key())

        # All orders we have placed that are still open.
        # key: order_id, value: TrackedOrder
        self._active: dict[str, TrackedOrder] = {}

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def place_limit_order(
        self,
        token_id: str,
        side: str,
        price: float,
        size: float,
        is_fill_sell: bool = False,
    ) -> Optional[str]:
        """
        Submit a GTC (Good-Till-Cancelled) limit order.

        Returns the order_id string on success, or None on failure.

        Parameters
        ----------
        token_id     – CLOB asset ID (YES or NO token)
        side         – "BUY" or "SELL"
        price        – limit price (0–1, e.g. 0.52)
        size         – USDC amount
        is_fill_sell – flag this as a post-fill profit-taking order
        """
        # Round to 4 decimal places – CLOB rejects excessive precision.
        price = round(price, 4)
        size = round(size, 2)

        logger.info(
            "Placing %s %s | token=%s price=%.4f size=%.2f",
            side, "fill-sell" if is_fill_sell else "quote", token_id, price, size,
        )

        try:
            # Build the order arguments expected by py-clob-client.
            order_args = OrderArgs(
                token_id=token_id,
                price=price,
                size=size,
                side=side,          # "BUY" | "SELL"
                fee_rate_bps=0,     # Polymarket CLOB typically has 0 maker fee
            )

            # create_and_post_order signs and submits in one call.
            resp = self._client.create_and_post_order(order_args)

            order_id: str = resp["orderID"]

            # Remember this order.
            self._active[order_id] = TrackedOrder(
                order_id=order_id,
                token_id=token_id,
                side=side,
                price=price,
                size=size,
                is_fill_sell=is_fill_sell,
            )

            logger.info("Order accepted | order_id=%s", order_id)
            return order_id

        except Exception as exc:
            logger.error("Failed to place order: %s", exc)
            return None

    def cancel_order(self, order_id: str) -> bool:
        """
        Cancel a single open order by its ID.

        Returns True if cancelled successfully, False otherwise.
        """
        if order_id not in self._active:
            logger.warning("cancel_order: unknown order_id %s", order_id)
            return False

        logger.info("Cancelling order %s", order_id)
        try:
            self._client.cancel(order_id)
            del self._active[order_id]
            logger.info("Order cancelled | order_id=%s", order_id)
            return True
        except Exception as exc:
            logger.error("Failed to cancel order %s: %s", order_id, exc)
            return False

    def cancel_all(self) -> None:
        """Cancel every open order we are tracking."""
        for order_id in list(self._active):
            self.cancel_order(order_id)

    def get_active_orders(self) -> list[TrackedOrder]:
        """Return a snapshot of all currently tracked open orders."""
        return list(self._active.values())

    def check_for_fills(self) -> list[TrackedOrder]:
        """
        Poll the CLOB REST API for each tracked order and return a list of
        orders that have been fully filled.

        Also removes filled orders from `_active`.

        The CLOB `get_order` endpoint returns a status field:
          "LIVE"   – still open
          "MATCHED"– fully filled
          "CANCELLED" – cancelled externally
        """
        filled: list[TrackedOrder] = []

        for order_id, tracked in list(self._active.items()):
            try:
                resp = self._client.get_order(order_id)
                status: str = resp.get("status", "LIVE")

                if status == "MATCHED":
                    logger.info(
                        "Fill detected! order_id=%s side=%s price=%.4f",
                        order_id, tracked.side, tracked.price,
                    )
                    filled.append(tracked)
                    del self._active[order_id]

                elif status == "CANCELLED":
                    # Order was cancelled externally (e.g. market expired).
                    logger.info("Order externally cancelled: %s", order_id)
                    del self._active[order_id]

            except Exception as exc:
                logger.error("Error fetching order status %s: %s", order_id, exc)

        return filled

    # ------------------------------------------------------------------ #
    # Helpers used by main.py                                              #
    # ------------------------------------------------------------------ #

    def find_quote_order(self, token_id: str, side: str) -> Optional[TrackedOrder]:
        """
        Find the current non-fill-sell quote order for a given token + side.
        Returns None if no such order exists.
        """
        for order in self._active.values():
            if (
                order.token_id == token_id
                and order.side == side
                and not order.is_fill_sell
            ):
                return order
        return None

    def total_buy_exposure(self) -> float:
        """
        Sum of USDC committed across all open BUY orders (quotes + fills).
        Used to enforce MAX_POSITION.
        """
        return sum(o.size for o in self._active.values() if o.side == "BUY")
