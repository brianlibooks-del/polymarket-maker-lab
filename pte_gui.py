"""
pte_gui.py  —  Paper Trading Engine: GUI
=========================================
Tkinter-based dashboard for the paper trading engine.

Layout (three columns)
----------------------
  LEFT   Portfolio summary + per-token positions
  CENTER Market data: order book snapshots for all four markets
  RIGHT  Open orders table + fill log

Threading model
---------------
The engine runs in a daemon thread; the GUI runs in the main thread.
Communication is one-way: the engine posts EngineUpdate messages on
engine.out_queue and the GUI drains them every 100 ms via tkinter's
after() timer.
"""
from __future__ import annotations

import datetime
import queue
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Optional

import config
from pte_engine import PaperTradeEngine

# ── Colour palette ────────────────────────────────────────────────────────────
_BG      = "#0f1117"
_PANEL   = "#1a1d27"
_BORDER  = "#2a2d3a"
_FG      = "#e0e2f0"
_MUTED   = "#7a7d8d"
_GREEN   = "#00d4aa"
_RED     = "#ff4a6b"
_YELLOW  = "#f0c040"
_BLUE    = "#4a9eff"
_HEADER  = "#252836"

# ── Fonts ─────────────────────────────────────────────────────────────────────
_FONT_MONO  = ("Consolas", 10)
_FONT_BOLD  = ("Segoe UI", 10, "bold")
_FONT_SM    = ("Segoe UI", 9)
_FONT_LG    = ("Segoe UI", 14, "bold")
_FONT_TITLE = ("Segoe UI", 12, "bold")


def _ts(epoch: float) -> str:
    return datetime.datetime.fromtimestamp(epoch).strftime("%H:%M:%S")


def _fmt_pnl(v: float) -> tuple[str, str]:
    """Return (text, colour) for a P&L value."""
    sign = "+" if v >= 0 else ""
    colour = _GREEN if v > 0 else _RED if v < 0 else _MUTED
    return f"{sign}{v:.4f}", colour


class _LabelRow:
    """A key/value label pair in a grid."""

    def __init__(
        self,
        parent: tk.Widget,
        row: int,
        key: str,
        col_offset: int = 0,
        key_width: int = 18,
    ) -> None:
        tk.Label(
            parent, text=key, font=_FONT_SM, fg=_MUTED, bg=_PANEL,
            anchor="w", width=key_width,
        ).grid(row=row, column=col_offset, sticky="w", padx=(8, 2), pady=1)
        self._val = tk.Label(
            parent, text="—", font=_FONT_MONO, fg=_FG, bg=_PANEL, anchor="e",
        )
        self._val.grid(row=row, column=col_offset + 1, sticky="e", padx=(2, 8), pady=1)

    def set(self, text: str, colour: str = _FG) -> None:
        self._val.config(text=text, fg=colour)


class _Section(tk.LabelFrame):
    """Styled LabelFrame used as a panel section."""

    def __init__(self, parent: tk.Widget, title: str, **kw) -> None:
        super().__init__(
            parent,
            text=f" {title} ",
            font=_FONT_BOLD,
            fg=_BLUE,
            bg=_PANEL,
            bd=1,
            relief="flat",
            highlightthickness=1,
            highlightbackground=_BORDER,
            **kw,
        )


# ── Market data widget ────────────────────────────────────────────────────────

