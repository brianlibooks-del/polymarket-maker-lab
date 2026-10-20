"""
historical_feed.py
==================
Fetches and replays historical Polymarket 5-minute market data.

Data sources
------------
* Polymarket Gamma API  – market metadata / token IDs per epoch
* Polymarket CLOB API   – price history (1-minute candles) and trade history

Synthetic order-book
--------------------
Polymarket does not expose a historical level-2 order-book feed. We
reconstruct a plausible bid/ask at each candle using:
  bid = mid - half_spread
  ask = mid + half_spread

The half-spread widens toward 0.5 and narrows near the extremes (markets
near resolution trade tighter). Default half-spread ≈ 0.02.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Iterator, Optional

import requests

logger = logging.getLogger(__name__)

GAMMA_API  = "https://gamma-api.polymarket.com"
CLOB_API   = "https://clob.polymarket.com"
_SLUGS     = [("btc-updown-5m", "BTC_5M"), ("eth-updown-5m", "ETH_5M")]


# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class MarketTick:
    """One synthetic order-book snapshot reconstructed from a price candle."""
    timestamp : int
    token_id  : str
    label     : str           # "BTC_5M" or "ETH_5M"
    bid       : float
    ask       : float
    mid       : float
    volume    : float         # approximate USDC volume in this candle


@dataclass
class HistoricalMarket:
    epoch    : int
    label    : str
    token_id : str
    slug     : str
    ticks    : list[MarketTick] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        from datetime import datetime, timezone
        dt = datetime.fromtimestamp(self.epoch, tz=timezone.utc)
        return f"{self.label}  {dt.strftime('%Y-%m-%d %H:%M')} UTC"


# ─────────────────────────────────────────────────────────────────────────────
class HistoricalFeed:
    """
    Discovers past Polymarket 5-min markets and loads their price history.

    Usage::

        feed = HistoricalFeed()
        markets = feed.list_recent_markets(hours_back=4)
        for tick in feed.replay(markets):
            ...
    """

    _DEFAULT_HALF_SPREAD = 0.005   # 0.5 cent half-spread around trade price

    def __init__(self, request_delay: float = 0.15):
        self._delay   = request_delay          # polite rate-limit between calls
        self._session = requests.Session()
        self._session.headers["User-Agent"] = "Polymarket-Backtest/1.0"

    # ── Discovery ────────────────────────────────────────────────────────────

    def list_recent_markets(
        self,
        hours_back: int = 24,
        progress_cb=None,       # optional callable(pct: float, msg: str)
    ) -> list[HistoricalMarket]:
        """
        Return markets (including the current active epoch) from the last
        `hours_back` hours.  Ordered oldest → newest.
        """
        now    = int(time.time())
        cutoff = now - hours_back * 3600
        epoch  = (now // 300) * 300              # current epoch (may be active)
        total_epochs = max(1, (epoch - cutoff) // 300)
        done   = 0

        markets: list[HistoricalMarket] = []

        while epoch > cutoff:
            for slug, label in _SLUGS:
                try:
                    url  = f"{GAMMA_API}/events?slug={slug}-{epoch}"
                    resp = self._session.get(url, timeout=10)
                    data = resp.json()
                    if data:
                        mdata     = data[0]["markets"][0]
                        token_ids = json.loads(mdata["clobTokenIds"])
                        markets.append(HistoricalMarket(
                            epoch=epoch,
                            label=label,
                            token_id=token_ids[0],
                            slug=f"{slug}-{epoch}",
                        ))
                except Exception as exc:
                    logger.debug("Skip %s-%d: %s", slug, epoch, exc)
                time.sleep(self._delay)

            done += 1
            if progress_cb and total_epochs > 0:
                progress_cb(done / total_epochs,
                            f"Scanning epochs… {done}/{total_epochs}")
            epoch -= 300

        markets.sort(key=lambda m: m.epoch)
        return markets

    # ── Tick loading ─────────────────────────────────────────────────────────

    def load_ticks(self, market: HistoricalMarket) -> list[MarketTick]:
        """
        Load price candles for *market* and return as a list of MarketTick.
        Results are cached on the market object.
        """
        if market.ticks:
            return market.ticks

        candles = self._fetch_candles(market)
        ticks: list[MarketTick] = []
        for c in candles:
            ts  = int(c.get("t", 0))
            mid = float(c.get("p", c.get("c", 0.5)))
            vol = float(c.get("v", 0.0))
            if mid <= 0 or mid >= 1:
                continue
            # Accept all candles from this market (interval=max returns full history)
            if ts <= 0:
                continue
            bid, ask = self._make_spread(mid)
            ticks.append(MarketTick(
                timestamp=ts,
                token_id=market.token_id,
                label=market.label,
                bid=bid,
                ask=ask,
                mid=mid,
                volume=vol,
            ))

        ticks.sort(key=lambda t: t.timestamp)
        market.ticks = ticks
        return ticks

    def _fetch_candles(self, market: HistoricalMarket) -> list[dict]:
        """
        Fetch price candles at 1-minute resolution (fidelity=1).
        Returns raw candle dicts with keys `t` (Unix timestamp) and `p` (trade price).
        Falls back to coarser resolutions if fidelity=1 is not available.
        """
        attempts = [
            f"{CLOB_API}/prices-history?market={market.token_id}&interval=max&fidelity=1",
            f"{CLOB_API}/prices-history?market={market.token_id}&interval=max&fidelity=60",
            f"{CLOB_API}/prices-history?market={market.token_id}&interval=max",
        ]
        for url in attempts:
            try:
                resp = self._session.get(url, timeout=12)
                if resp.status_code != 200:
                    continue
                data    = resp.json()
                history = data.get("history", [])
                if history:
                    return history
            except Exception as exc:
                logger.debug("Candle fetch attempt failed (%s): %s", url, exc)
        return []

    @classmethod
    def _make_spread(cls, mid: float) -> tuple[float, float]:
        """
        Synthesize bid/ask around mid.
        Half-spread is wider near 0.5 (uncertain market) and tighter
        near 0 or 1 (near-resolved market), clamped to [1, 4] cents.
        """
        dist  = min(mid, 1.0 - mid)          # 0 at extremes, 0.5 at mid
        half  = cls._DEFAULT_HALF_SPREAD * (0.5 + dist)
        half  = max(0.01, min(0.04, half))
        bid   = round(max(0.01, mid - half), 4)
        ask   = round(min(0.99, mid + half), 4)
        return bid, ask

    # ── Replay ───────────────────────────────────────────────────────────────

    def replay(self, markets: list[HistoricalMarket]) -> Iterator[MarketTick]:
        """
        Yield all ticks across *markets* in chronological order (interleaved).
        """
        all_ticks: list[MarketTick] = []
        for m in markets:
            all_ticks.extend(self.load_ticks(m))
        all_ticks.sort(key=lambda t: t.timestamp)
        yield from all_ticks
