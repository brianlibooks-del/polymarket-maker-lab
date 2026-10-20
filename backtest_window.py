"""
backtest_window.py
==================
Backtest UI: tk.Toplevel that runs independently of the live-trading window.
"""

from __future__ import annotations

import queue
import threading
import time
from datetime import datetime
from typing import Optional

import tkinter as tk
from tkinter import ttk, messagebox

from backtester      import BacktestEngine, BacktestUpdate
from historical_feed import HistoricalFeed, HistoricalMarket
from performance     import PerformanceMetrics, TradeRecord, format_duration

# ── Theme (same palette as gui.py) ───────────────────────────────────────────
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


# ─────────────────────────────────────────────────────────────────────────────
class EquityCurve(tk.Canvas):
    """Resizable canvas that draws an equity curve from (timestamp, balance) pairs."""

    PADDING = 36          # px inside edge
    LABEL_W = 60          # left gutter for y-axis labels

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=CARD, highlightthickness=0, **kw)
        self._pts: list[tuple[int, float]] = []
        self._initial = 0.0
        self.bind("<Configure>", lambda _: self._redraw())

    def reset(self, initial_balance: float):
        self._pts.clear()
        self._initial = initial_balance
        self._redraw()

    def push(self, ts: int, balance: float):
        self._pts.append((ts, balance))
        self._redraw()

    def set_all(self, pts: list[tuple[int, float]]):
        self._pts = list(pts)
        self._redraw()

    def _redraw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10 or h < 10:
            return

        pl = self.LABEL_W
        pr = self.PADDING
        pt = self.PADDING
        pb = self.PADDING

        # Axes
        self.create_line(pl, pt, pl, h - pb, fill=BORDER, width=1)
        self.create_line(pl, h - pb, w - pr, h - pb, fill=BORDER, width=1)

        # Initial balance reference line
        if self._initial > 0:
            pts = self._pts
            lo  = min((b for _, b in pts), default=self._initial) * 0.998
            hi  = max((b for _, b in pts), default=self._initial) * 1.002
            if lo == hi:
                lo, hi = lo * 0.99, hi * 1.01
            rng = hi - lo

            def yx(bal):
                return h - pb - (bal - lo) / rng * (h - pt - pb)

            ref_y = yx(self._initial)
            self.create_line(pl, ref_y, w - pr, ref_y,
                             fill=TEXTDIM, width=1, dash=(4, 4))
            self.create_text(pl - 4, ref_y, text=f"${self._initial:.0f}",
                             fill=TEXTDIM, font=("Consolas", 7), anchor="e")

        if len(self._pts) < 2:
            self.create_text(w // 2, h // 2,
                             text="Waiting for data…",
                             fill=TEXTDIM, font=("Consolas", 10))
            return

        pts = self._pts
        lo  = min(b for _, b in pts) * 0.998
        hi  = max(b for _, b in pts) * 1.002
        if lo == hi:
            lo, hi = lo * 0.99, hi * 1.01
        rng = hi - lo

        ts_lo = pts[0][0]
        ts_hi = pts[-1][0]
        ts_rng = max(ts_hi - ts_lo, 1)

        def xy(ts, bal):
            x = pl + (ts - ts_lo) / ts_rng * (w - pl - pr)
            y = h - pb - (bal - lo) / rng * (h - pt - pb)
            return x, y

        # Y-axis labels (5 ticks)
        for i in range(5):
            bal = lo + i / 4 * rng
            _, y = xy(pts[0][0], bal)
            self.create_text(pl - 4, y, text=f"${bal:.1f}",
                             fill=TEXTDIM, font=("Consolas", 7), anchor="e")

        # Area fill
        coords = [pl, h - pb]
        for ts, bal in pts:
            x, y = xy(ts, bal)
            coords += [x, y]
        coords += [w - pr, h - pb]
        final_color = GREEN if pts[-1][1] >= self._initial else RED
        self.create_polygon(*coords, fill=final_color + "22", outline="")

        # Line
        line_pts = []
        for ts, bal in pts:
            line_pts += list(xy(ts, bal))
        self.create_line(*line_pts, fill=final_color, width=2, smooth=True)


