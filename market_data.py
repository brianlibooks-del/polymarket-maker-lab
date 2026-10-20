"""
market_data.py
==============
Responsible for:
  - Connecting to the Polymarket WebSocket.
  - Maintaining a live, in-memory order book for every token we care about.
  - Exposing best bid / best ask to the rest of the bot.

Nothing in this file places orders or makes trading decisions.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Optional

import websockets

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class PriceLevel:
    """One row in an order book (price + total size at that price)."""
    price: float
    size: float


@dataclass
class OrderBook:
    """
    A simple sorted order book for a single token (e.g. YES or NO).

    bids – sorted descending  (best bid first)
    asks – sorted ascending   (best ask first)
    """
    token_id: str
    bids: list[PriceLevel] = field(default_factory=list)
    asks: list[PriceLevel] = field(default_factory=list)

    # ------------------------------------------------------------------ #
    # Accessors                                                            #
    # ------------------------------------------------------------------ #

    def best_bid(self) -> Optional[float]:
        """Return the highest bid price, or None if the book is empty."""
        return self.bids[0].price if self.bids else None

    def best_ask(self) -> Optional[float]:
        """Return the lowest ask price, or None if the book is empty."""
        return self.asks[0].price if self.asks else None

    # ------------------------------------------------------------------ #
    # Mutators (called when WebSocket messages arrive)                     #
    # ------------------------------------------------------------------ #

    def apply_snapshot(self, bids: list[dict], asks: list[dict]) -> None:
        """
        Replace the entire book with the snapshot delivered on subscribe.
        Each element is a dict like {"price": "0.52", "size": "120"}.
        """
        self.bids = _parse_levels(bids, ascending=False)
        self.asks = _parse_levels(asks, ascending=True)

    def apply_delta(self, side: str, price: float, size: float) -> None:
        """
        Apply a single incremental update.

        side  – "BUY" (bid) or "SELL" (ask)
        price – price level being updated
        size  – new total size at that level (0 means remove the level)
        """
        if side == "BUY":
            _update_side(self.bids, price, size, ascending=False)
        else:
            _update_side(self.asks, price, size, ascending=True)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _parse_levels(raw: list[dict], ascending: bool) -> list[PriceLevel]:
    """Convert raw dicts to PriceLevels and sort them."""
    levels = [
        PriceLevel(price=float(d["price"]), size=float(d["size"]))
        for d in raw
        if float(d["size"]) > 0          # ignore zero-size levels
    ]
    levels.sort(key=lambda lvl: lvl.price, reverse=not ascending)
    return levels


def _update_side(
    levels: list[PriceLevel],
    price: float,
    size: float,
    ascending: bool,
) -> None:
    """
    Insert, update, or remove a single price level in-place.
    Keeps the list sorted after every mutation.
    """
    # Find existing level at this price (if any).
    for i, lvl in enumerate(levels):
        if lvl.price == price:
            if size == 0:
                del levels[i]           # level gone – remove it
            else:
                lvl.size = size         # level updated – replace size
            return

    # New price level – only add if it has actual size.
    if size > 0:
        levels.append(PriceLevel(price=price, size=size))
        levels.sort(key=lambda lvl: lvl.price, reverse=not ascending)


# ---------------------------------------------------------------------------
# MarketData – the main class used by the rest of the bot
# ---------------------------------------------------------------------------

class MarketData:
    """
    Maintains live order books for all token IDs we subscribe to.

    Usage
    -----
        md = MarketData(token_ids=["0xABC...", "0xDEF..."])
        asyncio.create_task(md.run())          # start background listener
        await md.wait_for_snapshot()           # block until first data
        bid = md.get_book("0xABC...").best_bid()
    """

    def __init__(self, token_ids: list[str]) -> None:
        # Map token_id → OrderBook
        self._books: dict[str, OrderBook] = {
            tid: OrderBook(token_id=tid) for tid in token_ids
        }
        # Set once we have received the first full snapshot for every token.
        self._ready = asyncio.Event()
        # Track which tokens have received their initial snapshot.
        self._snapshotted: set[str] = set()

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def get_book(self, token_id: str) -> OrderBook:
        """Return the live OrderBook for a given token ID."""
        return self._books[token_id]

    async def wait_for_snapshot(self, timeout: float = config.WS_TIMEOUT) -> None:
        """
        Block until we have received an initial snapshot for every token.
        Raises TimeoutError if data doesn't arrive within `timeout` seconds.
        """
        await asyncio.wait_for(self._ready.wait(), timeout=timeout)

    async def run(self) -> None:
        """
        Connect to the Polymarket WebSocket, subscribe to order book updates,
        and process messages forever.  Reconnects automatically on disconnect.
        """
        while True:
            try:
                await self._connect_and_listen()
            except Exception as exc:
                logger.warning("WebSocket error – reconnecting in 3s: %s", exc)
                await asyncio.sleep(3)

    # ------------------------------------------------------------------ #
    # Internal WebSocket logic                                             #
    # ------------------------------------------------------------------ #

    async def _connect_and_listen(self) -> None:
        """Open the WebSocket, send subscriptions, receive messages."""
        logger.info("Connecting to WebSocket: %s", config.WS_URL)

        async with websockets.connect(config.WS_URL) as ws:
            # Subscribe to the order book channel for every token.
            await self._subscribe(ws)

            async for raw in ws:
                self._handle_message(raw)

    async def _subscribe(self, ws) -> None:
        """
        Send a single subscription message for all tokens at once.
        Polymarket CLOB WebSocket expects:
          {"assets_ids": ["<token_id>", ...], "type": "market"}
        """
        msg = json.dumps({
            "assets_ids": list(self._books.keys()),
            "type": "market",
        })
        await ws.send(msg)
        logger.info("Subscribed to order books for %d tokens", len(self._books))

    def _handle_message(self, raw: str) -> None:
        """
        Dispatch incoming WebSocket messages.

        The CLOB WebSocket delivers messages as JSON arrays; each element
        is one event with keys: event_type, asset_id, bids, asks, changes…
        """
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            logger.debug("Non-JSON message ignored: %s", raw)
            return

        # Normalise: messages always arrive as a list of event dicts.
        if isinstance(payload, dict):
            payload = [payload]

        for msg in payload:
            event_type = msg.get("event_type", "")
            token_id = msg.get("asset_id", "")

            if token_id not in self._books:
                continue

            book = self._books[token_id]

            if event_type == "book":
                book.apply_snapshot(
                    bids=msg.get("bids", []),
                    asks=msg.get("asks", []),
                )
                self._snapshotted.add(token_id)
                logger.info(
                    "Snapshot received for %s…%s | best_bid=%.4f best_ask=%.4f",
                    token_id[:8], token_id[-6:],
                    book.best_bid() or 0,
                    book.best_ask() or 0,
                )
                if self._snapshotted >= set(self._books):
                    self._ready.set()

            elif event_type == "price_change":
                for change in msg.get("changes", []):
                    book.apply_delta(
                        side=change["side"],
                        price=float(change["price"]),
                        size=float(change["size"]),
                    )
