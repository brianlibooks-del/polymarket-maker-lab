"""
paper_trader.py
===============
Continuous market-making paper trade engine for Polymarket YES/NO tokens.

Architecture — four independent components
------------------------------------------
  PortfolioManager
      The ONLY component that modifies cash, inventory, or P&L.
      All updates are triggered exclusively by fill events.
      Order placement and cancellation never touch portfolio values.

  ExchangeSim  (exchange_sim.py)
      Maintains resting limit orders and the mirrored live order book.
      Produces SimFill events when prices cross resting orders.
      Never calculates strategy or touches portfolio state.

  Market Data Engine  (_ws_loop)
      Receives WebSocket price_change / book events.
      Feeds them into ExchangeSim (book updates → fill detection).
      Emits book snapshots to the GUI.

  Quote Engine  (_quote_loop / _refresh_token_quotes)
      Runs continuously while the market is open.
      For each of the four tokens independently:
        - Reads the live order book from ExchangeSim.
        - Calculates fair value and desired BID / ASK prices.
        - Cancels stale resting orders.
        - Submits fresh passive limit orders.
      Never modifies cash or inventory — only submits/cancels orders.

Quote loop timing
-----------------
  The quote loop runs on a fixed QUOTE_INTERVAL heartbeat (default 500 ms),
  completely independent of WebSocket messages and fill events.

  During a 5-minute epoch this produces ~600 heartbeat cycles.  Fills are
  asynchronous events that only update portfolio state; they never trigger
  or delay a quote refresh.

Resting orders under normal operation
--------------------------------------
  BTC-YES BID  |  BTC-YES ASK
  BTC-NO  BID  |  BTC-NO  ASK
  ETH-YES BID  |  ETH-YES ASK
  ETH-NO  BID  |  ETH-NO  ASK

  Eight orders in total.  An ASK is omitted only when inventory of that
  token is insufficient to cover the order size.

Inventory model
---------------
  Polymarket tokens are non-negative quantities.
  YES shares >= 0, NO shares >= 0.
  There are no short positions.
  Unrealized P&L = shares × (mid − avg_cost)
  Realized P&L accumulates only on SELL fills.
"""

from __future__ import annotations

import asyncio
import json
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import requests
import websockets

import config
from exchange_sim import ExchangeSim, SimOrder, SimFill
from performance import TradeRecord, compute_metrics

logger = logging.getLogger(__name__)

GAMMA_API = "https://gamma-api.polymarket.com"
WS_URL    = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

_SLUGS = [
    ("btc-updown-5m", "BTC_5M"),
    ("eth-updown-5m", "ETH_5M"),
]


# ─── Data types ───────────────────────────────────────────────────────────────

@dataclass
class TokenInfo:
    token_id : str
    market   : str    # "BTC_5M" | "ETH_5M"
    outcome  : str    # "YES"    | "NO"

    @property
    def label(self) -> str:
        return f"{self.market}-{self.outcome}"


@dataclass
class PaperUpdate:
    kind : str
    data : dict = field(default_factory=dict)


# ─── Position ─────────────────────────────────────────────────────────────────

@dataclass
class Position:
    """
    Inventory of one Polymarket outcome token.

    shares is always >= 0.  The bot owns shares of YES or NO tokens.
    There are no short positions; we never sell shares we do not own.
    """
    token_id : str
    market   : str
    outcome  : str
    shares   : float = 0.0   # non-negative quantity of this outcome token
    avg_cost : float = 0.0   # USDC per share (weighted average cost basis)

    def on_buy(self, shares: float, price: float) -> None:
        """BUY fill: add shares and update weighted average cost."""
        total         = self.shares * self.avg_cost + shares * price
        self.shares  += shares
        self.avg_cost = total / self.shares if self.shares > 0 else 0.0

    def on_sell(self, shares: float, price: float) -> float:
        """SELL fill: remove shares and return realized P&L."""
        sold          = min(shares, self.shares)   # clamp to owned shares
        realized      = sold * (price - self.avg_cost)
        self.shares  -= sold
        if self.shares < 1e-9:
            self.shares   = 0.0
            self.avg_cost = 0.0
        return realized

    def unrealized_pnl(self, mid: Optional[float]) -> float:
        if mid is None or self.shares < 1e-9:
            return 0.0
        return self.shares * (mid - self.avg_cost)

    def market_value(self, mid: Optional[float]) -> float:
        return self.shares * mid if mid is not None else 0.0


