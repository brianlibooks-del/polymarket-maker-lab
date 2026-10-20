"""
backtester.py
=============
Backtesting engine for the Polymarket market-making strategy.

The engine replays historical ticks through the *exact same strategy logic*
used in live trading (same fair-value calculation, same quote-offset, same
requote threshold, same profit-target sell placement).

Architecture
------------
BacktestEngine runs in a background thread and communicates with the GUI
via an output queue of BacktestUpdate messages.  The GUI thread only reads
from the queue and never blocks the engine.

Strategy coupling
-----------------
The strategy functions below are mathematically identical to _fair(),
_bid_price() and _mm_cycle() in gui.py and to the helpers in main.py.
They share the same config module so any config change the user applies
in the GUI also affects backtest runs started after that change.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

import config
from historical_feed import HistoricalFeed, HistoricalMarket, MarketTick
from fill_simulator  import FillSimulator, SimOrder, Fill
from performance     import TradeRecord, compute_metrics, PerformanceMetrics

logger = logging.getLogger(__name__)


# ─── Strategy helpers (identical math to live trading) ───────────────────────
def _fair(bid: Optional[float], ask: Optional[float]) -> Optional[float]:
    if bid is None or ask is None:
        return None
    return (bid + ask) / 2.0


def _bid_price(fair: float) -> float:
    return round(max(0.01, min(0.99, fair - config.QUOTE_OFFSET)), 4)


def _sell_price(buy_price: float) -> float:
    return round(min(0.99, buy_price + config.PROFIT_TARGET), 4)


# ─── Account state ───────────────────────────────────────────────────────────
@dataclass
class AccountState:
    cash         : float
    inventory    : dict[str, float] = field(default_factory=dict)   # token_id → shares
    avg_cost     : dict[str, float] = field(default_factory=dict)   # token_id → USDC/share
    realized_pnl : float = 0.0
    trades       : list[TradeRecord] = field(default_factory=list)

    def inventory_value(self, mid_prices: dict[str, float]) -> float:
        return sum(qty * mid_prices.get(tid, 0.0)
                   for tid, qty in self.inventory.items())

    def total_equity(self, mid_prices: dict[str, float]) -> float:
        return self.cash + self.inventory_value(mid_prices)

    def unrealized_pnl(self, mid_prices: dict[str, float]) -> float:
        pnl = 0.0
        for tid, qty in self.inventory.items():
            cost = self.avg_cost.get(tid, 0.0)
            pnl += qty * (mid_prices.get(tid, cost) - cost)
        return pnl


# ─── GUI message ─────────────────────────────────────────────────────────────
@dataclass
class BacktestUpdate:
    """Sent from BacktestEngine → GUI via out_queue."""
    kind : str   # "status" | "tick" | "fill" | "done" | "error"
    data : dict  = field(default_factory=dict)


# ─────────────────────────────────────────────────────────────────────────────
class BacktestEngine(threading.Thread):
    """
    Drives a complete backtest in a background thread.

    Parameters
    ----------
    markets         : list[HistoricalMarket]   markets to replay
    initial_balance : float                    starting USDC
    speed           : str                      one of SPEEDS keys
    queue_position  : float                    0=optimistic … 1=pessimistic
    """

    SPEEDS: dict[str, float] = {
        "1x"  : 1.0,
        "5x"  : 5.0,
        "10x" : 10.0,
        "50x" : 50.0,
        "Max" : 0.0,    # no sleep
    }

    def __init__(
        self,
        markets         : list[HistoricalMarket],
        initial_balance : float,
        speed           : str   = "10x",
        queue_position  : float = 0.5,
    ):
        super().__init__(daemon=True, name="BacktestEngine")
        self.markets          = markets
        self.initial_balance  = initial_balance
        self.speed_factor     = self.SPEEDS.get(speed, 10.0)
        self.out_queue        : queue.Queue = queue.Queue(maxsize=0)
        self._fill_sim        = FillSimulator(queue_position=queue_position)
        self._feed            = HistoricalFeed()

        self._pause_event = threading.Event()
        self._stop_event  = threading.Event()
        self._pause_event.set()   # start in running state

    # ── Control API ──────────────────────────────────────────────────────────

    def pause(self):
        self._pause_event.clear()
        self.out_queue.put(BacktestUpdate("status", {"msg": "Paused"}))

    def resume(self):
        self._pause_event.set()
        self.out_queue.put(BacktestUpdate("status", {"msg": "Running"}))

    def stop(self):
        self._stop_event.set()
        self._pause_event.set()   # unblock if paused

    # ── Thread entry ─────────────────────────────────────────────────────────

    def run(self):
        try:
            self._run()
        except Exception as exc:
            logger.exception("BacktestEngine crashed")
            self.out_queue.put(BacktestUpdate("error", {"msg": str(exc)}))

    # ── Main backtest loop ───────────────────────────────────────────────────

    def _run(self):
        self.out_queue.put(BacktestUpdate("status", {"msg": "Loading data…"}))

        # Collect and sort all ticks; record last tick per market for settlement
        all_ticks: list[MarketTick] = []
        last_tick_per_market: dict[str, MarketTick] = {}   # token_id → final tick
        for m in self.markets:
            ticks = self._feed.load_ticks(m)
            all_ticks.extend(ticks)
            if ticks:
                last_tick_per_market[m.token_id] = ticks[-1]
        all_ticks.sort(key=lambda t: t.timestamp)

        if not all_ticks:
            self.out_queue.put(BacktestUpdate("error", {
                "msg": ("No historical price data found for the selected markets. "
                        "Try a more recent time window.")
            }))
            return

        total = len(all_ticks)
        self.out_queue.put(BacktestUpdate("status",
            {"msg": f"Replaying {total} ticks across {len(self.markets)} markets…"}))

        # ── State ────────────────────────────────────────────────────────────
        acct         = AccountState(cash=self.initial_balance)
        open_orders  : list[SimOrder]  = []
        prev_ticks   : dict[str, MarketTick] = {}
        label_map    : dict[str, str] = {m.token_id: m.label
                                          for m in self.markets}
        prev_sim_ts  = all_ticks[0].timestamp

        for idx, tick in enumerate(all_ticks):
            # ── Pause / stop ─────────────────────────────────────────────
            if self._stop_event.is_set():
                break
            self._pause_event.wait()
            if self._stop_event.is_set():
                break

            # ── Speed throttle ───────────────────────────────────────────
            if self.speed_factor > 0:
                sim_delta  = tick.timestamp - prev_sim_ts
                real_sleep = sim_delta / self.speed_factor
                if real_sleep > 0.001:
                    time.sleep(min(real_sleep, 1.0))  # cap single sleep at 1 s
            prev_sim_ts = tick.timestamp
            prev_ticks[tick.token_id] = tick
            mid_prices = {tid: t.mid for tid, t in prev_ticks.items()}

            # ── Fill simulation ──────────────────────────────────────────
            token_orders = [o for o in open_orders
                            if o.token_id == tick.token_id]
            fills = self._fill_sim.simulate_tick(
                token_orders, tick,
                prev_tick=prev_ticks.get(tick.token_id),
            )
            for fill in fills:
                self._apply_fill(fill, acct, open_orders, label_map,
                                 tick, mid_prices)

            # Purge fully-filled orders
            open_orders = [o for o in open_orders if o.size >= 0.01]

            # ── Strategy cycle (identical to live trading) ────────────────
            fair = _fair(tick.bid, tick.ask)
            if fair is not None:
                desired_bid   = _bid_price(fair)
                buy_exposure  = sum(o.size for o in open_orders
                                    if o.side == "BUY")
                existing      = next(
                    (o for o in open_orders
                     if o.token_id == tick.token_id
                     and o.side == "BUY"
                     and not o.is_fill_sell),
                    None,
                )

                if existing is None:
                    can_place = (
                        buy_exposure + config.ORDER_SIZE <= config.MAX_POSITION
                        and acct.cash >= config.ORDER_SIZE
                    )
                    if can_place:
                        order = SimOrder(
                            order_id    = uuid.uuid4().hex[:8],
                            token_id    = tick.token_id,
                            side        = "BUY",
                            price       = desired_bid,
                            size        = config.ORDER_SIZE,
                            orig_size   = config.ORDER_SIZE,
                            placed_at   = tick.timestamp,
                        )
                        open_orders.append(order)
                        acct.cash -= config.ORDER_SIZE   # reserve cash

                else:
                    drift = abs(existing.price - desired_bid)
                    if drift >= config.REQUOTE_THRESHOLD:
                        acct.cash += existing.size       # return reserved cash
                        open_orders.remove(existing)
                        buy_exposure = sum(o.size for o in open_orders
                                          if o.side == "BUY")
                        can_place = (
                            buy_exposure + config.ORDER_SIZE <= config.MAX_POSITION
                            and acct.cash >= config.ORDER_SIZE
                        )
                        if can_place:
                            order = SimOrder(
                                order_id    = uuid.uuid4().hex[:8],
                                token_id    = tick.token_id,
                                side        = "BUY",
                                price       = desired_bid,
                                size        = config.ORDER_SIZE,
                                orig_size   = config.ORDER_SIZE,
                                placed_at   = tick.timestamp,
                            )
                            open_orders.append(order)
                            acct.cash -= config.ORDER_SIZE

            # ── Publish tick to GUI ──────────────────────────────────────
            equity   = acct.total_equity(mid_prices)
            unrealiz = acct.unrealized_pnl(mid_prices)
            inv_val  = acct.inventory_value(mid_prices)

            self.out_queue.put(BacktestUpdate("tick", {
                "idx"        : idx,
                "total"      : total,
                "ts"         : tick.timestamp,
                "label"      : tick.label,
                "bid"        : tick.bid,
                "ask"        : tick.ask,
                "fair"       : fair,
                "cash"       : acct.cash,
                "equity"     : equity,
                "inv_value"  : inv_val,
                "unrealized" : unrealiz,
                "realized"   : acct.realized_pnl,
                "open_orders": len(open_orders),
                "progress"   : (idx + 1) / total,
            }))

        # ── Market settlement: force-close all open positions ─────────────
        # Polymarket markets resolve at 0 or 1 at expiry.  Any inventory
        # held at expiry is settled at the market's final price.
        # Cancel unfilled BUY orders (cash was reserved — return it).
        settled_tokens: set[str] = set()
        for o in list(open_orders):
            if o.side == "BUY" and not o.is_fill_sell:
                acct.cash += o.size    # unreserve reserved cash
                open_orders.remove(o)

        # Force-settle SELL orders (these represent inventory from BUY fills)
        final_ts = all_ticks[-1].timestamp if all_ticks else int(time.time())
        mid_prices = {tid: t.mid for tid, t in prev_ticks.items()}

        for o in list(open_orders):
            if o.side != "SELL" or not o.is_fill_sell:
                continue
            last_t = last_tick_per_market.get(o.token_id)
            if last_t is None:
                continue

            # Determine settlement price: resolved YES → 1.0, NO → 0.0
            last_mid = last_t.mid
            if last_mid >= 0.85:
                settle_px = 1.0
            elif last_mid <= 0.15:
                settle_px = 0.0
            else:
                settle_px = last_mid   # unresolved / ambiguous

            label = label_map.get(o.token_id, o.token_id[:8])
            cost_basis   = acct.avg_cost.get(o.token_id, o.price)
            shares_sold  = o.size / max(settle_px, 0.001)
            proceeds     = o.size * settle_px / max(o.price, 0.001) * o.price
            # Simpler: settle_px per share × shares we hold
            # We track size in USDC (orig buy notional), shares = size / buy_price
            buy_px       = o.price - config.PROFIT_TARGET   # reverse of _sell_price
            shares_held  = o.size / max(buy_px, 0.001)
            proceeds_usd = shares_held * settle_px
            cost_usd     = o.size                            # original USDC spent

            realized = proceeds_usd - cost_usd
            acct.realized_pnl += realized
            acct.cash          += proceeds_usd
            acct.inventory[o.token_id] = max(
                0.0, acct.inventory.get(o.token_id, 0.0) - shares_held
            )

            hold_secs = final_ts - o.placed_at

            equity = acct.total_equity(mid_prices)
            record = TradeRecord(
                timestamp    = final_ts,
                side         = "SELL",
                token_id     = o.token_id,
                label        = label,
                price        = settle_px,
                size         = o.size,
                pnl          = realized,
                balance      = equity,
                holding_secs = hold_secs,
                is_partial   = False,
            )
            acct.trades.append(record)
            open_orders.remove(o)
            settled_tokens.add(o.token_id)

            direction = "YES" if settle_px >= 0.85 else ("NO" if settle_px <= 0.15 else "??")
            self.out_queue.put(BacktestUpdate("fill", {
                "side"    : "SELL",
                "label"   : label,
                "price"   : settle_px,
                "size"    : o.size,
                "pnl"     : realized,
                "ts"      : final_ts,
                "partial" : False,
                "settle"  : direction,
            }))

        if settled_tokens:
            self.out_queue.put(BacktestUpdate("status", {
                "msg": f"Settled {len(settled_tokens)} market(s) at expiry"
            }))

        metrics = compute_metrics(acct.trades, self.initial_balance)
        self.out_queue.put(BacktestUpdate("done", {
            "metrics": metrics,
            "trades" : list(acct.trades),
        }))

    # ── Fill application ─────────────────────────────────────────────────────

    def _apply_fill(
        self,
        fill       : Fill,
        acct       : AccountState,
        open_orders: list[SimOrder],
        label_map  : dict[str, str],
        tick       : MarketTick,
        mid_prices : dict[str, float],
    ):
        label = label_map.get(fill.token_id, fill.token_id[:8])

        if fill.side == "BUY":
            # Cash was already reserved when the order was placed.
            # Receive shares (shares = USDC / price).
            shares = fill.fill_size / fill.fill_price
            prev_qty  = acct.inventory.get(fill.token_id, 0.0)
            prev_cost = acct.avg_cost.get(fill.token_id, 0.0)
            total_cost    = prev_qty * prev_cost + fill.fill_size
            total_shares  = prev_qty + shares
            acct.inventory[fill.token_id] = total_shares
            acct.avg_cost[fill.token_id]  = (total_cost / total_shares
                                              if total_shares > 0 else 0.0)

            equity = acct.total_equity(mid_prices)
            record = TradeRecord(
                timestamp  = fill.timestamp,
                side       = "BUY",
                token_id   = fill.token_id,
                label      = label,
                price      = fill.fill_price,
                size       = fill.fill_size,
                pnl        = 0.0,
                balance    = equity,
                is_partial = fill.is_partial,
            )
            acct.trades.append(record)

            # Place a profit-taking SELL (same logic as live trading)
            sell_px = _sell_price(fill.fill_price)
            sell_order = SimOrder(
                order_id    = uuid.uuid4().hex[:8],
                token_id    = fill.token_id,
                side        = "SELL",
                price       = sell_px,
                size        = fill.fill_size,
                orig_size   = fill.fill_size,
                is_fill_sell= True,
                placed_at   = fill.timestamp,
            )
            open_orders.append(sell_order)

            self.out_queue.put(BacktestUpdate("fill", {
                "side"  : "BUY",
                "label" : label,
                "price" : fill.fill_price,
                "size"  : fill.fill_size,
                "ts"    : fill.timestamp,
                "partial": fill.is_partial,
            }))

        else:  # SELL
            cost_basis   = acct.avg_cost.get(fill.token_id, fill.fill_price)
            shares_sold  = fill.fill_size / fill.fill_price
            proceeds     = fill.fill_size           # USDC received
            cost         = shares_sold * cost_basis
            realized     = proceeds - cost

            acct.realized_pnl += realized
            acct.cash          += proceeds
            prev_qty = acct.inventory.get(fill.token_id, 0.0)
            acct.inventory[fill.token_id] = max(0.0, prev_qty - shares_sold)

            equity = acct.total_equity(mid_prices)

            # Holding time = when this SELL was placed (= when BUY filled)
            sell_order = next(
                (o for o in open_orders if o.order_id == fill.order_id), None
            )
            hold_secs = (fill.timestamp - sell_order.placed_at
                         if sell_order else 0)

            record = TradeRecord(
                timestamp    = fill.timestamp,
                side         = "SELL",
                token_id     = fill.token_id,
                label        = label,
                price        = fill.fill_price,
                size         = fill.fill_size,
                pnl          = realized,
                balance      = equity,
                holding_secs = hold_secs,
                is_partial   = fill.is_partial,
            )
            acct.trades.append(record)

            self.out_queue.put(BacktestUpdate("fill", {
                "side"   : "SELL",
                "label"  : label,
                "price"  : fill.fill_price,
                "size"   : fill.fill_size,
                "pnl"    : realized,
                "ts"     : fill.timestamp,
                "partial": fill.is_partial,
            }))
