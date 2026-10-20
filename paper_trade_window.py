"""
paper_trade_window.py
=====================
GUI for the continuous paper-trading engine.

Left column
-----------
  ACCOUNT        — Cash, Inventory Value, Unrealized P&L, Realized P&L, Total Equity
  BTC 5M         — YES and NO inventory rows (shares, avg cost, mkt val, unrealized P&L)
  ETH 5M         — same

Centre column
-------------
  LIVE ORDER BOOK — YES / NO depth for each market, 3 levels each

Right column
------------
  OPEN ORDERS    — all eight resting limit orders (BID / ASK per token)
  FILL LOG       — every execution event with outcome, price, shares, USDC, realized P&L
  SESSION METRICS — round trips, net P&L, win rate, etc.
"""

from __future__ import annotations

import queue
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox
from typing import Optional

from paper_trader import PaperTradeEngine, PaperUpdate
from performance import PerformanceMetrics, format_duration

# ── Theme ─────────────────────────────────────────────────────────────────────
BG      = "#0d0d14"
CARD    = "#13131f"
CARD2   = "#1a1a2e"
BORDER  = "#252540"
GREEN   = "#00e676"
RED     = "#ff1744"
YELLOW  = "#ffab00"
BLUE    = "#448aff"
ORANGE  = "#ff6d00"
TEXT    = "#e8e8f0"
TEXTDIM = "#6b6b8a"
FONT    = ("Consolas", 10)
FONT_SM = ("Consolas", 9)
FONT_XS = ("Consolas", 8)

# Outcome colours
YES_FG = GREEN
NO_FG  = RED


