"""
pte_engine.py  —  Paper Trading Engine: Main Orchestrator
==========================================================
Ties together all five components and runs the market-making loop.

Thread model
------------
PaperTradeEngine runs in a daemon thread.
Inside that thread it owns an asyncio event loop with two concurrent tasks:

  _ws_task    — Market Data Engine
                Receives WebSocket events, feeds the Exchange Simulator,
                emits fills to the Portfolio Manager.

  _quote_task — Quote Engine + Order Manager
                Runs on a fixed QUOTE_INTERVAL heartbeat.
                Reads the order book, computes desired quotes, cancels
                stale orders, submits replacements.
                Completely independent of WS events and fills.

The two tasks share the same asyncio thread so no explicit locking is needed
between them.  The Exchange Simulator uses its own threading.RLock to allow
the Portfolio Manager (called from the WS task) to remain safe regardless.

Output
------
All state changes are announced on out_queue : Queue[EngineUpdate].
The GUI polls this queue on a tkinter after() timer and renders updates.
"""
from __future__ import annotations

import asyncio
import json
import logging
import queue
import threading
import time
from typing import Optional

import requests
import websockets

import config
from pte_models import TokenInfo, EngineUpdate, Fill, Order
from pte_exchange import ExchangeSimulator
from pte_portfolio import PortfolioManager
from pte_quote import QuoteEngine
from pte_orders import OrderManager

logger = logging.getLogger(__name__)

_GAMMA_API = "https://gamma-api.polymarket.com"
_WS_URL    = "wss://ws-subscriptions-clob.polymarket.com/ws/market"
_SLUGS     = [
    ("btc-updown-5m", "BTC_5M"),
    ("eth-updown-5m", "ETH_5M"),
]