# ─── Portfolio Manager ────────────────────────────────────────────────────────

class PortfolioManager:
    """
    The sole keeper of financial state.

    process_fill() is the only entry point that changes cash, inventory,
    average cost, or realized P&L.  Every other component is read-only
    with respect to portfolio values.
    """

    def __init__(self, initial_cash: float) -> None:
        self.cash         : float              = initial_cash
        self.realized_pnl : float              = 0.0
        self.trades       : list[TradeRecord]  = []
        self._positions   : dict[str, Position] = {}

    def position(self, token: TokenInfo) -> Position:
        if token.token_id not in self._positions:
            self._positions[token.token_id] = Position(
                token_id=token.token_id,
                market=token.market,
                outcome=token.outcome,
            )
        return self._positions[token.token_id]

    def process_fill(self, fill: SimFill, token: TokenInfo) -> dict:
        """
        Apply a confirmed fill event.

        This is the ONLY method that modifies cash, inventory, or P&L.
        Returns a summary dict for GUI emission.
        """
        pos           = self.position(token)
        shares_traded = fill.fill_size / fill.fill_price
        realized      = 0.0

        if fill.side == "BUY":
            self.cash -= fill.fill_size       # pay for shares
            pos.on_buy(shares_traded, fill.fill_price)

        else:  # SELL
            realized = pos.on_sell(shares_traded, fill.fill_price)
            self.cash         += fill.fill_size
            self.realized_pnl += realized

        self.trades.append(TradeRecord(
            timestamp  = fill.timestamp,
            side       = fill.side,
            token_id   = fill.token_id,
            label      = token.label,
            price      = fill.fill_price,
            size       = fill.fill_size,
            pnl        = realized,
            balance    = self.cash,
            is_partial = fill.is_partial,
        ))

        return {
            "side"    : fill.side,
            "shares"  : shares_traded,
            "realized": realized,
        }

    def inventory_value(self, mids: dict[str, float]) -> float:
        return sum(
            p.market_value(mids.get(p.token_id))
            for p in self._positions.values()
        )

    def unrealized_pnl(self, mids: dict[str, float]) -> float:
        return sum(
            p.unrealized_pnl(mids.get(p.token_id))
            for p in self._positions.values()
        )

    def total_equity(self, mids: dict[str, float]) -> float:
        return self.cash + self.inventory_value(mids)

    def all_positions(self) -> list[Position]:
        return list(self._positions.values())

    def available_cash(self, exchange: ExchangeSim) -> float:
        """Cash not already committed to open BUY orders."""
        reserved = sum(
            o.remaining
            for o in exchange.get_open_orders()
            if o.side == "BUY"
        )
        return self.cash - reserved


# ─── Price helpers ────────────────────────────────────────────────────────────

def _bid_price(fair: float) -> float:
    return round(max(0.01, min(0.98, fair - config.QUOTE_OFFSET)), 4)


def _ask_price(fair: float) -> float:
    return round(max(0.02, min(0.99, fair + config.QUOTE_OFFSET)), 4)


# ─── Engine ───────────────────────────────────────────────────────────────────

