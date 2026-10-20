"""
pte_portfolio.py  —  Paper Trading Engine: Portfolio Manager
=============================================================
Maintains all financial state:
  - Cash (USDC)
  - Per-token share inventory and average cost basis
  - Realized and unrealized P&L
  - Total equity

THE ONLY WAY financial state changes is through process_fill().
Order submission and cancellation must never modify these values.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from pte_models import Fill


@dataclass
class TokenPosition:
    """Inventory record for one outcome token (YES or NO)."""
    token_id : str
    market   : str
    outcome  : str
    shares   : float = 0.0    # always >= 0, no short positions
    avg_cost : float = 0.0    # USDC per share (weighted average)

    # ── Mutators ──────────────────────────────────────────────────────────────

    def on_buy(self, shares: float, price: float) -> None:
        """Apply a BUY fill: add shares, update weighted average cost."""
        total        = self.shares * self.avg_cost + shares * price
        self.shares += shares
        self.avg_cost = total / self.shares if self.shares > 0 else 0.0

    def on_sell(self, shares: float, price: float) -> float:
        """Apply a SELL fill: remove shares (can go negative = short), return realized P&L."""
        if self.shares >= shares:
            # Selling from long inventory
            realized = shares * (price - self.avg_cost)
            self.shares -= shares
            if self.shares < 1e-9:
                self.shares   = 0.0
                self.avg_cost = 0.0
        elif self.shares > 0:
            # Partial long, rest goes short
            long_part  = self.shares
            short_part = shares - long_part
            realized   = long_part * (price - self.avg_cost)
            # Short position: avg_cost = price we shorted at (owe at settlement)
            self.shares   = -short_part
            self.avg_cost = price
            realized += 0.0  # no P&L yet on short leg (realised at cover)
        else:
            # Already short or flat — add to short
            realized = 0.0
            total    = abs(self.shares) + shares
            # weighted average short price
            self.avg_cost = (abs(self.shares) * self.avg_cost + shares * price) / total
            self.shares  -= shares
        return realized

    # ── Read-only metrics ─────────────────────────────────────────────────────

    def unrealized_pnl(self, mid: Optional[float]) -> float:
        if mid is None or abs(self.shares) < 1e-9:
            return 0.0
        # Long: profit if mid > avg_cost.  Short: profit if mid < avg_cost.
        return self.shares * (mid - self.avg_cost)

    def market_value(self, mid: Optional[float]) -> float:
        if mid is None:
            return 0.0
        return self.shares * mid  # negative for short positions

    @property
    def label(self) -> str:
        return f"{self.market}-{self.outcome}"


class PortfolioManager:
    """
    Single source of truth for cash, inventory, and P&L.

    process_fill() is the only entry point that changes financial state.
    """

    def __init__(self, initial_cash: float) -> None:
        self.cash          : float                       = initial_cash
        self.realized_pnl  : float                       = 0.0
        self._positions    : dict[str, TokenPosition]   = {}

    # ── Fill processing (THE ONLY mutator) ───────────────────────────────────

    def process_fill(self, fill: Fill) -> float:
        """
        Apply a confirmed exchange fill to the portfolio.
        Returns the realized P&L for this specific fill.

        BUY  → cash decreases, shares increase
        SELL → shares decrease, cash increases, realized P&L updates
        """
        pos      = self._ensure_position(fill.token_id, fill.market, fill.outcome)
        realized = 0.0

        if fill.side == "BUY":
            self.cash -= fill.usdc
            pos.on_buy(fill.shares, fill.price)
        else:
            realized            = pos.on_sell(fill.shares, fill.price)
            self.cash          += fill.usdc
            self.realized_pnl  += realized

        return realized

    # ── Inventory queries ─────────────────────────────────────────────────────

    def shares(self, token_id: str) -> float:
        """Current share count for a token (0 if no position)."""
        pos = self._positions.get(token_id)
        return pos.shares if pos else 0.0

    def position(self, token_id: str) -> Optional[TokenPosition]:
        return self._positions.get(token_id)

    def all_positions(self) -> list[TokenPosition]:
        return list(self._positions.values())

    # ── Cash / risk helpers ───────────────────────────────────────────────────

    def available_cash(self, reserved: float) -> float:
        """Cash not already committed to open BUY orders."""
        return max(0.0, self.cash - reserved)

    def free_shares(self, token_id: str, committed: float) -> float:
        """Shares available to sell (positive = long inventory; short allowed)."""
        return self.shares(token_id) - committed

    # ── Portfolio metrics ─────────────────────────────────────────────────────

    def total_equity(self, mids: dict[str, float]) -> float:
        return self.cash + sum(
            p.market_value(mids.get(p.token_id))
            for p in self._positions.values()
        )

    def unrealized_pnl(self, mids: dict[str, float]) -> float:
        return sum(
            p.unrealized_pnl(mids.get(p.token_id))
            for p in self._positions.values()
        )

    def inventory_value(self, mids: dict[str, float]) -> float:
        return sum(
            p.market_value(mids.get(p.token_id))
            for p in self._positions.values()
        )

    # ── Internal ──────────────────────────────────────────────────────────────

    def _ensure_position(
        self, token_id: str, market: str, outcome: str
    ) -> TokenPosition:
        if token_id not in self._positions:
            self._positions[token_id] = TokenPosition(token_id, market, outcome)
        return self._positions[token_id]