class PaperTradeWindow(tk.Toplevel):

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Live Paper Trading")
        self.configure(bg=BG)
        self.geometry("1420x860")
        self.resizable(True, True)

        self._engine  : Optional[PaperTradeEngine] = None
        self._poll_id = None

        # order_id → treeview iid  (open-orders table)
        self._order_iid: dict[str, str] = {}
        # "{market}-{outcome}" → dict of tk.Label widgets for inventory rows
        self._inv_row  : dict[str, dict[str, tk.Label]] = {}
        # "{market}-{outcome}" → {"depth": [...], "mid": Label}  for book panel
        self._book_wgt : dict[str, dict] = {}

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ─── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_toolbar()

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=6, pady=6)

        left = tk.Frame(body, bg=BG, width=360)
        left.pack(side="left", fill="y", padx=(0, 5))
        left.pack_propagate(False)

        centre = tk.Frame(body, bg=BG, width=345)
        centre.pack(side="left", fill="y", padx=(0, 5))
        centre.pack_propagate(False)

        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        self._build_account_panel(left)
        self._build_inventory_panel(left, "BTC_5M", "BTC 5M")
        self._build_inventory_panel(left, "ETH_5M", "ETH 5M")

        self._build_book_panel(centre)
        self._build_open_orders(right)
        self._build_fill_log(right)
        self._build_metrics(right)

    # ── Toolbar ───────────────────────────────────────────────────────────────

    def _build_toolbar(self):
        tb = tk.Frame(self, bg=CARD2, pady=7)
        tb.pack(fill="x")

        tk.Label(tb, text="📡  PAPER TRADE", fg=ORANGE, bg=CARD2,
                 font=("Consolas", 13, "bold")).pack(side="left", padx=10)

        self._lbl_countdown = tk.Label(
            tb, text="Epoch: —", fg=YELLOW, bg=CARD2,
            font=("Consolas", 11, "bold"))
        self._lbl_countdown.pack(side="left", padx=14)

        tk.Label(tb, text="Balance $", fg=TEXTDIM, bg=CARD2,
                 font=FONT).pack(side="left", padx=(20, 2))
        self._var_bal = tk.StringVar(value="500")
        tk.Entry(tb, textvariable=self._var_bal, width=7,
                 bg=CARD, fg=TEXT, insertbackground=TEXT,
                 font=FONT, relief="flat", bd=4).pack(side="left")

        def _btn(txt, fg, cmd, **kw):
            b = tk.Button(tb, text=txt, fg=fg, bg=BORDER,
                          activebackground=CARD2, activeforeground=fg,
                          font=FONT, relief="flat", padx=10, pady=4,
                          cursor="hand2", command=cmd, **kw)
            b.pack(side="left", padx=4)
            return b

        self._btn_start = _btn("▶  START", GREEN, self._start)
        self._btn_stop  = _btn("■  STOP",  RED,   self._stop, state="disabled")

        self._lbl_status = tk.Label(
            tb, text="Ready", fg=TEXTDIM, bg=CARD2, font=FONT_SM)
        self._lbl_status.pack(side="right", padx=12)

    # ── Account summary ───────────────────────────────────────────────────────

    def _build_account_panel(self, parent):
        sec = self._section(parent, "ACCOUNT")
        fields = [
            ("CASH",           "cash",       TEXT),
            ("INVENTORY VALUE","inv_value",  BLUE),
            ("UNREALIZED P&L", "unrealized", YELLOW),
            ("REALIZED P&L",   "realized",   GREEN),
            ("TOTAL EQUITY",   "equity",     GREEN),
        ]
        self._acct_lbl: dict[str, tk.Label] = {}
        for name, key, color in fields:
            row = tk.Frame(sec, bg=CARD)
            row.pack(fill="x", padx=8, pady=1)
            tk.Label(row, text=name + ":", fg=TEXTDIM, bg=CARD,
                     font=FONT_SM, anchor="w").pack(side="left")
            lbl = tk.Label(row, text="—", fg=color, bg=CARD,
                           font=FONT_SM, anchor="e")
            lbl.pack(side="right")
            self._acct_lbl[key] = lbl
        tk.Frame(sec, bg=CARD, height=4).pack()

    # ── Per-market inventory panel ────────────────────────────────────────────

    def _build_inventory_panel(self, parent, market_id: str, display_name: str):
        sec = self._section(parent, f"{display_name}  INVENTORY")

        # Column header
        hdr = tk.Frame(sec, bg=CARD2)
        hdr.pack(fill="x", padx=4, pady=(0, 2))
        specs = [("", 4), ("SHARES", 9), ("AVG $", 7), ("MKT VAL", 9), ("UNREAL P&L", 10)]
        for txt, w in specs:
            tk.Label(hdr, text=txt, fg=TEXTDIM, bg=CARD2,
                     font=FONT_XS, width=w, anchor="e").pack(side="left", padx=1)

        for outcome, fg in (("YES", YES_FG), ("NO", NO_FG)):
            label = f"{market_id}-{outcome}"
            row   = tk.Frame(sec, bg=CARD)
            row.pack(fill="x", padx=4, pady=2)

            lbl_outcome = tk.Label(row, text=outcome, fg=fg, bg=CARD,
                                   font=FONT_SM, width=4, anchor="w")
            lbl_shares  = tk.Label(row, text="0.000",  fg=TEXTDIM, bg=CARD,
                                   font=FONT_XS, width=9,  anchor="e")
            lbl_avg     = tk.Label(row, text="—",      fg=TEXTDIM, bg=CARD,
                                   font=FONT_XS, width=7,  anchor="e")
            lbl_val     = tk.Label(row, text="—",      fg=TEXTDIM, bg=CARD,
                                   font=FONT_XS, width=9,  anchor="e")
            lbl_unreal  = tk.Label(row, text="—",      fg=TEXTDIM, bg=CARD,
                                   font=FONT_XS, width=10, anchor="e")

            for w in (lbl_outcome, lbl_shares, lbl_avg, lbl_val, lbl_unreal):
                w.pack(side="left", padx=1)

            self._inv_row[label] = {
                "shares" : lbl_shares,
                "avg"    : lbl_avg,
                "val"    : lbl_val,
                "unreal" : lbl_unreal,
            }

        tk.Frame(sec, bg=CARD, height=3).pack()

    # ── Live order book ───────────────────────────────────────────────────────

    def _build_book_panel(self, parent):
        sec = self._section(parent, "LIVE ORDER BOOK")

        for market_id, display_name in (("BTC_5M", "BTC 5M"), ("ETH_5M", "ETH 5M")):
            mf = tk.Frame(sec, bg=CARD)
            mf.pack(fill="x", padx=6, pady=(0, 6))

            tk.Label(mf, text=display_name, fg=ORANGE, bg=CARD,
                     font=("Consolas", 9, "bold")).pack(anchor="w")

            cols_frame = tk.Frame(mf, bg=CARD)
            cols_frame.pack(fill="x")

            for outcome, fg in (("YES", YES_FG), ("NO", NO_FG)):
                col = tk.Frame(cols_frame, bg=CARD)
                col.pack(side="left", fill="x", expand=True,
                         padx=(0, 4) if outcome == "YES" else 0)

                tk.Label(col, text=outcome, fg=fg, bg=CARD,
                         font=FONT_XS).pack(anchor="w")

                depth_rows = []
                for _ in range(3):
                    rw = tk.Frame(col, bg=CARD)
                    rw.pack(fill="x")
                    bp  = tk.Label(rw, text="", fg=GREEN,   bg=CARD, font=FONT_XS, width=6, anchor="e")
                    bs  = tk.Label(rw, text="", fg=TEXTDIM, bg=CARD, font=FONT_XS, width=5, anchor="e")
                    sep = tk.Label(rw, text="|", fg=BORDER,  bg=CARD, font=FONT_XS)
                    ap  = tk.Label(rw, text="", fg=RED,     bg=CARD, font=FONT_XS, width=6, anchor="w")
                    as_ = tk.Label(rw, text="", fg=TEXTDIM, bg=CARD, font=FONT_XS, width=5, anchor="w")
                    for w in (bp, bs, sep, ap, as_):
                        w.pack(side="left")
                    depth_rows.append((bp, bs, ap, as_))

                mid_lbl = tk.Label(col, text="mid —", fg=TEXT, bg=CARD, font=FONT_XS)
                mid_lbl.pack(anchor="w")

                self._book_wgt[f"{market_id}-{outcome}"] = {
                    "depth": depth_rows,
                    "mid"  : mid_lbl,
                }

        tk.Frame(sec, bg=CARD, height=3).pack()

    # ── Open orders ───────────────────────────────────────────────────────────

    def _build_open_orders(self, parent):
        sec = self._section(parent, "OPEN ORDERS  (8 target: BID+ASK × 4 tokens)")
        cols = ("MARKET", "OUTCOME", "SIDE", "PRICE", "SIZE (USDC)", "QUEUE")
        tree = ttk.Treeview(sec, columns=cols, show="headings", height=8)
        ws   = (80, 65, 50, 68, 82, 68)
        for col, w in zip(cols, ws):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor="center", stretch=False)
        tree.tag_configure("bid", foreground=GREEN)
        tree.tag_configure("ask", foreground=RED)

        sb = ttk.Scrollbar(sec, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(0, 2))
        tree.pack(fill="x", padx=4, pady=(0, 4))
        self._apply_tv_style(tree)
        self._order_tree = tree

    # ── Fill log ──────────────────────────────────────────────────────────────

    def _build_fill_log(self, parent):
        sec = tk.Frame(parent, bg=CARD, highlightthickness=1,
                       highlightbackground=BORDER)
        sec.pack(fill="both", expand=True, pady=(0, 4))
        tk.Label(sec, text="FILL LOG", fg=TEXTDIM, bg=CARD,
                 font=FONT_XS).pack(anchor="w", padx=8, pady=(5, 2))

        cols = ("TIME", "TOKEN", "SIDE", "PRICE", "SHARES", "USDC", "REALIZED P&L")
        tree = ttk.Treeview(sec, columns=cols, show="headings", height=9)
        ws   = (68, 90, 50, 65, 78, 72, 90)
        for col, w in zip(cols, ws):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor="center", stretch=False)
        tree.tag_configure("buy",    foreground=GREEN)
        tree.tag_configure("sell",   foreground=BLUE)
        tree.tag_configure("win",    foreground=GREEN)
        tree.tag_configure("loss",   foreground=RED)
        tree.tag_configure("settle", foreground=YELLOW)

        sb = ttk.Scrollbar(sec, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True, padx=4)
        self._apply_tv_style(tree)
        self._fill_tree = tree

    # ── Session metrics ───────────────────────────────────────────────────────

    def _build_metrics(self, parent):
        sec = self._section(parent, "SESSION METRICS")
        fields = [
            ("Round Trips",  "num_trades",   GREEN),
            ("Net P&L",      "net_pnl",      GREEN),
            ("Win Rate",     "win_rate",      GREEN),
            ("Avg Profit",   "avg_profit",   GREEN),
            ("Max Drawdown", "max_drawdown", RED),
            ("Avg Hold",     "avg_hold",     TEXTDIM),
        ]
        self._metric_lbl: dict[str, tk.Label] = {}
        grid = tk.Frame(sec, bg=CARD)
        grid.pack(fill="x", padx=8, pady=(0, 6))
        for i, (name, key, color) in enumerate(fields):
            c = (i % 3) * 2
            r = i // 3
            tk.Label(grid, text=name + ":", fg=TEXTDIM, bg=CARD,
                     font=FONT_SM, anchor="w").grid(
                row=r, column=c, sticky="w", padx=(0, 2), pady=2)
            v = tk.Label(grid, text="—", fg=color, bg=CARD,
                         font=FONT_SM, anchor="e", width=11)
            v.grid(row=r, column=c + 1, sticky="e", padx=(0, 12), pady=2)
            self._metric_lbl[key] = v

    # ── Controls ──────────────────────────────────────────────────────────────

    def _start(self):
        try:
            bal = float(self._var_bal.get())
        except ValueError:
            bal = 500.0
        self._engine = PaperTradeEngine(initial_balance=bal)
        self._engine.start()
        self._btn_start.config(state="disabled")
        self._btn_stop.config(state="normal")
        self._lbl_status.config(text="Starting…")
        self._poll()

    def _stop(self):
        if self._engine:
            self._engine.stop()
        self._btn_start.config(state="normal")
        self._btn_stop.config(state="disabled")

    def _on_close(self):
        if self._engine:
            self._engine.stop()
        if self._poll_id:
            self.after_cancel(self._poll_id)
        self.destroy()

    # ── Queue polling ─────────────────────────────────────────────────────────

    def _poll(self):
        if self._engine is None:
            return
        try:
            while True:
                msg = self._engine.out_queue.get_nowait()
                try:
                    self._dispatch(msg)
                except Exception as exc:
                    # Log but do not let a single bad message kill the poll loop
                    import traceback
                    print(f"[GUI dispatch error] kind={msg.kind}: {exc}")
                    traceback.print_exc()
        except queue.Empty:
            pass
        self._poll_id = self.after(100, self._poll)

    # ── Message dispatch ──────────────────────────────────────────────────────

    def _dispatch(self, msg: PaperUpdate):
        d = msg.data

        if msg.kind == "token_info":
            pass   # inventory rows are pre-built for BTC_5M and ETH_5M

        elif msg.kind == "status":
            self._lbl_status.config(text=d.get("msg", ""))
            if "cash" in d:
                self._update_account(d)

        elif msg.kind == "countdown":
            rem = d.get("remaining", 0)
            if rem > 0:
                m, s = divmod(int(rem), 60)
                self._lbl_countdown.config(
                    text=f"Epoch: {m:02d}:{s:02d}",
                    fg=RED if rem < 30 else YELLOW,
                )
            else:
                self._lbl_countdown.config(text="Settling…", fg=RED)

        elif msg.kind == "book":
            self._update_book(d)

        elif msg.kind == "position":
            self._update_inventory(d)

        elif msg.kind == "order":
            self._handle_order(d)

        elif msg.kind == "fill":
            self._add_fill_row(d)

        elif msg.kind == "settle":
            self._lbl_countdown.config(text="Settled", fg=TEXTDIM)

        elif msg.kind == "done":
            m: PerformanceMetrics = d["metrics"]
            self._show_metrics(m)
            self._lbl_status.config(
                text=(f"Session ended — {m.num_trades} fills | "
                      f"realized ${m.net_pnl:+.4f}")
            )
            self._btn_start.config(state="normal")
            self._btn_stop.config(state="disabled")

        elif msg.kind == "error":
            err = d.get("msg", "Unknown error")
            self._lbl_status.config(text=f"ERROR: {err}")
            messagebox.showerror("Paper Trade Error", err, parent=self)
            self._btn_start.config(state="normal")
            self._btn_stop.config(state="disabled")

    # ── Display updates ───────────────────────────────────────────────────────

    def _update_account(self, d: dict):
        cash     = d.get("cash",       0.0)
        equity   = d.get("equity",     0.0)
        inv      = d.get("inv_value",  0.0)
        unrealiz = d.get("unrealized", 0.0)
        realized = d.get("realized",   0.0)

        def _s(v, prefix="$"):
            return f"{prefix}{v:+.4f}" if abs(v) > 1e-9 else f"{prefix}0.0000"

        self._acct_lbl["cash"].config(
            text=f"${cash:.4f}", fg=GREEN if cash >= 0 else RED)
        self._acct_lbl["inv_value"].config(
            text=f"${inv:.4f}", fg=BLUE)
        self._acct_lbl["unrealized"].config(
            text=_s(unrealiz), fg=GREEN if unrealiz >= 0 else RED)
        self._acct_lbl["realized"].config(
            text=_s(realized), fg=GREEN if realized >= 0 else RED)
        self._acct_lbl["equity"].config(
            text=f"${equity:.4f}", fg=GREEN if equity >= 0 else RED)

    def _update_inventory(self, d: dict):
        label = d.get("label", f"{d['market']}-{d['outcome']}")
        row   = self._inv_row.get(label)
        if row is None:
            return

        shares = d.get("shares",       0.0)
        avg    = d.get("avg_cost",     0.0)
        val    = d.get("market_value", 0.0)
        unreal = d.get("unrealized",   0.0)

        if shares < 1e-9:
            row["shares"].config(text="0.000",  fg=TEXTDIM)
            row["avg"].config(   text="—",       fg=TEXTDIM)
            row["val"].config(   text="—",       fg=TEXTDIM)
            row["unreal"].config(text="—",       fg=TEXTDIM)
        else:
            row["shares"].config(text=f"{shares:.3f}",    fg=TEXT)
            row["avg"].config(   text=f"${avg:.4f}",      fg=TEXTDIM)
            row["val"].config(   text=f"${val:.4f}",      fg=BLUE)
            row["unreal"].config(
                text=f"${unreal:+.4f}",
                fg=GREEN if unreal >= 0 else RED)

    def _update_book(self, d: dict):
        label = d.get("label", "")
        wgt   = self._book_wgt.get(label)
        if wgt is None:
            return
        bids = d.get("bids", [])
        asks = d.get("asks", [])
        mid  = d.get("mid")

        for i, (bp, bs, ap, as_) in enumerate(wgt["depth"]):
            bp.config(text=f"{bids[i][0]:.3f}" if i < len(bids) else "")
            bs.config(text=f"{bids[i][1]:.0f}"  if i < len(bids) else "")
            ap.config(text=f"{asks[i][0]:.3f}" if i < len(asks) else "")
            as_.config(text=f"{asks[i][1]:.0f}" if i < len(asks) else "")
        wgt["mid"].config(
            text=f"mid {mid:.4f}" if mid else "mid —",
            fg=TEXT if mid else TEXTDIM,
        )

    def _handle_order(self, d: dict):
        action   = d.get("action",   "")
        order_id = d.get("order_id", "")
        market   = d.get("market",   "")
        outcome  = d.get("outcome",  "")
        side     = d.get("side",     "")
        price    = d.get("price",    0.0)
        size     = d.get("size",     0.0)
        queue_v  = d.get("queue",    0.0)

        side_lbl = "BID" if side == "BUY" else "ASK"
        tag      = "bid" if side == "BUY" else "ask"

        if action == "PLACED":
            if order_id in self._order_iid:
                try:
                    self._order_tree.delete(self._order_iid[order_id])
                except Exception:
                    pass
            iid = self._order_tree.insert(
                "", 0,
                values=(market, outcome, side_lbl,
                        f"{price:.4f}", f"{size:.2f}", f"{queue_v:.1f}"),
                tags=(tag,),
            )
            self._order_iid[order_id] = iid

        elif action in ("CANCELLED", "EXPIRED", "FILLED"):
            iid = self._order_iid.pop(order_id, None)
            if iid:
                try:
                    self._order_tree.delete(iid)
                except Exception:
                    pass

    def _add_fill_row(self, d: dict):
        ts     = d.get("ts",     0)
        side   = d.get("side",   "")
        label  = d.get("label",  "")
        price  = d.get("price",  0.0)
        shares = d.get("shares", 0.0)
        usdc   = d.get("usdc",   0.0)
        pnl    = d.get("pnl",    0.0)
        settle = d.get("settle", "")
        dt     = datetime.fromtimestamp(ts).strftime("%H:%M:%S")

        pnl_s = f"${pnl:+.4f}" if abs(pnl) > 1e-9 else "—"

        if settle:
            tag = "settle"
        elif side == "BUY":
            tag = "buy"
        elif pnl > 1e-9:
            tag = "win"
        elif pnl < -1e-9:
            tag = "loss"
        else:
            tag = "sell"

        self._fill_tree.insert("", 0, values=(
            dt, label, side,
            f"{price:.4f}", f"{shares:.4f}", f"${usdc:.4f}", pnl_s,
        ), tags=(tag,))

    def _show_metrics(self, m: PerformanceMetrics):
        updates = {
            "num_trades"  : str(m.num_trades),
            "net_pnl"     : f"${m.net_pnl:+.4f}",
            "win_rate"    : f"{m.win_rate:.1f}%",
            "avg_profit"  : f"${m.avg_profit:+.4f}",
            "max_drawdown": f"{m.max_drawdown:.2f}%",
            "avg_hold"    : format_duration(m.avg_hold_secs),
        }
        for key, val in updates.items():
            lbl = self._metric_lbl.get(key)
            if lbl:
                v_num = None
                if "pnl" in key or "profit" in key:
                    try:
                        v_num = float(val.replace("$", "").replace("+", ""))
                    except Exception:
                        pass
                fg = (GREEN if v_num is None or v_num >= 0 else RED
                      ) if key != "max_drawdown" else RED
                lbl.config(text=val, fg=fg)

    # ── Utilities ─────────────────────────────────────────────────────────────

    def _section(self, parent, title: str) -> tk.Frame:
        f = tk.Frame(parent, bg=CARD, highlightthickness=1,
                     highlightbackground=BORDER)
        f.pack(fill="x", pady=(0, 5))
        tk.Label(f, text=title, fg=TEXTDIM, bg=CARD,
                 font=FONT_XS).pack(anchor="w", padx=8, pady=(5, 2))
        return f

    @staticmethod
    def _apply_tv_style(tree: ttk.Treeview):
        s = ttk.Style()
        s.configure("Treeview",
                     background=CARD, fieldbackground=CARD,
                     foreground=TEXT, font=("Consolas", 9), rowheight=20)
        s.configure("Treeview.Heading",
                     background=CARD2, foreground=TEXTDIM,
                     font=("Consolas", 8))
