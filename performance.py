"""
performance.py
==============
Performance analytics computed from a backtest trade log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class TradeRecord:
    """One fill event recorded during a backtest."""
    timestamp    : int
    side         : str        # "BUY" or "SELL"
    token_id     : str
    label        : str        # "BTC_5M" or "ETH_5M"
    price        : float
    size         : float      # USDC notional
    pnl          : float      # realized P&L (0 for buys, non-zero for sells)
    balance      : float      # total account equity after this trade
    holding_secs : int = 0    # seconds held before exit (sell records only)
    is_partial   : bool = False


@dataclass
class PerformanceMetrics:
    """Aggregated statistics for a completed backtest."""
    initial_balance  : float
    final_balance    : float
    net_pnl          : float
    total_return_pct : float
    num_trades       : int           # completed round trips (sell-side fills)
    num_buys         : int
    num_wins         : int
    num_losses       : int
    win_rate         : float         # %
    avg_profit       : float         # per round trip, USDC
    avg_hold_secs    : float
    max_drawdown     : float         # % peak-to-trough
    max_position     : float         # largest simultaneous buy exposure
    equity_curve     : list[tuple[int, float]] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
def compute_metrics(
    trades          : list[TradeRecord],
    initial_balance : float,
) -> PerformanceMetrics:
    """Compute PerformanceMetrics from a list of trade records."""

    if not trades:
        return PerformanceMetrics(
            initial_balance=initial_balance,
            final_balance=initial_balance,
            net_pnl=0.0,
            total_return_pct=0.0,
            num_trades=0,
            num_buys=0,
            num_wins=0,
            num_losses=0,
            win_rate=0.0,
            avg_profit=0.0,
            avg_hold_secs=0.0,
            max_drawdown=0.0,
            max_position=0.0,
        )

    buys  = [t for t in trades if t.side == "BUY"]
    sells = [t for t in trades if t.side == "SELL"]

    net_pnl       = sum(t.pnl for t in sells)
    final_balance = trades[-1].balance
    total_return  = ((final_balance - initial_balance) / initial_balance * 100
                     if initial_balance > 0 else 0.0)

    wins   = [t for t in sells if t.pnl > 0]
    losses = [t for t in sells if t.pnl <= 0]
    win_rate   = len(wins) / len(sells) * 100 if sells else 0.0
    avg_profit = net_pnl / len(sells)          if sells else 0.0
    avg_hold   = (sum(t.holding_secs for t in sells) / len(sells)
                  if sells else 0.0)

    # ── Max drawdown ─────────────────────────────────────────────────────────
    balances = [initial_balance] + [t.balance for t in trades]
    peak     = balances[0]
    max_dd   = 0.0
    for b in balances:
        peak = max(peak, b)
        dd   = (peak - b) / peak * 100 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)

    # ── Max simultaneous buy exposure ─────────────────────────────────────────
    max_pos   = 0.0
    open_size = 0.0
    for t in trades:
        if t.side == "BUY":
            open_size += t.size
        else:
            open_size = max(0.0, open_size - t.size)
        max_pos = max(max_pos, open_size)

    # ── Equity curve ─────────────────────────────────────────────────────────
    equity_curve = [(t.timestamp, t.balance) for t in trades]

    return PerformanceMetrics(
        initial_balance  = initial_balance,
        final_balance    = final_balance,
        net_pnl          = net_pnl,
        total_return_pct = total_return,
        num_trades       = len(sells),
        num_buys         = len(buys),
        num_wins         = len(wins),
        num_losses       = len(losses),
        win_rate         = win_rate,
        avg_profit       = avg_profit,
        avg_hold_secs    = avg_hold,
        max_drawdown     = max_dd,
        max_position     = max_pos,
        equity_curve     = equity_curve,
    )


def format_duration(seconds: float) -> str:
    """Human-readable duration from seconds."""
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m}m {s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"
