"""
gui.py  –  Polymarket Market Maker  –  standalone desktop application
"""

# ── stdlib ──────────────────────────────────────────────────────────────────
import asyncio
import json
import logging
import queue
import threading
import time
from collections import deque
from datetime import datetime
from typing import Optional

# ── third-party ─────────────────────────────────────────────────────────────
import requests
import tkinter as tk
from tkinter import ttk

# ── local ────────────────────────────────────────────────────────────────────
import config
from market_data import MarketData
from order_manager import OrderManager, TrackedOrder
from backtest_window import BacktestWindow
from paper_trade_window import PaperTradeWindow
from pte_gui import PaperTradeGUI

# ════════════════════════════════════════════════════════════════════════════
# THEME
# ════════════════════════════════════════════════════════════════════════════
BG      = "#0d0d14"
CARD    = "#13131f"
CARD2   = "#1a1a2e"
BORDER  = "#252540"
GREEN   = "#00e676"
RED     = "#ff1744"
YELLOW  = "#ffab00"
BLUE    = "#448aff"
PURPLE  = "#7c4dff"
TEXT    = "#e8e8f0"
TEXTDIM = "#6b6b8a"


# ════════════════════════════════════════════════════════════════════════════
# QUEUE LOGGER  –  routes log records into the GUI queue
# ════════════════════════════════════════════════════════════════════════════
class _QueueHandler(logging.Handler):
    def __init__(self, q: queue.Queue):
        super().__init__()
        self.q = q
        self.setFormatter(logging.Formatter(
            "%(asctime)s  %(message)s", datefmt="%H:%M:%S"
        ))

    def emit(self, record):
        try:
            self.q.put_nowait(("log", record.levelname, self.format(record)))
        except Exception:
            pass