class _MarketWidget(tk.Frame):
    """Shows live order book data for one token (e.g. BTC-YES)."""

    def __init__(self, parent: tk.Widget, label: str) -> None:
        super().__init__(parent, bg=_PANEL, bd=0, highlightthickness=1,
                         highlightbackground=_BORDER)

        # Header
        tk.Label(self, text=label, font=_FONT_BOLD, fg=_BLUE, bg=_PANEL
                 ).pack(anchor="w", padx=6, pady=(4, 0))

        # Summary row: bid | mid | ask | spread
        summary = tk.Frame(self, bg=_PANEL)
        summary.pack(fill="x", padx=6, pady=2)

        self._bid    = tk.Label(summary, text="BID —",    font=_FONT_MONO, fg=_GREEN, bg=_PANEL)
        self._mid    = tk.Label(summary, text="MID —",    font=_FONT_MONO, fg=_FG,    bg=_PANEL)
        self._ask    = tk.Label(summary, text="ASK —",    font=_FONT_MONO, fg=_RED,   bg=_PANEL)
        self._spread = tk.Label(summary, text="SPR —",    font=_FONT_MONO, fg=_MUTED, bg=_PANEL)
        for w in (self._bid, self._mid, self._ask, self._spread):
            w.pack(side="left", padx=4)

        # Order book depth
        depth_frame = tk.Frame(self, bg=_PANEL)
        depth_frame.pack(fill="x", padx=6, pady=(0, 4))

        self._ask_rows: list[tuple[tk.Label, tk.Label]] = []
        self._bid_rows: list[tuple[tk.Label, tk.Label]] = []

        for i in range(3):
            p = tk.Label(depth_frame, text="", font=_FONT_MONO, fg=_RED,   bg=_PANEL, width=8, anchor="e")
            s = tk.Label(depth_frame, text="", font=_FONT_MONO, fg=_MUTED, bg=_PANEL, width=8, anchor="e")
            p.grid(row=i, column=0, padx=2)
            s.grid(row=i, column=1, padx=2)
            self._ask_rows.append((p, s))

        sep = tk.Frame(depth_frame, height=1, bg=_BORDER)
        sep.grid(row=3, column=0, columnspan=2, sticky="ew", pady=2)

        for i in range(3):
            p = tk.Label(depth_frame, text="", font=_FONT_MONO, fg=_GREEN, bg=_PANEL, width=8, anchor="e")
            s = tk.Label(depth_frame, text="", font=_FONT_MONO, fg=_MUTED, bg=_PANEL, width=8, anchor="e")
            p.grid(row=4 + i, column=0, padx=2)
            s.grid(row=4 + i, column=1, padx=2)
            self._bid_rows.append((p, s))

    def update(self, d: dict) -> None:
        bb = d.get("best_bid")
        ba = d.get("best_ask")
        mi = d.get("mid")
        sp = d.get("spread")
        self._bid.config(text=f"BID {bb:.4f}" if bb else "BID —")
        self._ask.config(text=f"ASK {ba:.4f}" if ba else "ASK —")
        self._mid.config(text=f"MID {mi:.4f}" if mi else "MID —")
        self._spread.config(text=f"SPR {sp:.4f}" if sp else "SPR —")

        asks = list(reversed(d.get("asks", [])))[:3]
        while len(asks) < 3:
            asks.insert(0, None)
        for i, level in enumerate(asks):
            if level:
                self._ask_rows[i][0].config(text=f"{level[0]:.4f}")
                self._ask_rows[i][1].config(text=f"{level[1]:.2f}")
            else:
                self._ask_rows[i][0].config(text="")
                self._ask_rows[i][1].config(text="")

        bids = d.get("bids", [])[:3]
        while len(bids) < 3:
            bids.append(None)
        for i, level in enumerate(bids):
            if level:
                self._bid_rows[i][0].config(text=f"{level[0]:.4f}")
                self._bid_rows[i][1].config(text=f"{level[1]:.2f}")
            else:
                self._bid_rows[i][0].config(text="")
                self._bid_rows[i][1].config(text="")


# ── Main GUI window ───────────────────────────────────────────────────────────