class PaperTradeEngine(threading.Thread):
    """
    Runs the market-making strategy for all YES/NO tokens in the current epoch.

    Two concurrent async tasks share one asyncio event loop:
      _ws_loop    — receives WebSocket messages, updates the book, detects fills
      _quote_loop — continuously refreshes passive BID/ASK quotes for all tokens

    The quote loop wakes up after every processed WS message AND on a periodic
    timer, so quotes are always fresh with respect to the current market.
    """

    def __init__(self, initial_balance: float = 500.0) -> None:
        super().__init__(daemon=True, name="PaperTradeEngine")
        self.initial_balance = initial_balance
        self.out_queue       : queue.Queue = queue.Queue()

        self._exchange    = ExchangeSim()
        self._portfolio   = PortfolioManager(initial_cash=initial_balance)
        self._stop_event  = threading.Event()
        self._loop        : Optional[asyncio.AbstractEventLoop] = None

    def stop(self) -> None:
        self._stop_event.set()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

    # ── Thread entry ──────────────────────────────────────────────────────────

    def run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._async_main())
        except Exception as exc:
            logger.exception("PaperTradeEngine crashed")
            self._emit("error", {"msg": str(exc)})
        finally:
            metrics = compute_metrics(self._portfolio.trades, self.initial_balance)
            self._emit("done", {"metrics": metrics, "trades": list(self._portfolio.trades)})

    # ── Epoch lifecycle ───────────────────────────────────────────────────────

    async def _async_main(self) -> None:
        self._emit("status", {"msg": "Discovering current markets…"})

        while not self._stop_event.is_set():
            tokens, epoch = await self._discover_epoch()
            if not tokens:
                self._emit("status", {"msg": "No open market found — retrying in 10 s…"})
                await asyncio.sleep(10)
                continue

            epoch_end = epoch + 300
            token_map = {t.token_id: t for t in tokens}

            self._emit("status", {
                "msg": (f"Epoch {epoch} — quoting "
                        f"{', '.join(t.label for t in tokens)}"),
            })
            for t in tokens:
                self._emit("token_info", {
                    "token_id": t.token_id,
                    "market"  : t.market,
                    "outcome" : t.outcome,
                    "label"   : t.label,
                })

            try:
                await self._run_epoch(tokens, token_map, epoch_end)
            except Exception as exc:
                logger.warning("Epoch error: %s — reconnecting in 3 s", exc)
                await asyncio.sleep(3)
                continue

            if self._stop_event.is_set():
                break

            await self._settle_epoch(token_map, epoch_end)
            await asyncio.sleep(3)

    async def _run_epoch(
        self,
        tokens    : list[TokenInfo],
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        async with websockets.connect(WS_URL, ping_interval=20, ping_timeout=30) as ws:
            await ws.send(json.dumps({
                "assets_ids": [t.token_id for t in tokens],
                "type"      : "market",
            }))
            logger.info("WS subscribed to %d tokens", len(tokens))

            ws_task    = asyncio.create_task(self._ws_loop(ws, token_map, epoch_end))
            quote_task = asyncio.create_task(self._quote_loop(tokens, token_map, epoch_end))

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
            # Re-raise any exception from completed tasks
            for task in done:
                if not task.cancelled() and task.exception():
                    raise task.exception()

    # ── Market Data Engine (_ws_loop) ─────────────────────────────────────────

    async def _ws_loop(
        self,
        ws        : websockets.WebSocketClientProtocol,
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        """
        Receive WebSocket messages, update the local order book in ExchangeSim,
        and detect fills.  Runs concurrently with the quote loop; never signals
        or triggers the quote loop — they are completely independent.
        """
        async for raw in ws:
            if self._stop_event.is_set():
                break
            remaining = epoch_end - int(time.time())
            self._emit("countdown", {"remaining": remaining, "epoch_end": epoch_end})
            if remaining <= 0:
                break

            self._process_ws_message(raw, token_map)

    def _process_ws_message(self, raw: str, token_map: dict[str, TokenInfo]) -> None:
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
                self._exchange.apply_snapshot(
                    token_id=token_id,
                    bids=msg.get("bids", []),
                    asks=msg.get("asks", []),
                )
                self._emit_book(token)

            elif etype == "price_change":
                for change in msg.get("changes", []):
                    fills = self._exchange.apply_delta(
                        token_id=token_id,
                        side=change["side"],
                        price=float(change["price"]),
                        size=float(change["size"]),
                    )
                    for fill in fills:
                        self._on_fill(fill, token, token_map)
                self._emit_book(token)

    # ── Fill processing ───────────────────────────────────────────────────────

    def _on_fill(
        self,
        fill      : SimFill,
        token     : TokenInfo,
        token_map : dict[str, TokenInfo],
    ) -> None:
        """
        Route a confirmed fill event to the PortfolioManager, then emit
        updated state to the GUI.

        This is the only place _portfolio.process_fill() is called.
        The quote loop is not notified — it runs on its own fixed heartbeat.
        """
        # Notify GUI: remove this order from the open-orders table
        self._emit("order", {
            "action"  : "FILLED",
            "order_id": fill.order_id,
            "token_id": fill.token_id,
            "label"   : token.label,
            "market"  : token.market,
            "outcome" : token.outcome,
            "side"    : fill.side,
            "price"   : fill.fill_price,
            "size"    : fill.fill_size,
            "queue"   : 0,
        })

        # ── Portfolio update (the only place financial state changes) ──────
        result = self._portfolio.process_fill(fill, token)
        # ──────────────────────────────────────────────────────────────────

        mids = self._compute_mids(token_map)

        logger.info(
            "[%s] %s fill %.4f sh @ %.4f  realized=%+.4f  "
            "cash=%.2f  shares=%.4f",
            token.label, fill.side,
            result["shares"], fill.fill_price, result["realized"],
            self._portfolio.cash,
            self._portfolio.position(token).shares,
        )

        self._emit("fill", {
            "side"    : fill.side,
            "label"   : token.label,
            "market"  : token.market,
            "outcome" : token.outcome,
            "price"   : fill.fill_price,
            "shares"  : result["shares"],
            "usdc"    : fill.fill_size,
            "pnl"     : result["realized"],
            "ts"      : fill.timestamp,
            "partial" : fill.is_partial,
        })

        self._emit_positions(token_map, mids)
        self._emit_account(mids)

    # ── Quote Engine (_quote_loop) ────────────────────────────────────────────

    async def _quote_loop(
        self,
        tokens    : list[TokenInfo],
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        """
        Continuously refresh passive BID and ASK quotes for all tokens.

        Runs on a fixed QUOTE_INTERVAL heartbeat.  Completely independent of
        WebSocket messages and fill events — those are asynchronous and only
        update the book / portfolio state that the next heartbeat will read.
        """
        # Wait until we have initial book snapshots for all tokens
        deadline = time.time() + config.WS_TIMEOUT
        while time.time() < deadline:
            if all(self._exchange.has_book(t.token_id) for t in tokens):
                break
            await asyncio.sleep(0.1)
        else:
            logger.warning("Book snapshot timeout — starting quote loop anyway")

        self._emit("status", {"msg": "Quote loop active — maintaining 8 passive orders"})

        while not self._stop_event.is_set() and int(time.time()) < epoch_end:
            for token in tokens:
                self._refresh_token_quotes(token)

            mids = self._compute_mids(token_map)
            self._emit_account(mids)
            self._emit_positions(token_map, mids)

            await asyncio.sleep(config.QUOTE_INTERVAL)

    def _refresh_token_quotes(self, token: TokenInfo) -> None:
        """
        Refresh both the passive BID and passive ASK for one outcome token.

        For each side:
          1. Compute the desired price from the current live mid.
          2. Cancel any resting order that has drifted past REQUOTE_THRESHOLD.
          3. Place a new order at the desired price if none is resting.

        The ASK is only placed when there are enough shares to cover it.
        """
        bid, ask = self._exchange.best_bid_ask(token.token_id)
        if bid is None or ask is None:
            return   # no book data yet

        fair        = (bid + ask) / 2.0
        desired_bid = _bid_price(fair)
        desired_ask = _ask_price(fair)

        if desired_bid >= desired_ask:
            return   # degenerate spread — skip

        open_orders   = self._exchange.get_open_orders(token.token_id)
        resting_buys  = [o for o in open_orders if o.side == "BUY"]
        resting_sells = [o for o in open_orders if o.side == "SELL"]

        # ── BID (passive buy) ─────────────────────────────────────────────
        avail    = self._portfolio.available_cash(self._exchange)
        can_bid  = avail >= config.ORDER_SIZE
        self._refresh_side(token, "BUY",  desired_bid, resting_buys,  can_bid)

        # ── ASK (passive sell) — only when we own enough shares ───────────
        pos = self._portfolio.position(token)
        # Shares already committed to existing open SELL orders
        committed_shares = sum(o.remaining / o.price for o in resting_sells)
        free_shares      = pos.shares - committed_shares
        can_ask          = free_shares * desired_ask >= config.ORDER_SIZE
        self._refresh_side(token, "SELL", desired_ask, resting_sells, can_ask)

    def _refresh_side(
        self,
        token        : TokenInfo,
        side         : str,
        target_price : float,
        resting      : list[SimOrder],
        can_place    : bool,
    ) -> None:
        """
        Cancel stale resting orders on one side, then place a fresh one.

        A resting order is stale when its price has drifted more than
        REQUOTE_THRESHOLD from the current desired price.
        """
        # Cancel stale
        for order in list(resting):
            if abs(order.price - target_price) > config.REQUOTE_THRESHOLD:
                cancelled = self._exchange.cancel_order(order.order_id)
                if cancelled:
                    self._emit_order("CANCELLED", cancelled, token)
                    resting.remove(order)

        # Place if none resting and allowed
        if not resting and can_place:
            order = self._exchange.place_order(
                token.token_id, side, target_price, config.ORDER_SIZE
            )
            self._emit_order("PLACED", order, token)

    # ── Epoch settlement ──────────────────────────────────────────────────────

    async def _settle_epoch(
        self,
        token_map : dict[str, TokenInfo],
        epoch_end : int,
    ) -> None:
        """Cancel all resting orders and cash out remaining inventory."""
        now  = int(time.time())
        mids = self._compute_mids(token_map)

        for order in list(self._exchange.get_open_orders()):
            token = token_map.get(order.token_id)
            if token:
                cancelled = self._exchange.cancel_order(order.order_id)
                if cancelled:
                    self._emit_order("EXPIRED", cancelled, token)

        settled: list[dict] = []
        for token in token_map.values():
            pos = self._portfolio.position(token)
            if pos.shares < 1e-9:
                continue

            last_mid  = mids.get(token.token_id, 0.5)
            settle_px = (1.0 if last_mid >= 0.85
                         else 0.0 if last_mid <= 0.15
                         else last_mid)
            direction = "YES" if settle_px >= 0.85 else "NO" if settle_px <= 0.15 else "??"

            shares_held = pos.shares
            realized    = pos.on_sell(shares_held, settle_px)
            self._portfolio.cash         += shares_held * settle_px
            self._portfolio.realized_pnl += realized

            self._portfolio.trades.append(TradeRecord(
                timestamp    = now,
                side         = "SELL",
                token_id     = token.token_id,
                label        = token.label,
                price        = settle_px,
                size         = shares_held * settle_px,
                pnl          = realized,
                balance      = self._portfolio.cash,
                holding_secs = now - epoch_end + 300,
            ))
            settled.append({
                "label"    : token.label,
                "market"   : token.market,
                "outcome"  : token.outcome,
                "settle_px": settle_px,
                "direction": direction,
                "shares"   : shares_held,
                "pnl"      : realized,
            })
            self._emit("fill", {
                "side"   : "SELL",
                "label"  : token.label,
                "market" : token.market,
                "outcome": token.outcome,
                "price"  : settle_px,
                "shares" : shares_held,
                "usdc"   : shares_held * settle_px,
                "pnl"    : realized,
                "ts"     : now,
                "settle" : direction,
            })

        if settled:
            self._emit("settle", {
                "settlements": settled,
                "net_pnl"   : sum(s["pnl"] for s in settled),
            })

        mids = self._compute_mids(token_map)
        self._emit_account(mids)
        self._emit_positions(token_map, mids)

    # ── Market discovery ──────────────────────────────────────────────────────

    async def _discover_epoch(self) -> tuple[list[TokenInfo], int]:
        return await asyncio.get_event_loop().run_in_executor(
            None, self._discover_sync
        )

    def _discover_sync(self) -> tuple[list[TokenInfo], int]:
        session = requests.Session()
        session.headers["User-Agent"] = "Polymarket-PaperTrader/6.0"
        now   = int(time.time())
        epoch = (now // 300) * 300

        for ep in (epoch, epoch - 300, epoch + 300):
            tokens: list[TokenInfo] = []
            for slug, market in _SLUGS:
                try:
                    r    = session.get(
                        f"{GAMMA_API}/events?slug={slug}-{ep}", timeout=8
                    )
                    data = r.json()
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
        mids = {}
        for tid in token_map:
            b, a = self._exchange.best_bid_ask(tid)
            if b and a:
                mids[tid] = (b + a) / 2.0
        return mids

    def _emit(self, kind: str, data: dict) -> None:
        self.out_queue.put(PaperUpdate(kind, data))

    def _emit_order(self, action: str, order: SimOrder, token: TokenInfo) -> None:
        self._emit("order", {
            "action"  : action,
            "order_id": order.order_id,
            "token_id": order.token_id,
            "label"   : token.label,
            "market"  : token.market,
            "outcome" : token.outcome,
            "side"    : order.side,
            "price"   : order.price,
            "size"    : order.remaining,
            "queue"   : order.queue_ahead,
        })

    def _emit_book(self, token: TokenInfo) -> None:
        bid, ask   = self._exchange.best_bid_ask(token.token_id)
        bids, asks = self._exchange.top_of_book(token.token_id, levels=3)
        mid        = (bid + ask) / 2.0 if bid and ask else None
        self._emit("book", {
            "token_id": token.token_id,
            "label"   : token.label,
            "market"  : token.market,
            "outcome" : token.outcome,
            "bid"     : bid,
            "ask"     : ask,
            "mid"     : mid,
            "spread"  : round(ask - bid, 4) if bid and ask else None,
            "bids"    : bids,
            "asks"    : asks,
        })

    def _emit_positions(
        self,
        token_map : dict[str, TokenInfo],
        mids      : dict[str, float],
    ) -> None:
        for pos in self._portfolio.all_positions():
            mid = mids.get(pos.token_id)
            self._emit("position", {
                "token_id"    : pos.token_id,
                "market"      : pos.market,
                "outcome"     : pos.outcome,
                "label"       : f"{pos.market}-{pos.outcome}",
                "shares"      : pos.shares,
                "avg_cost"    : pos.avg_cost,
                "market_value": pos.market_value(mid),
                "unrealized"  : pos.unrealized_pnl(mid),
                "mid"         : mid,
            })

    def _emit_account(self, mids: dict[str, float]) -> None:
        equity     = self._portfolio.total_equity(mids)
        inv_value  = self._portfolio.inventory_value(mids)
        unrealized = self._portfolio.unrealized_pnl(mids)
        open_count = len(self._exchange.get_open_orders())
        self._emit("status", {
            "msg"        : (f"Quoting {open_count} orders | "
                            f"equity ${equity:.2f} | "
                            f"realized ${self._portfolio.realized_pnl:+.4f}"),
            "cash"       : self._portfolio.cash,
            "equity"     : equity,
            "inv_value"  : inv_value,
            "unrealized" : unrealized,
            "realized"   : self._portfolio.realized_pnl,
            "open_orders": open_count,
        })