# ════════════════════════════════════════════════════════════════════════════
# BOT HELPERS  (inlined from main.py to avoid logging.basicConfig side-effect)
# ════════════════════════════════════════════════════════════════════════════
def _current_epoch() -> int:
    return (int(time.time()) // 300) * 300


def _fetch_markets(log: logging.Logger) -> dict[str, str]:
    slugs = [("btc-updown-5m", "BTC_5M"), ("eth-updown-5m", "ETH_5M")]
    while True:
        try:
            epoch = _current_epoch()
            markets: dict[str, str] = {}
            for slug, label in slugs:
                url = f"https://gamma-api.polymarket.com/events?slug={slug}-{epoch}"
                r = requests.get(url, timeout=10).json()
                market_data = r[0]["markets"][0]
                token_ids = json.loads(market_data["clobTokenIds"])
                markets[label] = token_ids[0]
            log.info("Markets refreshed for epoch %d", epoch)
            return markets
        except Exception as exc:
            log.warning("Market fetch failed: %s – retrying in 2s…", exc)
            time.sleep(2)


def _fair(bid: Optional[float], ask: Optional[float]) -> Optional[float]:
    if bid is None or ask is None:
        return None
    return (bid + ask) / 2.0


def _bid_price(fair: float) -> float:
    return round(max(0.01, min(0.99, fair - config.QUOTE_OFFSET)), 4)


def _mm_cycle(token_id: str, label: str, md: MarketData, om: OrderManager,
              log: logging.Logger) -> None:
    book = md.get_book(token_id)
    bid  = book.best_bid()
    ask  = book.best_ask()
    fair = _fair(bid, ask)
    if fair is None:
        log.info("[%s] Book incomplete – skipping cycle", label)
        return

    desired = _bid_price(fair)
    exposure = om.total_buy_exposure()
    existing = om.find_quote_order(token_id=token_id, side="BUY")

    if existing is None:
        if exposure + config.ORDER_SIZE > config.MAX_POSITION:
            log.info("[%s] Position limit reached – not quoting", label)
            return
        om.place_limit_order(token_id=token_id, side="BUY",
                             price=desired, size=config.ORDER_SIZE)
    else:
        drift = abs(existing.price - desired)
        if drift >= config.REQUOTE_THRESHOLD:
            log.info("[%s] Re-quoting (drift=%.4f)", label, drift)
            om.cancel_order(existing.order_id)
            if om.total_buy_exposure() + config.ORDER_SIZE <= config.MAX_POSITION:
                om.place_limit_order(token_id=token_id, side="BUY",
                                     price=desired, size=config.ORDER_SIZE)


def _handle_fills(filled: list[TrackedOrder], om: OrderManager,
                  log: logging.Logger) -> float:
    """Place profit-taking sells; return incremental P&L."""
    pnl = 0.0
    for order in filled:
        if order.side == "BUY" and not order.is_fill_sell:
            sell_price = round(order.price + config.PROFIT_TARGET, 4)
            log.info("Fill! BUY @%.4f → SELL @%.4f  [%s]",
                     order.price, sell_price, order.token_id[:10])
            om.place_limit_order(token_id=order.token_id, side="SELL",
                                 price=sell_price, size=order.size,
                                 is_fill_sell=True)
        elif order.side == "SELL":
            pnl += order.size * config.PROFIT_TARGET
            log.info("Round-trip complete! SELL @%.4f  [%s]",
                     order.price, order.token_id[:10])
    return pnl


# ════════════════════════════════════════════════════════════════════════════
# BOT THREAD
# ════════════════════════════════════════════════════════════════════════════
class BotThread(threading.Thread):
    def __init__(self, gui_queue: queue.Queue):
        super().__init__(daemon=True, name="BotThread")
        self.gui_q = gui_queue
        self._stop = threading.Event()
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    def stop(self):
        self._stop.set()
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)

    def run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._main())
        except Exception as exc:
            self.gui_q.put(("log", "ERROR", f"{datetime.now().strftime('%H:%M:%S')}  Bot crashed: {exc}"))
        finally:
            self.gui_q.put(("status", "stopped"))

    async def _main(self):
        log = logging.getLogger("bot")
        self.gui_q.put(("status", "running"))

        om = OrderManager()
        ws_task: Optional[asyncio.Task] = None
        md:      Optional[MarketData]   = None
        token_map: dict[str, str] = {}
        last_ep: Optional[int]    = None
        total_pnl  = 0.0
        fill_count = 0

        try:
            while not self._stop.is_set():
                ep = _current_epoch()

                # ── New epoch: refresh token IDs + WebSocket ──────────────
                if ep != last_ep:
                    if ws_task:
                        ws_task.cancel()
                        try:   await ws_task
                        except asyncio.CancelledError: pass
                        ws_task = None

                    log.info("New epoch %s – fetching markets…",
                             datetime.fromtimestamp(ep).strftime("%H:%M"))
                    try:
                        token_map = await asyncio.get_event_loop().run_in_executor(
                            None, _fetch_markets, log
                        )
                    except Exception as exc:
                        log.error("Could not fetch markets: %s", exc)
                        await asyncio.sleep(config.LOOP_INTERVAL)
                        continue

                    last_ep = ep
                    self.gui_q.put(("epoch", ep, dict(token_map)))

                    md = MarketData(token_ids=list(token_map.values()))
                    ws_task = asyncio.create_task(md.run())

                    try:
                        await md.wait_for_snapshot(timeout=config.WS_TIMEOUT)
                        log.info("Order books ready – quoting")
                    except asyncio.TimeoutError:
                        log.error("Snapshot timeout – will retry next cycle")
                        last_ep = None
                        await asyncio.sleep(config.LOOP_INTERVAL)
                        continue

                # ── Market-making cycles ──────────────────────────────────
                filled = om.check_for_fills()
                if filled:
                    pnl_inc = _handle_fills(filled, om, log)
                    fill_count += len([o for o in filled if o.side == "SELL"])
                    total_pnl  += pnl_inc
                    self.gui_q.put(("pnl", total_pnl, fill_count))

                for label, token_id in token_map.items():
                    _mm_cycle(token_id, label, md, om, log)

                # ── Push live book data to GUI ────────────────────────────
                for label, token_id in token_map.items():
                    book = md.get_book(token_id)
                    b = book.best_bid()
                    a = book.best_ask()
                    f = _fair(b, a)
                    q_ = _bid_price(f) if f else None
                    self.gui_q.put(("book", label, b, a, f, q_))

                # ── Push orders + exposure ────────────────────────────────
                active   = om.get_active_orders()
                exposure = om.total_buy_exposure()
                self.gui_q.put(("orders", list(active), exposure, dict(token_map)))

                await asyncio.sleep(config.LOOP_INTERVAL)

        except asyncio.CancelledError:
            pass
        except Exception as exc:
            log.exception("Bot loop error: %s", exc)
        finally:
            log.info("Stopping – cancelling all open orders…")
            try:
                om.cancel_all()
            except Exception:
                pass
            if ws_task:
                ws_task.cancel()
            self.gui_q.put(("orders", [], 0.0, {}))