class PaperTradeGUI(tk.Toplevel):
    """
    Paper trading dashboard.

    Designed as a tk.Toplevel so it can be opened from the main GUI's
    'PAPER TRADE' button.  Can also be run standalone via main().
    """

    def __init__(self, parent: Optional[tk.Misc] = None) -> None:
        super().__init__(parent)
        self.title("Polymarket Paper Trader  v2")
        self.configure(bg=_BG)
        self.resizable(True, True)
        self.geometry("1280x860")

        self._engine   : Optional[PaperTradeEngine] = None
        self._poll_id  : Optional[str] = None

        # Internal state caches
        self._books    : dict[str, dict]  = {}
        self._positions: dict[str, dict]  = {}
        self._fill_rows: list[str]        = []
        self._known_orders: set[str]      = set()

        self._build_ui()
        self._apply_treeview_style()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Auto-start the engine as soon as the window appears
        self.after(100, self._on_start)

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # ── Top toolbar ───────────────────────────────────────────────────────
        toolbar = tk.Frame(self, bg=_HEADER, height=44)
        toolbar.pack(fill="x")
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text="⬡ Polymarket Paper Trader",
                 font=_FONT_LG, fg=_BLUE, bg=_HEADER
                 ).pack(side="left", padx=12, pady=6)

        self._status_label = tk.Label(
            toolbar, text="Idle", font=_FONT_SM, fg=_MUTED, bg=_HEADER
        )
        self._status_label.pack(side="left", padx=20)

        self._countdown = tk.Label(
            toolbar, text="", font=_FONT_MONO, fg=_YELLOW, bg=_HEADER
        )
        self._countdown.pack(side="left", padx=8)

        btn_frame = tk.Frame(toolbar, bg=_HEADER)
        btn_frame.pack(side="right", padx=10)

        self._start_btn = tk.Button(
            btn_frame, text="  START  ", font=_FONT_BOLD,
            bg=_GREEN, fg="#000", activebackground="#00b090",
            relief="flat", padx=8, pady=4, cursor="hand2",
            command=self._on_start,
        )
        self._start_btn.pack(side="left", padx=4, pady=6)

        self._stop_btn = tk.Button(
            btn_frame, text="  STOP  ", font=_FONT_BOLD,
            bg=_RED, fg="#fff", activebackground="#cc3355",
            relief="flat", padx=8, pady=4, cursor="hand2",
            state="disabled", command=self._on_stop,
        )
        self._stop_btn.pack(side="left", padx=4, pady=6)

        # ── Main three-column layout ──────────────────────────────────────────
        main = tk.Frame(self, bg=_BG)
        main.pack(fill="both", expand=True, padx=6, pady=6)
        main.columnconfigure(0, weight=1, minsize=220)
        main.columnconfigure(1, weight=2, minsize=380)
        main.columnconfigure(2, weight=2, minsize=360)
        main.rowconfigure(0, weight=1)

        left   = tk.Frame(main, bg=_BG)
        center = tk.Frame(main, bg=_BG)
        right  = tk.Frame(main, bg=_BG)
        left  .grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        center.grid(row=0, column=1, sticky="nsew", padx=(0, 4))
        right .grid(row=0, column=2, sticky="nsew")

        self._build_left(left)
        self._build_center(center)
        self._build_right(right)

    def _build_left(self, parent: tk.Frame) -> None:
        # ── Parameters panel ──────────────────────────────────────────────────
        param_sec = _Section(parent, "PARAMETERS")
        param_sec.pack(fill="x", pady=(0, 6))

        _params = [
            ("Initial Cash",         "INITIAL_CASH",        "float"),
            ("Order Size (shares)",  "ORDER_SIZE_SHARES",   "float"),
            ("Quote Offset",         "QUOTE_OFFSET",        "float"),
            ("Level Spacing",        "LEVEL_SPACING",       "float"),
            ("Quote Levels",         "QUOTE_LEVELS",        "int"),
            ("Requote Threshold",    "REQUOTE_THRESHOLD",   "float"),
            ("Quote Interval (s)",   "QUOTE_INTERVAL",      "float"),
        ]

        self._param_vars: dict[str, tuple[tk.StringVar, str]] = {}
        for i, (label, attr, kind) in enumerate(_params):
            tk.Label(param_sec, text=label, font=_FONT_SM, fg=_MUTED, bg=_PANEL,
                     anchor="w", width=20,
                     ).grid(row=i, column=0, sticky="w", padx=(8, 2), pady=2)
            var = tk.StringVar(value=str(getattr(config, attr)))
            ent = tk.Entry(param_sec, textvariable=var, font=_FONT_MONO,
                           bg=_BG, fg=_FG, insertbackground=_FG,
                           relief="flat", width=10,
                           highlightthickness=1, highlightbackground=_BORDER,
                           highlightcolor=_BLUE)
            ent.grid(row=i, column=1, sticky="w", padx=(2, 8), pady=2)
            self._param_vars[attr] = (var, kind)

        apply_btn = tk.Button(
            param_sec, text="  APPLY CHANGES  ", font=_FONT_BOLD,
            bg=_BLUE, fg="#000", activebackground="#2a7acc",
            relief="flat", padx=6, pady=3, cursor="hand2",
            command=self._apply_params,
        )
        apply_btn.grid(row=len(_params), column=0, columnspan=2,
                       sticky="ew", padx=8, pady=(4, 6))

        # Portfolio summary
        port_sec = _Section(parent, "PORTFOLIO")
        port_sec.pack(fill="x", pady=(0, 6))

        self._r_cash       = _LabelRow(port_sec, 0, "Cash")
        self._r_equity     = _LabelRow(port_sec, 1, "Total Equity")
        self._r_inv_val    = _LabelRow(port_sec, 2, "Inventory Value")
        self._r_realized   = _LabelRow(port_sec, 3, "Realized P&L")
        self._r_unrealized = _LabelRow(port_sec, 4, "Unrealized P&L")
        self._r_orders     = _LabelRow(port_sec, 5, "Open Orders")

        # Per-token positions
        pos_sec = _Section(parent, "POSITIONS")
        pos_sec.pack(fill="both", expand=True)

        cols = ("outcome", "shares", "avg", "mktval", "upnl")
        self._pos_tree = ttk.Treeview(
            pos_sec, columns=cols, show="headings", height=8
        )
        hdrs = {
            "outcome": ("Market",   90, "w"),
            "shares" : ("Shares",   60, "e"),
            "avg"    : ("Avg $",    65, "e"),
            "mktval" : ("Mkt Val",  70, "e"),
            "upnl"   : ("Unreal.",  70, "e"),
        }
        for col, (txt, w, anc) in hdrs.items():
            self._pos_tree.heading(col, text=txt, anchor=anc)
            self._pos_tree.column(col, width=w, anchor=anc)

        pos_scroll = ttk.Scrollbar(pos_sec, orient="vertical",
                                   command=self._pos_tree.yview)
        self._pos_tree.configure(yscrollcommand=pos_scroll.set)
        self._pos_tree.pack(side="left", fill="both", expand=True)
        pos_scroll.pack(side="right", fill="y")

    def _build_center(self, parent: tk.Frame) -> None:
        mkt_sec = _Section(parent, "MARKET DATA")
        mkt_sec.pack(fill="both", expand=True)

        grid = tk.Frame(mkt_sec, bg=_PANEL)
        grid.pack(fill="both", expand=True, padx=4, pady=4)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        self._market_widgets: dict[str, _MarketWidget] = {}
        for label in ("BTC_5M-YES", "BTC_5M-NO", "ETH_5M-YES", "ETH_5M-NO"):
            row = 0 if "BTC" in label else 1
            col = 0 if "YES" in label else 1
            w = _MarketWidget(grid, label)
            w.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
            self._market_widgets[label] = w

    def _build_right(self, parent: tk.Frame) -> None:
        right_top    = tk.Frame(parent, bg=_BG)
        right_bottom = tk.Frame(parent, bg=_BG)
        right_top.pack(fill="both", expand=True, pady=(0, 4))
        right_bottom.pack(fill="both", expand=True)

        # ── Open Orders ───────────────────────────────────────────────────────
        ord_sec = _Section(right_top, "OPEN ORDERS")
        ord_sec.pack(fill="both", expand=True)

        ord_cols = ("market", "side", "price", "shares", "queue", "time")
        self._ord_tree = ttk.Treeview(
            ord_sec, columns=ord_cols, show="headings", height=6
        )
        ord_hdrs = {
            "market": ("Market",  120, "w"),
            "side"  : ("Side",     45, "center"),
            "price" : ("Price",    60, "e"),
            "shares": ("Qty",      55, "e"),
            "queue" : ("Queue",    55, "e"),
            "time"  : ("Time",     70, "center"),
        }
        for col, (txt, w, anc) in ord_hdrs.items():
            self._ord_tree.heading(col, text=txt, anchor=anc)
            self._ord_tree.column(col, width=w, anchor=anc)

        ord_scroll = ttk.Scrollbar(ord_sec, orient="vertical",
                                   command=self._ord_tree.yview)
        self._ord_tree.configure(yscrollcommand=ord_scroll.set)
        self._ord_tree.pack(side="left", fill="both", expand=True)
        ord_scroll.pack(side="right", fill="y")

        self._ord_tree.tag_configure("buy",  foreground=_GREEN)
        self._ord_tree.tag_configure("sell", foreground=_RED)

        # ── Fill Log ──────────────────────────────────────────────────────────
        fill_sec = _Section(right_bottom, "FILL LOG")
        fill_sec.pack(fill="both", expand=True)

        fill_cols = ("time", "market", "side", "price", "shares", "usdc", "pnl")
        self._fill_tree = ttk.Treeview(
            fill_sec, columns=fill_cols, show="headings", height=8
        )
        fill_hdrs = {
            "time"  : ("Time",    68, "center"),
            "market": ("Market",  108, "w"),
            "side"  : ("Side",     40, "center"),
            "price" : ("Price",    58, "e"),
            "shares": ("Qty",      50, "e"),
            "usdc"  : ("USDC",     60, "e"),
            "pnl"   : ("Realized", 72, "e"),
        }
        for col, (txt, w, anc) in fill_hdrs.items():
            self._fill_tree.heading(col, text=txt, anchor=anc)
            self._fill_tree.column(col, width=w, anchor=anc)

        fill_scroll = ttk.Scrollbar(fill_sec, orient="vertical",
                                    command=self._fill_tree.yview)
        self._fill_tree.configure(yscrollcommand=fill_scroll.set)
        self._fill_tree.pack(side="left", fill="both", expand=True)
        fill_scroll.pack(side="right", fill="y")

        self._fill_tree.tag_configure("buy",  foreground=_GREEN)
        self._fill_tree.tag_configure("sell", foreground=_RED)
        self._fill_tree.tag_configure("gain", foreground=_GREEN)
        self._fill_tree.tag_configure("loss", foreground=_RED)

    def _apply_treeview_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview",
                        background=_PANEL, foreground=_FG,
                        fieldbackground=_PANEL, rowheight=22,
                        font=_FONT_MONO)
        style.configure("Treeview.Heading",
                        background=_HEADER, foreground=_MUTED,
                        font=_FONT_SM, relief="flat")
        style.map("Treeview",
                  background=[("selected", _BORDER)],
                  foreground=[("selected", _FG)])
        style.configure("Vertical.TScrollbar",
                        troughcolor=_PANEL, background=_BORDER)

    # ── Parameter application ─────────────────────────────────────────────────

    def _apply_params(self) -> None:
        """Read entry fields, validate, write to config, restart engine."""
        errors = []
        new_vals: dict[str, object] = {}
        for attr, (var, kind) in self._param_vars.items():
            raw = var.get().strip()
            try:
                val = int(raw) if kind == "int" else float(raw)
                if val <= 0:
                    raise ValueError("must be > 0")
                new_vals[attr] = val
            except ValueError as exc:
                errors.append(f"{attr}: {exc}")

        if errors:
            tk.messagebox.showerror("Invalid Parameters", "\n".join(errors), parent=self)
            return

        cash_changed = new_vals.get("INITIAL_CASH") != config.INITIAL_CASH

        for attr, val in new_vals.items():
            setattr(config, attr, val)

        # Restart engine so new INITIAL_CASH and all params take effect
        was_running = self._engine and self._engine.is_alive()
        if was_running or cash_changed:
            self._on_stop()
            self._on_start()
        else:
            self._status_label.config(text="Params updated", fg=_YELLOW)

    # ── Engine lifecycle ──────────────────────────────────────────────────────

    def _on_start(self) -> None:
        if self._engine and self._engine.is_alive():
            return
        self._engine = PaperTradeEngine(initial_cash=config.INITIAL_CASH)
        self._engine.start()
        self._start_btn.config(state="disabled")
        self._stop_btn.config(state="normal")
        self._status_label.config(text="Running", fg=_GREEN)
        self._start_poll()

    def _on_stop(self) -> None:
        if self._engine:
            self._engine.stop()
        self._start_btn.config(state="normal")
        self._stop_btn.config(state="disabled")
        self._status_label.config(text="Stopped", fg=_RED)

    def _on_close(self) -> None:
        if self._engine:
            self._engine.stop()
        if self._poll_id:
            self.after_cancel(self._poll_id)
        self.destroy()

    # ── Polling loop ──────────────────────────────────────────────────────────

    def _start_poll(self) -> None:
        self._poll_id = self.after(100, self._poll)

    def _poll(self) -> None:
        if self._engine is None:
            return
        try:
            while True:
                msg = self._engine.out_queue.get_nowait()
                try:
                    self._dispatch(msg)
                except Exception as exc:
                    import traceback
                    print(f"[GUI dispatch error] kind={msg.kind}: {exc}")
                    traceback.print_exc()
        except queue.Empty:
            pass
        self._poll_id = self.after(100, self._poll)

    # ── Message dispatcher ────────────────────────────────────────────────────

    def _dispatch(self, msg) -> None:
        kind, d = msg.kind, msg.data

        if kind == "status":
            self._status_label.config(text=d.get("msg", ""), fg=_FG)

        elif kind == "countdown":
            remaining = d.get("remaining", 0)
            m, s = divmod(int(remaining), 60)
            self._countdown.config(text=f"{m}:{s:02d}")

        elif kind == "book":
            token_id = d["token_id"]
            label    = d["label"]
            self._books[token_id] = d
            widget = self._market_widgets.get(label)
            if widget:
                widget.update(d)

        elif kind == "portfolio":
            cash    = d.get("cash",       0.0)
            equity  = d.get("equity",     0.0)
            real    = d.get("realized",   0.0)
            unreal  = d.get("unrealized", 0.0)
            invval  = d.get("inv_value",  0.0)
            n_ord   = d.get("open_orders", 0)

            self._r_cash.set(f"${cash:.2f}")
            self._r_equity.set(f"${equity:.2f}")
            self._r_inv_val.set(f"${invval:.2f}")

            rt, rc = _fmt_pnl(real)
            self._r_realized.set(rt, rc)
            ut, uc = _fmt_pnl(unreal)
            self._r_unrealized.set(ut, uc)
            self._r_orders.set(str(n_ord))

        elif kind == "position":
            token_id = d["token_id"]
            self._positions[token_id] = d
            self._refresh_positions()

        elif kind == "open_orders_snapshot":
            self._refresh_open_orders(d.get("orders", []))

        elif kind == "order_event":
            action = d.get("action", "")
            oid    = d.get("order_id", "")
            if action == "PLACED":
                self._add_order_row(d)
            elif action in ("CANCELLED", "FILLED"):
                self._remove_order_row(oid)

        elif kind == "fill":
            self._add_fill_row(d)

        elif kind == "error":
            self._status_label.config(text=f"ERROR: {d.get('msg', '')}", fg=_RED)

        elif kind == "done":
            self._status_label.config(text="Session ended", fg=_MUTED)
            self._countdown.config(text="")
            self._start_btn.config(state="normal")
            self._stop_btn.config(state="disabled")

    # ── UI updaters ───────────────────────────────────────────────────────────

    def _refresh_positions(self) -> None:
        for iid in self._pos_tree.get_children():
            self._pos_tree.delete(iid)
        for pos in self._positions.values():
            shares  = pos.get("shares", 0.0)
            avg     = pos.get("avg_cost", 0.0)
            mktval  = pos.get("market_value", 0.0)
            upnl    = pos.get("unrealized", 0.0)
            sign    = "+" if upnl >= 0 else ""
            upnl_s  = f"{sign}{upnl:.4f}"
            colour  = "gain" if upnl > 0 else "loss" if upnl < 0 else ""
            self._pos_tree.insert("", "end", values=(
                pos.get("label", "—"),
                f"{shares:.2f}",
                f"{avg:.4f}" if avg else "—",
                f"{mktval:.2f}",
                upnl_s,
            ), tags=(colour,) if colour else ())

        self._pos_tree.tag_configure("gain", foreground=_GREEN)
        self._pos_tree.tag_configure("loss", foreground=_RED)

    def _refresh_open_orders(self, orders: list[dict]) -> None:
        """Rebuild the open orders table from a snapshot."""
        for iid in self._ord_tree.get_children():
            self._ord_tree.delete(iid)
        self._known_orders.clear()

        for o in orders:
            oid  = o.get("order_id", "")
            side = o.get("side", "")
            tag  = "buy" if side == "BUY" else "sell"
            self._ord_tree.insert("", "end", iid=oid, values=(
                f"{o.get('market','')}-{o.get('outcome','')}",
                "BID" if side == "BUY" else "ASK",
                f"{o.get('price', 0):.4f}",
                f"{o.get('shares', 0):.2f}",
                f"{o.get('queue', 0):.1f}",
                _ts(o.get("placed_at", 0)),
            ), tags=(tag,))
            self._known_orders.add(oid)

    def _add_order_row(self, d: dict) -> None:
        oid  = d.get("order_id", "")
        side = d.get("side", "")
        if oid in self._known_orders:
            return
        tag = "buy" if side == "BUY" else "sell"
        try:
            self._ord_tree.insert("", 0, iid=oid, values=(
                f"{d.get('market','')}-{d.get('outcome','')}",
                "BID" if side == "BUY" else "ASK",
                f"{d.get('price', 0):.4f}",
                f"{d.get('shares', 0):.2f}",
                f"{d.get('queue', 0):.1f}",
                _ts(d.get("placed_at", 0)),
            ), tags=(tag,))
            self._known_orders.add(oid)
        except tk.TclError:
            pass

    def _remove_order_row(self, order_id: str) -> None:
        try:
            self._ord_tree.delete(order_id)
            self._known_orders.discard(order_id)
        except tk.TclError:
            pass

    def _add_fill_row(self, d: dict) -> None:
        side     = d.get("side", "")
        realized = d.get("realized", 0.0)
        sign     = "+" if realized >= 0 else ""
        pnl_str  = f"{sign}{realized:.4f}" if side == "SELL" else "—"
        tag_side = "buy" if side == "BUY" else "sell"
        tag_pnl  = "gain" if realized > 0 else "loss" if realized < 0 else ""

        tags = [tag_side]
        if tag_pnl:
            tags.append(tag_pnl)

        iid = d.get("fill_id", "") or str(len(self._fill_rows))
        try:
            self._fill_tree.insert("", 0, iid=iid, values=(
                _ts(d.get("ts", 0)),
                f"{d.get('market','')}-{d.get('outcome','')}",
                side,
                f"{d.get('price', 0):.4f}",
                f"{d.get('shares', 0):.4f}",
                f"{d.get('usdc', 0):.2f}",
                pnl_str,
            ), tags=tuple(tags))
            self._fill_rows.append(iid)
        except tk.TclError:
            pass


def main() -> None:
    """Standalone entry point (run pte_gui.py directly)."""
    import logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(name)-20s  %(levelname)-8s  %(message)s",
    )
    root = tk.Tk()
    root.withdraw()          # hide the blank root window
    app = PaperTradeGUI(root)
    app.protocol("WM_DELETE_WINDOW", lambda: (app.destroy(), root.destroy()))
    root.mainloop()


if __name__ == "__main__":
    main()