class PaperTradeEngine(threading.Thread):
    """
    The market-making engine.

    Usage:
        engine = PaperTradeEngine()
        engine.start()           # starts the daemon thread
        msg = engine.out_queue.get()  # GUI reads update messages
        engine.stop()            # graceful shutdown
    """

    def __init__(self, initial_cash: float = config.INITIAL_CASH) -> None:
        super().__init__(daemon=True, name="PTE-Engine")
        self.out_queue     : queue.Queue[EngineUpdate] = queue.Queue()
        self._exchange     = ExchangeSimulator()
        self._portfolio    = PortfolioManager(initial_cash)
        self._quote_engine = QuoteEngine()
        self._order_mgr    = OrderManager()
        self._stop         = threading.Event()
        self._loop         : Optional[asyncio.AbstractEventLoop] = None
        self._initial_cash = initial_cash

    def stop(self) -> None:
        """Signal the engine to shut down and wake its event loop."""
        self._stop.set()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

    # ── Thread entry ──────────────────────────────────────────────────────────

    def run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._async_main())
        except Exception as exc:
            logger.exception("Engine crashed")
            self._emit("error", {"msg": str(exc)})
        finally:
            self._emit("done", {})

    # ── Top-level async loop ───────────────────────────────────────────────────

    async def _async_main(self) -> None:
        self._emit("status", {"msg": "Starting — discovering markets…"})

        while not self._stop.is_set():
            tokens, epoch = await self._discover_epoch()

            if not tokens:
                self._emit("status", {"msg": "No open markets found — retrying in 10 s…"})
                await asyncio.sleep(10)
                continue

            epoch_end = epoch + 300
            token_map = {t.token_id: t for t in tokens}

            for t in tokens:
                self._emit("token_discovered", {
                    "token_id": t.token_id,
                    "market"  : t.market,
                    "outcome" : t.outcome,
                    "label"   : t.label,
                })

            secs_left = epoch_end - int(time.time())
            self._emit("status", {
                "msg": (f"Connected — quoting {', '.join(t.label for t in tokens)}"
                        f" ({secs_left} s remaining)")
            })

            try:
                await self._run_epoch(tokens, token_map, epoch_end)
            except Exception as exc:
                logger.warning("Epoch error (%s) — reconnecting in 3 s", exc)
                await asyncio.sleep(3)
                continue

            if self._stop.is_set():
                break

            # Tidy up between epochs
            await self._close_epoch(token_map)
            self._emit("status", {"msg": "Epoch ended — awaiting next market…"})
            await asyncio.sleep(5)

    # ── Epoch lifecycle ────────────────────────────────────────────────────────

    async def _run_epoch(
        self,
        tokens    : list[TokenInfo],
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        """Run one 5-minute epoch: WS task and quote task in parallel."""
        async with websockets.connect(
            _WS_URL,
            ping_interval = 20,
            ping_timeout  = 30,
        ) as ws:
            # Subscribe to all four token streams
            await ws.send(json.dumps({
                "assets_ids": [t.token_id for t in tokens],
                "type"      : "market",
            }))
            logger.info("WS subscribed: %s", [t.label for t in tokens])

            ws_task    = asyncio.create_task(self._ws_task(ws, token_map, epoch_end))
            quote_task = asyncio.create_task(self._quote_task(tokens, token_map, epoch_end))

            done, pending = await asyncio.wait(
                [ws_task, quote_task],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            for task in done:
                if not task.cancelled() and task.exception():
                    raise task.exception()

    async def _close_epoch(self, token_map: dict[str, TokenInfo]) -> None:
        """Cancel all resting orders at epoch end."""
        for order in list(self._exchange.get_open_orders()):
            token = token_map.get(order.token_id)
            if token:
                self._exchange.cancel_order(order.order_id)
                self._emit("order_event", {
                    "action"  : "CANCELLED",
                    "order_id": order.order_id,
                    "market"  : order.market,
                    "outcome" : order.outcome,
                    "side"    : order.side,
                    "price"   : order.price,
                    "reason"  : "epoch_end",
                })

    # ── Market Data Engine (_ws_task) ─────────────────────────────────────────

    async def _ws_task(
        self,
        ws        : websockets.WebSocketClientProtocol,
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        """
        Receive WebSocket messages → update order book in ExchangeSimulator
        → process any fills → emit GUI updates.

        Runs independently of the quote task.  Never signals the quote task.
        """
        async for raw in ws:
            if self._stop.is_set():
                break
            remaining = epoch_end - int(time.time())
            if remaining <= 0:
                break
            self._emit("countdown", {"remaining": remaining, "epoch_end": epoch_end})
            self._handle_ws_message(raw, token_map)

    def _handle_ws_message(
        self, raw: str, token_map: dict[str, TokenInfo]
    ) -> None:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return

        if isinstance(payload, dict):
            payload = [payload]

        for msg in payload:
            etype    = msg.get("event_type", "")
            token_id = msg.get("asset_id", "")
            token    = token_map.get(token_id)
            if token is None:
                continue

            if etype == "book":
                # Full snapshot — diff against previous book to find fills
                fills = self._exchange.apply_snapshot(
                    token_id = token_id,
                    bids     = msg.get("bids", []),
                    asks     = msg.get("asks", []),
                )
                for fill in fills:
                    self._on_fill(fill, token_map)
                self._emit_book(token)

            elif etype == "price_change":
                # Incremental updates — may produce fills
                for change in msg.get("changes", []):
                    try:
                        side  = change["side"]
                        price = float(change["price"])
                        size  = float(change["size"])
                    except (KeyError, ValueError):
                        continue

                    fills = self._exchange.apply_delta(token_id, side, price, size)
                    for fill in fills:
                        self._on_fill(fill, token_map)

                self._emit_book(token)

    # ── Fill handler ──────────────────────────────────────────────────────────

    def _on_fill(self, fill: Fill, token_map: dict[str, TokenInfo]) -> None:
        """
        Route a confirmed fill to the Portfolio Manager, then push
        GUI updates.

        This is the ONLY place portfolio state changes.
        The quote task is not notified — it runs on its own fixed heartbeat
        and will observe the updated portfolio on the next cycle.
        """
        realized = self._portfolio.process_fill(fill)

        self._emit("fill", {
            "fill_id" : fill.fill_id,
            "order_id": fill.order_id,
            "market"  : fill.market,
            "outcome" : fill.outcome,
            "side"    : fill.side,
            "price"   : fill.price,
            "shares"  : fill.shares,
            "usdc"    : fill.usdc,
            "realized": realized,
            "ts"      : fill.timestamp,
            "partial" : fill.is_partial,
        })
        # Only remove from the GUI's open-orders table on a complete fill.
        # Partially filled orders remain resting and will appear in the next
        # open_orders_snapshot with their reduced remaining quantity.
        if not fill.is_partial:
            self._emit("order_event", {
                "action"  : "FILLED",
                "order_id": fill.order_id,
                "market"  : fill.market,
                "outcome" : fill.outcome,
                "side"    : fill.side,
                "price"   : fill.price,
            })

        mids = self._compute_mids(token_map)
        self._emit_portfolio(mids)
        self._emit_positions(token_map, mids)

        logger.info(
            "FILL [%s] %s %.4f sh @ %.4f  realized=%+.4f  cash=%.2f",
            fill.label, fill.side, fill.shares, fill.price,
            realized, self._portfolio.cash,
        )

    # ── Quote Engine + Order Manager heartbeat ────────────────────────────────

    async def _quote_task(
        self,
        tokens    : list[TokenInfo],
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        """
        Fixed-interval heartbeat loop — completely independent of WS events
        and fills.

        Each cycle:
          For every token:
            1. Ask the Quote Engine for the desired bid/ask.
            2. Ask the Order Manager to cancel stale orders and place fresh ones.
          Emit updated state to the GUI.
          Sleep QUOTE_INTERVAL seconds.
          Repeat until the epoch ends.

        At 0.5 s per cycle this produces ~600 heartbeats per 5-minute epoch.
        """
        # Wait until at least one book has arrived, then start quoting.
        # Individual tokens that haven't received a snapshot yet are skipped
        # inside _refresh_quotes_for (get_book returns None → early return).
        deadline = time.time() + config.WS_TIMEOUT
        while time.time() < deadline:
            if any(self._exchange.has_book(t.token_id) for t in tokens):
                break
            await asyncio.sleep(0.1)
        else:
            logger.warning("Book snapshot timeout — starting quote loop anyway")

        self._emit("status", {"msg": "Quote loop active — maintaining passive orders"})
        cycle = 0

        while not self._stop.is_set() and int(time.time()) < epoch_end:
            for token in tokens:
                self._refresh_quotes_for(token)

            mids = self._compute_mids(token_map)
            self._emit_portfolio(mids)
            self._emit_positions(token_map, mids)
            self._emit_open_orders_snapshot()

            cycle += 1
            if cycle % 20 == 0:
                logger.debug("Quote cycle %d — %d orders resting",
                             cycle, len(self._exchange.get_open_orders()))

            await asyncio.sleep(config.QUOTE_INTERVAL)

    def _refresh_quotes_for(self, token: TokenInfo) -> None:
        """
        One full Quote Engine → Order Manager cycle for a single token.
        """
        book = self._exchange.get_book(token.token_id)
        if book is None:
            return

        desired = self._quote_engine.compute(token, book)
        if desired is None:
            return

        cancelled, placed = self._order_mgr.sync(
            desired, token, self._exchange, self._portfolio
        )

        for order in cancelled:
            self._emit("order_event", {
                "action"  : "CANCELLED",
                "order_id": order.order_id,
                "market"  : order.market,
                "outcome" : order.outcome,
                "side"    : order.side,
                "price"   : order.price,
            })
            logger.debug("CANCEL %s %s @ %.4f", order.label, order.side, order.price)

        for order in placed:
            self._emit("order_event", {
                "action"    : "PLACED",
                "order_id"  : order.order_id,
                "token_id"  : order.token_id,
                "market"    : order.market,
                "outcome"   : order.outcome,
                "side"      : order.side,
                "price"     : order.price,
                "shares"    : order.size,
                "queue"     : order.queue_ahead,
                "placed_at" : order.placed_at,
            })
            logger.debug("PLACE %s %s @ %.4f  queue=%.1f",
                         order.label, order.side, order.price, order.queue_ahead)

    # ── Market discovery ──────────────────────────────────────────────────────

    async def _discover_epoch(self) -> tuple[list[TokenInfo], int]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._discover_sync)

    def _discover_sync(self) -> tuple[list[TokenInfo], int]:
        session = requests.Session()
        session.headers["User-Agent"] = "Polymarket-PTE/2.0"
        now   = int(time.time())
        epoch = (now // 300) * 300

        for ep in (epoch, epoch - 300, epoch + 300):
            tokens: list[TokenInfo] = []
            for slug, market in _SLUGS:
                try:
                    resp = session.get(
                        f"{_GAMMA_API}/events?slug={slug}-{ep}",
                        timeout=8,
                    )
                    data = resp.json()
                    if not data:
                        continue
                    mdata     = data[0]["markets"][0]
                    token_ids = json.loads(mdata["clobTokenIds"])
                    tokens.append(TokenInfo(token_ids[0], market, "YES"))
                    if len(token_ids) > 1:
                        tokens.append(TokenInfo(token_ids[1], market, "NO"))
                except Exception as exc:
                    logger.debug("Discover %s-%d: %s", slug, ep, exc)
                time.sleep(0.15)

            if len(tokens) >= 2:
                return tokens, ep

        return [], 0

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _compute_mids(self, token_map: dict) -> dict[str, float]:
        mids: dict[str, float] = {}
        for tid in token_map:
            book = self._exchange.get_book(tid)
            if book:
                m = book.mid()
                if m is not None:
                    mids[tid] = m
        return mids

    def _emit(self, kind: str, data: dict) -> None:
        self.out_queue.put(EngineUpdate(kind, data))

    def _emit_book(self, token: TokenInfo) -> None:
        book = self._exchange.get_book(token.token_id)
        if not book:
            return
        self._emit("book", {
            "token_id" : token.token_id,
            "market"   : token.market,
            "outcome"  : token.outcome,
            "label"    : token.label,
            "best_bid" : book.best_bid(),
            "best_ask" : book.best_ask(),
            "mid"      : book.mid(),
            "spread"   : book.spread(),
            "bids"     : book.top_bids(5),
            "asks"     : book.top_asks(5),
        })

    def _emit_portfolio(self, mids: dict[str, float]) -> None:
        equity     = self._portfolio.total_equity(mids)
        unrealized = self._portfolio.unrealized_pnl(mids)
        inv_val    = self._portfolio.inventory_value(mids)
        n_orders   = len(self._exchange.get_open_orders())
        self._emit("portfolio", {
            "cash"        : self._portfolio.cash,
            "equity"      : equity,
            "realized"    : self._portfolio.realized_pnl,
            "unrealized"  : unrealized,
            "inv_value"   : inv_val,
            "open_orders" : n_orders,
        })

    def _emit_positions(
        self,
        token_map : dict,
        mids      : dict[str, float],
    ) -> None:
        for pos in self._portfolio.all_positions():
            mid = mids.get(pos.token_id)
            self._emit("position", {
                "token_id"    : pos.token_id,
                "market"      : pos.market,
                "outcome"     : pos.outcome,
                "label"       : pos.label,
                "shares"      : pos.shares,
                "avg_cost"    : pos.avg_cost,
                "market_value": pos.market_value(mid),
                "unrealized"  : pos.unrealized_pnl(mid),
                "mid"         : mid,
            })

    def _emit_open_orders_snapshot(self) -> None:
        orders = self._exchange.get_open_orders()
        self._emit("open_orders_snapshot", {
            "orders": [
                {
                    "order_id"  : o.order_id,
                    "market"    : o.market,
                    "outcome"   : o.outcome,
                    "side"      : o.side,
                    "price"     : o.price,
                    "shares"    : o.remaining,
                    "queue"     : o.queue_ahead,
                    "status"    : o.status,
                    "placed_at" : o.placed_at,
                }
                for o in orders
            ]
        })