# ════════════════════════════════════════════════════════════════════════════
# SPARKLINE
# ════════════════════════════════════════════════════════════════════════════
class Sparkline(tk.Canvas):
    def __init__(self, parent, w=260, h=46, color=GREEN):
        super().__init__(parent, bg=CARD, highlightthickness=0)
        self.configure(width=w, height=h)
        self._sw = w
        self._sh = h
        self._sc = color
        self._data: deque = deque(maxlen=60)

    def push(self, v: float):
        self._data.append(v)
        self._redraw()

    def _redraw(self):
        self.delete("all")
        if len(self._data) < 2:
            return
        lo, hi = min(self._data), max(self._data)
        rng = hi - lo or 0.001
        pts = []
        for i, v in enumerate(self._data):
            x = i / (len(self._data) - 1) * self._sw
            y = self._sh - ((v - lo) / rng) * (self._sh - 6) - 3
            pts += [x, y]
        self.create_line(*pts, fill=self._sc, width=1.5, smooth=True)


# ════════════════════════════════════════════════════════════════════════════
# MARKET CARD
# ════════════════════════════════════════════════════════════════════════════
class MarketCard(tk.Frame):
    def __init__(self, parent, label: str, **kw):
        super().__init__(parent, bg=CARD,
                         highlightthickness=1, highlightbackground=BORDER, **kw)
        self.label = label
        self._build()

    def _build(self):
        # ── Header ──────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=CARD)
        hdr.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(hdr, text=self.label, font=("Consolas", 13, "bold"),
                 fg=BLUE, bg=CARD).pack(side="left")
        self._dot = tk.Label(hdr, text="●", font=("Consolas", 11),
                              fg=TEXTDIM, bg=CARD)
        self._dot.pack(side="right")

        # ── Sparkline ────────────────────────────────────────────────────
        self.spark = Sparkline(self)
        self.spark.pack(padx=12, pady=2)

        # ── Stat grid ────────────────────────────────────────────────────
        grid = tk.Frame(self, bg=CARD)
        grid.pack(fill="x", padx=12, pady=(4, 12))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        def cell(row, col, key, color=TEXT):
            tk.Label(grid, text=key, font=("Consolas", 8),
                     fg=TEXTDIM, bg=CARD).grid(row=row*2, column=col,
                                               sticky="w", padx=6)
            lbl = tk.Label(grid, text="—", font=("Consolas", 12, "bold"),
                           fg=color, bg=CARD)
            lbl.grid(row=row*2+1, column=col, sticky="w", padx=6, pady=(0, 4))
            return lbl

        self._bid    = cell(0, 0, "BID",      GREEN)
        self._ask    = cell(0, 1, "ASK",      RED)
        self._fair   = cell(1, 0, "FAIR",     YELLOW)
        self._quote  = cell(1, 1, "QUOTE",    BLUE)
        self._spread = cell(2, 0, "SPREAD",   TEXT)
        self._exp    = cell(2, 1, "EXPOSURE", PURPLE)

    def update(self, bid, ask, fair, quote, exposure=None):
        def f(v): return f"{v:.4f}" if v is not None else "—"
        self._bid.config(text=f(bid),   fg=GREEN  if bid  else TEXTDIM)
        self._ask.config(text=f(ask),   fg=RED    if ask  else TEXTDIM)
        self._fair.config(text=f(fair), fg=YELLOW if fair else TEXTDIM)
        self._quote.config(text=f(quote), fg=BLUE if quote else TEXTDIM)
        if bid and ask:
            self._spread.config(text=f"{(ask-bid)*100:.2f}¢")
            self._dot.config(fg=GREEN)
        else:
            self._spread.config(text="—")
            self._dot.config(fg=RED)
        if exposure is not None:
            self._exp.config(text=f"${exposure:.2f}")
        if fair:
            self.spark.push(fair)