# ─────────────────────────────────────────────────────────────────────────────
class BacktestWindow(tk.Toplevel):
    """
    The full backtest UI. Opens as a child window.
    Does not interact with the live trading thread at all.
    """

    BALANCES = ["$100", "$500", "$1,000", "$5,000", "$10,000"]
    SPEEDS   = list(BacktestEngine.SPEEDS.keys())
    HOURS    = {"1 hour": 1, "4 hours": 4, "12 hours": 12, "24 hours": 24, "48 hours": 48}
    MARKETS  = ["BTC 5M", "ETH 5M", "Both"]

    def __init__(self, parent: tk.Misc):
        super().__init__(parent)
        self.title("Backtest — Polymarket Market Maker")
        self.configure(bg=BG)
        self.geometry("1200x800")
        self.minsize(900, 650)

        self._engine  : Optional[BacktestEngine]  = None
        self._markets : list[HistoricalMarket]    = []
        self._loader  : Optional[threading.Thread] = None
        self._trades  : list[TradeRecord]          = []

        self._build_ui()
        self._tick()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_toolbar()
        pane = tk.PanedWindow(self, orient="horizontal", bg=BG,
                               sashwidth=4, sashrelief="flat")
        pane.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        left  = tk.Frame(pane, bg=BG)
        right = tk.Frame(pane, bg=BG)
        pane.add(left,  minsize=320, width=380)
        pane.add(right, minsize=420)

        self._build_left(left)
        self._build_right(right)

    def _build_toolbar(self):
        bar = tk.Frame(self, bg=CARD2,
                       highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(bar, text="◈  BACKTEST",
                 font=("Consolas", 12, "bold"), fg=PURPLE, bg=CARD2
                 ).pack(side="left", padx=14, pady=8)

        # Status
        self._lbl_status = tk.Label(bar, text="Ready",
                                     font=("Consolas", 9), fg=TEXTDIM, bg=CARD2)
        self._lbl_status.pack(side="left", padx=10)

        # Progress bar (right side)
        pf = tk.Frame(bar, bg=CARD2)
        pf.pack(side="right", padx=14, pady=8)
        tk.Label(pf, text="Progress", font=("Consolas", 8),
                 fg=TEXTDIM, bg=CARD2).pack(side="left")
        self._progress_var = tk.DoubleVar(value=0)
        style = ttk.Style()
        style.configure("BT.Horizontal.TProgressbar",
                         troughcolor=BORDER, background=PURPLE, thickness=12)
        self._progress = ttk.Progressbar(pf, variable=self._progress_var,
                                          maximum=1.0, length=200,
                                          style="BT.Horizontal.TProgressbar")
        self._progress.pack(side="left", padx=8)

    def _build_left(self, parent):
        # ── Setup panel ──────────────────────────────────────────────────
        setup = self._section(parent, "SETUP")

        def row(frame, lbl):
            r = tk.Frame(frame, bg=CARD)
            r.pack(fill="x", padx=10, pady=3)
            tk.Label(r, text=lbl, font=("Consolas", 8),
                     fg=TEXTDIM, bg=CARD).pack(anchor="w")
            return r

        r1 = row(setup, "Market")
        self._mkt_var = tk.StringVar(value="Both")
        for m in self.MARKETS:
            tk.Radiobutton(r1, text=m, variable=self._mkt_var, value=m,
                           font=("Consolas", 9), fg=TEXT, bg=CARD,
                           selectcolor=CARD2, activebackground=CARD,
                           activeforeground=TEXT).pack(side="left", padx=4)

        r2 = row(setup, "Look-back window")
        self._hours_var = tk.StringVar(value="4 hours")
        opt = ttk.Combobox(r2, textvariable=self._hours_var,
                           values=list(self.HOURS.keys()),
                           state="readonly", width=14,
                           font=("Consolas", 9))
        opt.pack(anchor="w", pady=2)
        self._style_combo(opt)

        r3 = row(setup, "Initial balance")
        self._bal_var = tk.StringVar(value="$1,000")
        opt2 = ttk.Combobox(r3, textvariable=self._bal_var,
                            values=self.BALANCES, state="readonly",
                            width=14, font=("Consolas", 9))
        opt2.pack(anchor="w", pady=2)
        self._style_combo(opt2)

        r4 = row(setup, "Playback speed")
        self._speed_var = tk.StringVar(value="10x")
        for sp in self.SPEEDS:
            tk.Radiobutton(r4, text=sp, variable=self._speed_var, value=sp,
                           font=("Consolas", 9), fg=TEXT, bg=CARD,
                           selectcolor=CARD2, activebackground=CARD,
                           activeforeground=TEXT).pack(side="left", padx=2)

        r5 = row(setup, "Queue position (fill realism)")
        qf = tk.Frame(r5, bg=CARD)
        qf.pack(fill="x", pady=2)
        tk.Label(qf, text="Optimistic", font=("Consolas", 8),
                 fg=TEXTDIM, bg=CARD).pack(side="left")
        self._queue_var = tk.DoubleVar(value=0.5)
        tk.Scale(qf, from_=0.0, to=1.0, resolution=0.05,
                 orient="horizontal", variable=self._queue_var,
                 bg=CARD, fg=TEXT, troughcolor=CARD2,
                 highlightthickness=0, length=140).pack(side="left", padx=4)
        tk.Label(qf, text="Pessimistic", font=("Consolas", 8),
                 fg=TEXTDIM, bg=CARD).pack(side="left")

        # Load + controls row
        ctrl = tk.Frame(setup, bg=CARD)
        ctrl.pack(fill="x", padx=10, pady=(6, 10))

        self._btn_load   = self._btn(ctrl, "⬇  LOAD MARKETS", BLUE,    "#fff", self._load_markets)
        self._btn_start  = self._btn(ctrl, "▶  START",         GREEN,   "#000", self._start,  state="disabled")
        self._btn_pause  = self._btn(ctrl, "⏸  PAUSE",         YELLOW,  "#000", self._pause,  state="disabled")
        self._btn_resume = self._btn(ctrl, "▶  RESUME",        GREEN,   "#000", self._resume, state="disabled")
        self._btn_stop   = self._btn(ctrl, "■  STOP",          RED,     "#fff", self._stop,   state="disabled")
        self._btn_replay = self._btn(ctrl, "↺  REPLAY",        PURPLE,  "#fff", self._replay, state="disabled")

        for b in (self._btn_load, self._btn_start, self._btn_pause,
                  self._btn_resume, self._btn_stop, self._btn_replay):
            b.pack(fill="x", pady=2)

        # ── Performance metrics ───────────────────────────────────────────
        perf = self._section(parent, "PERFORMANCE")
        self._perf_labels: dict[str, tk.Label] = {}
        metrics = [
            ("Starting Balance", "initial_balance", GREEN),
            ("Ending Balance",   "final_balance",   GREEN),
            ("Net P&L",          "net_pnl",         GREEN),
            ("Total Return",     "total_return_pct",YELLOW),
            ("Round Trips",      "num_trades",      TEXT),
            ("Buys Executed",    "num_buys",        TEXT),
            ("Win Rate",         "win_rate",        GREEN),
            ("Avg Profit",       "avg_profit",      GREEN),
            ("Avg Hold Time",    "avg_hold_secs",   TEXT),
            ("Max Drawdown",     "max_drawdown",    RED),
            ("Max Position",     "max_position",    PURPLE),
        ]
        for label, key, color in metrics:
            row_ = tk.Frame(perf, bg=CARD)
            row_.pack(fill="x", padx=10, pady=1)
            tk.Label(row_, text=label, font=("Consolas", 8),
                     fg=TEXTDIM, bg=CARD).pack(side="left")
            lbl = tk.Label(row_, text="—", font=("Consolas", 9, "bold"),
                           fg=color, bg=CARD)
            lbl.pack(side="right")
            self._perf_labels[key] = lbl

    def _build_right(self, parent):
        # ── Equity curve ─────────────────────────────────────────────────
        ec_frame = self._section(parent, "EQUITY CURVE")
        self._equity_curve = EquityCurve(ec_frame, height=200)
        self._equity_curve.pack(fill="both", expand=True,
                                padx=10, pady=(0, 10))

        # ── Trade log ────────────────────────────────────────────────────
        log_frame = self._section(parent, "TRADE LOG")
        cols   = ("time", "side", "market", "price", "qty", "pnl", "balance")
        hdrs   = ("TIME", "SIDE", "MARKET", "PRICE", "SIZE ($)", "P&L", "BALANCE")
        widths = [80, 50, 80, 70, 70, 80, 90]

        style = ttk.Style()
        style.configure("BT.Treeview",
                         background=CARD, foreground=TEXT,
                         fieldbackground=CARD, rowheight=22,
                         font=("Consolas", 8))
        style.configure("BT.Treeview.Heading",
                         background=CARD2, foreground=TEXTDIM,
                         font=("Consolas", 8, "bold"), relief="flat")
        style.map("BT.Treeview", background=[("selected", CARD2)])

        self._trade_tree = ttk.Treeview(log_frame, columns=cols,
                                         show="headings",
                                         style="BT.Treeview", height=12)
        for col, hdr, w in zip(cols, hdrs, widths):
            self._trade_tree.heading(col, text=hdr)
            self._trade_tree.column(col, width=w, anchor="center")

        sb = ttk.Scrollbar(log_frame, orient="vertical",
                           command=self._trade_tree.yview)
        self._trade_tree.configure(yscrollcommand=sb.set)
        self._trade_tree.pack(side="left", fill="both", expand=True,
                               padx=(10, 0), pady=(0, 10))
        sb.pack(side="right", fill="y", pady=(0, 10), padx=(0, 4))

        self._trade_tree.tag_configure("buy",  foreground=GREEN)
        self._trade_tree.tag_configure("sell", foreground=RED)
        self._trade_tree.tag_configure("win",  foreground=GREEN)
        self._trade_tree.tag_configure("loss", foreground=RED)

    # ── Controls ─────────────────────────────────────────────────────────────

    def _load_markets(self):
        self._set_status("Loading market list…")
        self._btn_load.config(state="disabled")

        def _do():
            try:
                hours  = self.HOURS[self._hours_var.get()]
                label  = self._mkt_var.get()
                feed   = HistoricalFeed()

                def prog(pct, msg):
                    self._set_status(msg)

                all_markets = feed.list_recent_markets(
                    hours_back=hours, progress_cb=prog
                )
                if label != "Both":
                    target = "BTC_5M" if "BTC" in label else "ETH_5M"
                    all_markets = [m for m in all_markets if m.label == target]

                self._markets = all_markets
                n = len(all_markets)
                if n == 0:
                    self._set_status("No markets found – try a different window.")
                    self.after(0, lambda: self._btn_load.config(state="normal"))
                else:
                    self._set_status(
                        f"Loaded {n} market(s) "
                        f"({self._markets[0].display_name if n else ''} … )")
                    self.after(0, lambda: self._btn_start.config(state="normal"))
                    self.after(0, lambda: self._btn_load.config(state="normal"))
            except Exception as exc:
                self._set_status(f"Error loading markets: {exc}")
                self.after(0, lambda: self._btn_load.config(state="normal"))

        threading.Thread(target=_do, daemon=True).start()

    def _start(self):
        if not self._markets:
            messagebox.showwarning("No markets", "Click 'Load Markets' first.",
                                   parent=self)
            return

        initial_bal = float(
            self._bal_var.get().replace("$", "").replace(",", "")
        )

        self._equity_curve.reset(initial_bal)
        self._clear_trades()
        self._clear_metrics()
        self._trades.clear()

        self._engine = BacktestEngine(
            markets         = self._markets,
            initial_balance = initial_bal,
            speed           = self._speed_var.get(),
            queue_position  = self._queue_var.get(),
        )
        self._engine.start()

        self._btn_start.config(state="disabled")
        self._btn_pause.config(state="normal")
        self._btn_stop.config(state="normal")
        self._btn_replay.config(state="disabled")
        self._set_status("Running backtest…")

    def _pause(self):
        if self._engine:
            self._engine.pause()
        self._btn_pause.config(state="disabled")
        self._btn_resume.config(state="normal")

    def _resume(self):
        if self._engine:
            self._engine.resume()
        self._btn_pause.config(state="normal")
        self._btn_resume.config(state="disabled")

    def _stop(self):
        if self._engine:
            self._engine.stop()
        self._btn_pause.config(state="disabled")
        self._btn_resume.config(state="disabled")
        self._btn_stop.config(state="disabled")
        self._btn_replay.config(state="normal")
        self._btn_start.config(state="normal")
        self._set_status("Stopped.")

    def _replay(self):
        """Replay the same markets with the same settings."""
        self._trades.clear()
        self._clear_trades()
        self._clear_metrics()
        self._btn_replay.config(state="disabled")
        self._start()

    # ── Queue drain (runs on tkinter main-loop thread via after()) ────────────

    def _tick(self):
        if self._engine:
            self._drain_engine_queue()
        self.after(80, self._tick)

    def _drain_engine_queue(self):
        if not self._engine:
            return
        try:
            while True:
                msg: BacktestUpdate = self._engine.out_queue.get_nowait()
                self._handle_msg(msg)
        except queue.Empty:
            pass

    def _handle_msg(self, msg: BacktestUpdate):
        if msg.kind == "status":
            self._set_status(msg.data.get("msg", ""))

        elif msg.kind == "tick":
            d = msg.data
            self._progress_var.set(d.get("progress", 0))
            equity = d.get("equity", 0)
            ts     = d.get("ts", 0)
            self._equity_curve.push(ts, equity)
            self._set_status(
                f"Replaying tick {d.get('idx',0)+1}/{d.get('total',0)} | "
                f"equity=${equity:.2f} | open={d.get('open_orders',0)}")

        elif msg.kind == "fill":
            d = msg.data
            self._add_trade_row_from_fill(d)

        elif msg.kind == "done":
            self._progress_var.set(1.0)
            metrics: PerformanceMetrics = msg.data["metrics"]
            trades: list[TradeRecord]   = msg.data["trades"]
            self._trades = trades
            self._equity_curve.set_all(metrics.equity_curve)
            self._show_metrics(metrics)
            self._rebuild_trade_log(trades)
            self._set_status(
                f"Backtest complete — {metrics.num_trades} round trips, "
                f"net P&L ${metrics.net_pnl:+.4f}")
            self._btn_start.config(state="normal")
            self._btn_pause.config(state="disabled")
            self._btn_stop.config(state="disabled")
            self._btn_replay.config(state="normal")

        elif msg.kind == "error":
            err = msg.data.get("msg", "Unknown error")
            self._set_status(f"ERROR: {err}")
            messagebox.showerror("Backtest Error", err, parent=self)
            self._btn_start.config(state="normal")
            self._btn_pause.config(state="disabled")
            self._btn_stop.config(state="disabled")
            self._btn_replay.config(state="disabled")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _set_status(self, msg: str):
        self._lbl_status.config(text=msg)

    def _add_trade_row_from_fill(self, d: dict):
        ts      = d.get("ts", 0)
        side    = d.get("side", "")
        label   = d.get("label", "")
        price   = d.get("price", 0.0)
        size    = d.get("size", 0.0)
        pnl     = d.get("pnl", None)
        settle  = d.get("settle", "")
        dt      = datetime.fromtimestamp(ts).strftime("%H:%M:%S")
        pnl_s   = f"{pnl:+.4f}" if pnl is not None else "—"
        side_lbl = f"SETTLE-{settle}" if settle else side
        tag     = "buy" if side == "BUY" else ("win" if (pnl or 0) > 0 else "loss")
        self._trade_tree.insert("", 0, values=(
            dt, side_lbl, label,
            f"{price:.4f}", f"{size:.2f}",
            pnl_s, "—",
        ), tags=(tag,))

    def _rebuild_trade_log(self, trades: list[TradeRecord]):
        self._clear_trades()
        for t in reversed(trades):
            dt    = datetime.fromtimestamp(t.timestamp).strftime("%H:%M:%S")
            pnl_s = f"{t.pnl:+.4f}" if t.side == "SELL" else "—"
            tag   = "buy" if t.side == "BUY" else ("win" if t.pnl > 0 else "loss")
            self._trade_tree.insert("", "end", values=(
                dt, t.side, t.label,
                f"{t.price:.4f}", f"{t.size:.2f}",
                pnl_s, f"${t.balance:.2f}",
            ), tags=(tag,))

    def _show_metrics(self, m: PerformanceMetrics):
        def lbl(key): return self._perf_labels.get(key)

        lbl("initial_balance").config(text=f"${m.initial_balance:.2f}")
        lbl("final_balance").config(
            text=f"${m.final_balance:.2f}",
            fg=GREEN if m.final_balance >= m.initial_balance else RED)
        lbl("net_pnl").config(
            text=f"${m.net_pnl:+.4f}",
            fg=GREEN if m.net_pnl >= 0 else RED)
        lbl("total_return_pct").config(
            text=f"{m.total_return_pct:+.2f}%",
            fg=GREEN if m.total_return_pct >= 0 else RED)
        lbl("num_trades").config(text=str(m.num_trades))
        lbl("num_buys").config(text=str(m.num_buys))
        lbl("win_rate").config(
            text=f"{m.win_rate:.1f}%  ({m.num_wins}W / {m.num_losses}L)",
            fg=GREEN if m.win_rate >= 50 else RED)
        lbl("avg_profit").config(
            text=f"${m.avg_profit:+.4f}",
            fg=GREEN if m.avg_profit >= 0 else RED)
        lbl("avg_hold_secs").config(text=format_duration(m.avg_hold_secs))
        lbl("max_drawdown").config(
            text=f"{m.max_drawdown:.2f}%",
            fg=RED if m.max_drawdown > 5 else YELLOW)
        lbl("max_position").config(text=f"${m.max_position:.2f}")

    def _clear_metrics(self):
        for lbl in self._perf_labels.values():
            lbl.config(text="—", fg=TEXT)

    def _clear_trades(self):
        for row in self._trade_tree.get_children():
            self._trade_tree.delete(row)

    # ── Reusable widgets ─────────────────────────────────────────────────────

    @staticmethod
    def _section(parent: tk.Widget, title: str) -> tk.Frame:
        wrapper = tk.Frame(parent, bg=BG)
        wrapper.pack(fill="both", expand=True, pady=(0, 8))
        hdr = tk.Frame(wrapper, bg=BG)
        hdr.pack(fill="x", pady=(0, 4))
        tk.Label(hdr, text=f"  {title}", font=("Consolas", 8, "bold"),
                 fg=TEXTDIM, bg=BG).pack(side="left")
        tk.Frame(hdr, bg=BORDER, height=1).pack(
            side="left", fill="x", expand=True, padx=8, pady=6)
        body = tk.Frame(wrapper, bg=CARD,
                        highlightthickness=1, highlightbackground=BORDER)
        body.pack(fill="both", expand=True)
        return body

    @staticmethod
    def _btn(parent, text, bg, fg, cmd, state="normal") -> tk.Button:
        return tk.Button(
            parent, text=text, font=("Consolas", 9, "bold"),
            bg=bg, fg=fg, relief="flat", padx=10, pady=5,
            cursor="hand2", command=cmd, state=state,
            activebackground=bg, activeforeground=fg,
        )

    @staticmethod
    def _style_combo(widget):
        """Apply dark theme to a ttk.Combobox."""
        style = ttk.Style()
        style.configure("TCombobox",
                         fieldbackground=CARD2, background=CARD2,
                         foreground=TEXT, selectbackground=CARD2,
                         selectforeground=TEXT)