# ════════════════════════════════════════════════════════════════════════════
# MAIN GUI
# ════════════════════════════════════════════════════════════════════════════
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Polymarket Market Maker")
        self.root.configure(bg=BG)
        self.root.minsize(1100, 720)

        self._q: queue.Queue = queue.Queue()
        self._bot: Optional[BotThread] = None
        self._running = False

        # state
        self._pnl       = 0.0
        self._fills     = 0
        self._epoch_end = 0
        self._token_map: dict[str, str] = {}
        self._per_exp:   dict[str, float] = {}

        # Wire up logging BEFORE anything else touches the root logger
        root_log = logging.getLogger()
        root_log.setLevel(logging.INFO)
        # Remove any existing handlers (e.g. basicConfig from imported modules)
        root_log.handlers.clear()
        root_log.addHandler(_QueueHandler(self._q))

        self._build()
        self._tick()

    # ── BUILD ────────────────────────────────────────────────────────────────

    def _build(self):
        self._build_header()
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        # Left sidebar (fixed width)
        sidebar = tk.Frame(body, bg=BG, width=220)
        sidebar.pack(side="left", fill="y", padx=(0, 8))
        sidebar.pack_propagate(False)
        self._build_stats(sidebar)
        self._build_config(sidebar)

        # Right area
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self._build_markets(right)
        self._build_orders(right)
        self._build_log(right)

    def _build_header(self):
        hdr = tk.Frame(self.root, bg=CARD2,
                       highlightthickness=1, highlightbackground=BORDER)
        hdr.pack(fill="x", padx=12, pady=(12, 8))

        # Logo + status
        lft = tk.Frame(hdr, bg=CARD2)
        lft.pack(side="left", padx=14, pady=10)
        tk.Label(lft, text="◈  POLYMARKET MAKER",
                 font=("Consolas", 13, "bold"), fg=BLUE, bg=CARD2).pack(side="left")
        self._dot = tk.Label(lft, text="  ●", font=("Consolas", 13),
                              fg=RED, bg=CARD2)
        self._dot.pack(side="left")
        self._lbl_status = tk.Label(lft, text="STOPPED",
                                     font=("Consolas", 9, "bold"), fg=RED, bg=CARD2)
        self._lbl_status.pack(side="left", padx=(2, 0))

        # Epoch + countdown (center)
        mid = tk.Frame(hdr, bg=CARD2)
        mid.pack(side="left", expand=True)
        tk.Label(mid, text="EPOCH", font=("Consolas", 8),
                 fg=TEXTDIM, bg=CARD2).pack()
        self._lbl_epoch = tk.Label(mid, text="—",
                                    font=("Consolas", 10, "bold"), fg=TEXT, bg=CARD2)
        self._lbl_epoch.pack()
        tk.Label(mid, text="TIME LEFT", font=("Consolas", 8),
                 fg=TEXTDIM, bg=CARD2).pack()
        self._lbl_left = tk.Label(mid, text="—:——",
                                   font=("Consolas", 20, "bold"), fg=YELLOW, bg=CARD2)
        self._lbl_left.pack()

        # Clock + buttons (right)
        rgt = tk.Frame(hdr, bg=CARD2)
        rgt.pack(side="right", padx=14, pady=10)
        self._lbl_clock = tk.Label(rgt, text="",
                                    font=("Consolas", 10), fg=TEXTDIM, bg=CARD2)
        self._lbl_clock.pack(anchor="e")

        btns = tk.Frame(rgt, bg=CARD2)
        btns.pack(anchor="e", pady=(6, 0))
        self._btn_start = self._btn(btns, "▶  START", GREEN, "#000", self._start)
        self._btn_stop  = self._btn(btns, "■  STOP",  BORDER, TEXTDIM, self._stop,
                                    state="disabled")
        self._btn_cancel = self._btn(btns, "✕  CANCEL ALL", RED, "#fff",
                                      self._cancel_all)
        self._btn_backtest = self._btn(btns, "⏱  BACKTEST", PURPLE, "#fff",
                                        self._open_backtest)
        self._btn_paper = self._btn(btns, "📡  PAPER TRADE", "#ff6d00", "#fff",
                                     self._open_paper_trade)
        for b in (self._btn_start, self._btn_stop, self._btn_cancel,
                  self._btn_backtest, self._btn_paper):
            b.pack(side="left", padx=4)

    def _build_stats(self, parent):
        card = self._section(parent, "ACCOUNT")
        rows = [
            ("USDC BALANCE", GREEN),
            ("EXPOSURE",     YELLOW),
            ("P & L",        GREEN),
            ("ROUND TRIPS",  BLUE),
            ("OPEN ORDERS",  TEXT),
        ]
        self._stat_labels: list[tk.Label] = []
        for key, color in rows:
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x", padx=10, pady=2)
            tk.Label(row, text=key, font=("Consolas", 8),
                     fg=TEXTDIM, bg=CARD).pack(side="left")
            lbl = tk.Label(row, text="—", font=("Consolas", 10, "bold"),
                           fg=color, bg=CARD)
            lbl.pack(side="right")
            self._stat_labels.append(lbl)
        self._lbl_bal, self._lbl_exp, self._lbl_pnl, \
            self._lbl_fills, self._lbl_orders_n = self._stat_labels

        tk.Frame(card, bg=BORDER, height=1).pack(fill="x", padx=10, pady=6)
        self._btn(card, "↻  REFRESH BALANCE", CARD2, TEXTDIM,
                  self._refresh_balance, font=("Consolas", 8)
                  ).pack(padx=10, pady=(0, 8), fill="x")

        # ── Account Balance panel ─────────────────────────────────────────
        bal_card = self._section(parent, "ACCOUNT BALANCE")
        bal_rows = [
            ("CASH",         GREEN),
            ("INVENTORY",    BLUE),
            ("TOTAL EQUITY", YELLOW),
            ("UNREALIZED",   TEXT),
            ("REALIZED P&L", GREEN),
        ]
        self._bal_labels: list[tk.Label] = []
        for key, color in bal_rows:
            r = tk.Frame(bal_card, bg=CARD)
            r.pack(fill="x", padx=10, pady=2)
            tk.Label(r, text=key, font=("Consolas", 8),
                     fg=TEXTDIM, bg=CARD).pack(side="left")
            lbl = tk.Label(r, text="—", font=("Consolas", 9, "bold"),
                           fg=color, bg=CARD)
            lbl.pack(side="right")
            self._bal_labels.append(lbl)
        (self._lbl_acct_cash, self._lbl_acct_inv,
         self._lbl_acct_equity, self._lbl_acct_unreal,
         self._lbl_acct_real) = self._bal_labels

    def _build_config(self, parent):
        card = self._section(parent, "CONFIGURATION")
        self._cfg_vars: dict[str, tk.StringVar] = {}
        fields = [
            ("Order Size ($)",    "ORDER_SIZE"),
            ("Max Position ($)",  "MAX_POSITION"),
            ("Quote Offset",      "QUOTE_OFFSET"),
            ("Requote Threshold", "REQUOTE_THRESHOLD"),
            ("Profit Target",     "PROFIT_TARGET"),
            ("Loop Interval (s)", "LOOP_INTERVAL"),
            ("WS Timeout (s)",    "WS_TIMEOUT"),
        ]
        for label, attr in fields:
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x", padx=10, pady=2)
            tk.Label(row, text=label, font=("Consolas", 8),
                     fg=TEXTDIM, bg=CARD).pack(anchor="w")
            var = tk.StringVar(value=str(getattr(config, attr)))
            self._cfg_vars[attr] = var
            tk.Entry(row, textvariable=var, font=("Consolas", 10),
                     bg=CARD2, fg=TEXT, insertbackground=TEXT, relief="flat",
                     highlightthickness=1, highlightbackground=BORDER,
                     highlightcolor=BLUE).pack(fill="x", pady=2)
        self._btn(card, "✓  APPLY CHANGES", BLUE, "#fff",
                  self._apply_config).pack(padx=10, pady=(6, 10), fill="x")

    def _build_markets(self, parent):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(0, 8))
        self._cards: dict[str, MarketCard] = {}
        for i, label in enumerate(["BTC_5M", "ETH_5M"]):
            pad = (0, 8) if i == 0 else (0, 0)
            card = MarketCard(row, label)
            card.pack(side="left", fill="x", expand=True, padx=pad)
            self._cards[label] = card

    def _build_orders(self, parent):
        card = self._section(parent, "OPEN ORDERS")
        cols = ("market", "side", "price", "size", "type", "order_id")
        hdrs = ("MARKET", "SIDE", "PRICE", "SIZE ($)", "TYPE", "ORDER ID")
        widths = [80, 60, 80, 80, 100, 300]

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("T.Treeview", background=CARD, foreground=TEXT,
                         fieldbackground=CARD, rowheight=26,
                         font=("Consolas", 9))
        style.configure("T.Treeview.Heading", background=CARD2,
                         foreground=TEXTDIM, font=("Consolas", 9, "bold"),
                         relief="flat")
        style.map("T.Treeview", background=[("selected", CARD2)])

        self._tree = ttk.Treeview(card, columns=cols, show="headings",
                                   style="T.Treeview", height=5)
        for col, hdr, w in zip(cols, hdrs, widths):
            self._tree.heading(col, text=hdr)
            self._tree.column(col, width=w, anchor="center")
        sb = ttk.Scrollbar(card, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=(0, 10))
        sb.pack(side="right", fill="y", pady=(0, 10), padx=(0, 4))

    def _build_log(self, parent):
        card = self._section(parent, "LOG OUTPUT")
        self._log_txt = tk.Text(card, font=("Consolas", 9), bg=CARD, fg=TEXT,
                                 insertbackground=TEXT, relief="flat",
                                 wrap="word", highlightthickness=0,
                                 state="disabled")
        sb = tk.Scrollbar(card, command=self._log_txt.yview)
        self._log_txt.configure(yscrollcommand=sb.set)
        self._log_txt.tag_config("INFO",    foreground=TEXT)
        self._log_txt.tag_config("WARNING", foreground=YELLOW)
        self._log_txt.tag_config("ERROR",   foreground=RED)
        self._log_txt.pack(side="left", fill="both", expand=True,
                            padx=(10, 0), pady=(0, 10))
        sb.pack(side="right", fill="y", pady=(0, 10), padx=(0, 4))

    # ── HELPERS ─────────────────────────────────────────────────────────────

    def _section(self, parent: tk.Widget, title: str) -> tk.Frame:
        wrapper = tk.Frame(parent, bg=BG)
        wrapper.pack(fill="both", expand=True, pady=(0, 8))
        hdr = tk.Frame(wrapper, bg=BG)
        hdr.pack(fill="x", pady=(0, 4))
        tk.Label(hdr, text=f"  {title}", font=("Consolas", 8, "bold"),
                 fg=TEXTDIM, bg=BG).pack(side="left")
        tk.Frame(hdr, bg=BORDER, height=1).pack(side="left", fill="x",
                                                 expand=True, padx=8, pady=6)
        body = tk.Frame(wrapper, bg=CARD,
                        highlightthickness=1, highlightbackground=BORDER)
        body.pack(fill="both", expand=True)
        return body

    @staticmethod
    def _btn(parent, text, bg, fg, cmd, state="normal",
             font=("Consolas", 10, "bold")) -> tk.Button:
        return tk.Button(parent, text=text, font=font, bg=bg, fg=fg,
                         relief="flat", padx=14, pady=6, cursor="hand2",
                         command=cmd, state=state, activebackground=bg,
                         activeforeground=fg)

    # ── ACTIONS ─────────────────────────────────────────────────────────────

    def _start(self):
        if self._running:
            return
        self._running = True
        self._bot = BotThread(self._q)
        self._bot.start()

    def _stop(self):
        if self._bot:
            self._bot.stop()
        self._running = False

    def _cancel_all(self):
        def _do():
            try:
                om = OrderManager()
                om.cancel_all()
                self._q.put(("log", "INFO",
                             f"{datetime.now().strftime('%H:%M:%S')}  All orders cancelled."))
            except Exception as exc:
                self._q.put(("log", "ERROR",
                             f"{datetime.now().strftime('%H:%M:%S')}  Cancel all failed: {exc}"))
        threading.Thread(target=_do, daemon=True).start()

    def _apply_config(self):
        errors = []
        for attr, var in self._cfg_vars.items():
            try:
                setattr(config, attr, float(var.get()))
            except ValueError:
                errors.append(attr)
        if errors:
            self._write_log("ERROR",
                f"{datetime.now().strftime('%H:%M:%S')}  Bad values: {', '.join(errors)}")
        else:
            self._write_log("INFO",
                f"{datetime.now().strftime('%H:%M:%S')}  Config applied.")

    def _refresh_balance(self):
        def _do():
            try:
                config.require_live_credentials()
                from py_clob_client_v2 import ClobClient
                client = ClobClient(config.CLOB_HOST, key=config.PRIVATE_KEY,
                                    chain_id=137, signature_type=1,
                                    funder=config.POLY_MARKET_ADDRESS)
                client.set_api_creds(client.create_or_derive_api_key())
                bal  = client.get_balance_allowance()
                usdc = float(bal.get("balance", 0)) / 1e6
                self._q.put(("balance", usdc))
            except Exception as exc:
                self._q.put(("log", "ERROR",
                             f"{datetime.now().strftime('%H:%M:%S')}  Balance error: {exc}"))
        threading.Thread(target=_do, daemon=True).start()

    def _open_backtest(self):
        BacktestWindow(self.root)

    def _open_paper_trade(self):
        try:
            PaperTradeGUI(self.root)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            tk.messagebox.showerror("Paper Trade Error", str(exc))

    def _update_account_balance(self, cash=None, inv=None, equity=None,
                                 unrealized=None, realized=None):
        """Update the Account Balance panel labels."""
        def fmt(v, prefix="$"):
            if v is None: return "—"
            sign = "+" if v > 0 else ""
            return f"{prefix}{v:.2f}" if prefix == "$" else f"{sign}${v:.4f}"

        if cash      is not None: self._lbl_acct_cash.config(text=f"${cash:.2f}")
        if inv       is not None: self._lbl_acct_inv.config(text=f"${inv:.2f}")
        if equity    is not None: self._lbl_acct_equity.config(text=f"${equity:.2f}")
        if unrealized is not None:
            color = GREEN if unrealized >= 0 else RED
            sign  = "+" if unrealized >= 0 else ""
            self._lbl_acct_unreal.config(
                text=f"{sign}${unrealized:.4f}", fg=color)
        if realized is not None:
            color = GREEN if realized >= 0 else RED
            sign  = "+" if realized >= 0 else ""
            self._lbl_acct_real.config(
                text=f"{sign}${realized:.4f}", fg=color)

    def _set_status(self, state: str):
        if state == "running":
            self._dot.config(fg=GREEN)
            self._lbl_status.config(text="RUNNING", fg=GREEN)
            self._btn_start.config(bg=BORDER, fg=TEXTDIM, state="disabled")
            self._btn_stop.config(bg=RED, fg="#fff", state="normal")
        else:
            self._dot.config(fg=RED)
            self._lbl_status.config(text="STOPPED", fg=RED)
            self._btn_start.config(bg=GREEN, fg="#000", state="normal")
            self._btn_stop.config(bg=BORDER, fg=TEXTDIM, state="disabled")
            self._running = False

    # ── QUEUE DRAIN ─────────────────────────────────────────────────────────

    def _tick(self):
        self._drain_queue()
        self._update_clock()
        self._update_countdown()
        self.root.after(100, self._tick)

    def _drain_queue(self):
        try:
            while True:
                msg = self._q.get_nowait()
                kind = msg[0]

                if kind == "log":
                    _, level, text = msg
                    self._write_log(level, text)

                elif kind == "status":
                    self._set_status(msg[1])

                elif kind == "book":
                    _, label, bid, ask, fair, quote = msg
                    card = self._cards.get(label)
                    if card:
                        exp = self._per_exp.get(label)
                        card.update(bid, ask, fair, quote, exp)

                elif kind == "orders":
                    _, orders, exposure, token_map = msg
                    self._token_map = token_map
                    self._lbl_exp.config(text=f"${exposure:.2f}")
                    self._lbl_orders_n.config(text=str(len(orders)))
                    self._update_orders_table(orders, token_map)

                elif kind == "pnl":
                    _, pnl, fills = msg
                    color = GREEN if pnl >= 0 else RED
                    sign = "+" if pnl >= 0 else ""
                    self._lbl_pnl.config(text=f"{sign}{pnl:.4f}", fg=color)
                    self._lbl_fills.config(text=str(fills))

                elif kind == "epoch":
                    _, ep, token_map = msg
                    self._token_map  = token_map
                    self._epoch_end  = ep + 300
                    self._lbl_epoch.config(
                        text=f"{datetime.fromtimestamp(ep).strftime('%H:%M')}"
                             f" – {datetime.fromtimestamp(ep+300).strftime('%H:%M')}")

                elif kind == "balance":
                    usdc = msg[1]
                    self._lbl_bal.config(text=f"${usdc:.2f}")
                    self._update_account_balance(cash=usdc)

                elif kind == "acct":
                    # Sent by BotThread with live account snapshot
                    _, cash, inv_val, equity, unreal, realized = msg
                    self._lbl_bal.config(text=f"${cash:.2f}")
                    self._update_account_balance(
                        cash=cash, inv=inv_val, equity=equity,
                        unrealized=unreal, realized=realized)

        except queue.Empty:
            pass

    def _update_orders_table(self, orders: list[TrackedOrder],
                              token_map: dict[str, str]):
        for row in self._tree.get_children():
            self._tree.delete(row)
        rev = {v: k for k, v in token_map.items()}
        for o in orders:
            label = rev.get(o.token_id, o.token_id[:12] + "…")
            tag   = "buy" if o.side == "BUY" else "sell"
            self._tree.insert("", "end", values=(
                label, o.side,
                f"{o.price:.4f}", f"{o.size:.2f}",
                "FILL-SELL" if o.is_fill_sell else "QUOTE",
                o.order_id,
            ), tags=(tag,))
        self._tree.tag_configure("buy",  foreground=GREEN)
        self._tree.tag_configure("sell", foreground=RED)

    def _update_clock(self):
        self._lbl_clock.config(text=datetime.now().strftime("%H:%M:%S"))

    def _update_countdown(self):
        if self._epoch_end:
            rem = max(0, self._epoch_end - int(time.time()))
            m, s = divmod(rem, 60)
            color = RED if rem < 30 else YELLOW if rem < 60 else GREEN
            self._lbl_left.config(text=f"{m}:{s:02d}", fg=color)

    def _write_log(self, level: str, text: str):
        self._log_txt.config(state="normal")
        tag = level if level in ("WARNING", "ERROR") else "INFO"
        self._log_txt.insert("end", text + "\n", tag)
        # Trim to last 500 lines
        n = int(self._log_txt.index("end-1c").split(".")[0])
        if n > 500:
            self._log_txt.delete("1.0", f"{n-500}.0")
        self._log_txt.see("end")
        self._log_txt.config(state="disabled")


# ════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    root = tk.Tk()
    root.geometry("1300x820")
    app = App(root)

    def _on_close():
        if app._bot:
            app._bot.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _on_close)
    root.mainloop()
