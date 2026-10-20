"""
main.py
=======
The bot's brain.  Responsible for:
  1. Fetching live BTC/ETH 5-min token IDs from Polymarket (refreshed every epoch).
  2. Starting the WebSocket listener (market_data.py).
  3. Computing fair value from the live order book.
  4. Deciding whether to post, update, or leave quotes alone.
  5. Reacting to fills by placing profit-taking sell orders.
  6. Repeating on a fixed interval until interrupted.
"""

import asyncio
import json
import logging
import sys
import time
from typing import Optional

import requests

import config
from market_data import MarketData
from order_manager import OrderManager, TrackedOrder

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Epoch helpers
# ---------------------------------------------------------------------------

def current_epoch() -> int:
    """Return the start timestamp of the current 5-minute window."""
    return (int(time.time()) // 300) * 300


def fetch_current_markets() -> dict[str, str]:
    """
    Fetch the live UP token IDs for BTC and ETH 5-min markets from Polymarket.
    Retries indefinitely until successful.
    Returns a dict: {"BTC_5M": <up_token_id>, "ETH_5M": <up_token_id>}
    """
    slugs = [("btc-updown-5m", "BTC_5M"), ("eth-updown-5m", "ETH_5M")]
    while True:
        try:
            epoch = current_epoch()
            markets: dict[str, str] = {}
            for slug, label in slugs:
                url = f"https://gamma-api.polymarket.com/events?slug={slug}-{epoch}"
                r = requests.get(url, timeout=10).json()
                market_data = r[0]["markets"][0]
                token_ids = json.loads(market_data["clobTokenIds"])
                markets[label] = token_ids[0]   # index 0 = UP token
            logger.info("Markets fetched: %s", markets)
            return markets
        except Exception as exc:
            logger.warning("Failed to fetch markets: %s – retrying in 2s…", exc)
            time.sleep(2)


# ---------------------------------------------------------------------------
# Fair value + quote price helpers
# ---------------------------------------------------------------------------

def compute_fair_value(best_bid: Optional[float], best_ask: Optional[float]) -> Optional[float]:
    if best_bid is None or best_ask is None:
        return None
    return (best_bid + best_ask) / 2.0


def compute_bid_price(fair: float) -> float:
    return round(max(0.01, min(0.99, fair - config.QUOTE_OFFSET)), 4)


# ---------------------------------------------------------------------------
# Core market-making cycle (one token, one iteration)
# ---------------------------------------------------------------------------

def run_market_making_cycle(
    token_id: str,
    label: str,
    md: MarketData,
    om: OrderManager,
) -> None:
    book = md.get_book(token_id)
    best_bid = book.best_bid()
    best_ask = book.best_ask()

    logger.info("[%s] best_bid=%.4f  best_ask=%.4f", label, best_bid or 0.0, best_ask or 0.0)

    fair = compute_fair_value(best_bid, best_ask)
    if fair is None:
        logger.info("[%s] Order book incomplete – skipping cycle.", label)
        return

    logger.info("[%s] fair_value=%.4f", label, fair)
    desired_bid = compute_bid_price(fair)
    logger.info("[%s] desired_bid=%.4f", label, desired_bid)

    total_exposure = om.total_buy_exposure()
    logger.info("[%s] total_buy_exposure=%.2f / MAX=%.2f", label, total_exposure, config.MAX_POSITION)

    existing = om.find_quote_order(token_id=token_id, side="BUY")

    if existing is None:
        if total_exposure + config.ORDER_SIZE > config.MAX_POSITION:
            logger.info("[%s] Position limit reached – not quoting.", label)
            return
        om.place_limit_order(token_id=token_id, side="BUY", price=desired_bid, size=config.ORDER_SIZE)

    else:
        drift = abs(existing.price - desired_bid)
        if drift >= config.REQUOTE_THRESHOLD:
            logger.info("[%s] Quote drifted %.4f ≥ threshold %.4f – re-quoting.", label, drift, config.REQUOTE_THRESHOLD)
            om.cancel_order(existing.order_id)
            total_exposure = om.total_buy_exposure()
            if total_exposure + config.ORDER_SIZE <= config.MAX_POSITION:
                om.place_limit_order(token_id=token_id, side="BUY", price=desired_bid, size=config.ORDER_SIZE)
        else:
            logger.info("[%s] Quote still good (drift=%.4f) – no action.", label, drift)


def handle_fills(filled_orders: list[TrackedOrder], om: OrderManager) -> None:
    for order in filled_orders:
        if order.side == "BUY" and not order.is_fill_sell:
            sell_price = round(order.price + config.PROFIT_TARGET, 4)
            logger.info("Fill! Bought @ %.4f → placing sell @ %.4f  (token=%s)", order.price, sell_price, order.token_id)
            om.place_limit_order(token_id=order.token_id, side="SELL", price=sell_price, size=order.size, is_fill_sell=True)
        elif order.side == "SELL":
            logger.info("Round trip complete! Sold @ %.4f  (token=%s)", order.price, order.token_id)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    logger.info("=== Polymarket Market Maker starting ===")
    logger.info("ORDER_SIZE=%.2f  MAX_POSITION=%.2f", config.ORDER_SIZE, config.MAX_POSITION)

    om = OrderManager()
    ws_task: Optional[asyncio.Task] = None
    md: Optional[MarketData] = None
    token_map: dict[str, str] = {}
    last_epoch: Optional[int] = None

    try:
        while True:
            epoch = current_epoch()

            # ---- Refresh markets at each new 5-minute epoch ----------------
            if epoch != last_epoch:
                logger.info("New 5-minute epoch %d – refreshing token IDs…", epoch)

                # Cancel the old WebSocket task if one is running.
                if ws_task is not None:
                    ws_task.cancel()
                    try:
                        await ws_task
                    except asyncio.CancelledError:
                        pass

                # Fetch fresh token IDs.
                token_map = fetch_current_markets()
                last_epoch = epoch

                # Start a new MarketData listener for the new tokens.
                md = MarketData(token_ids=list(token_map.values()))
                ws_task = asyncio.create_task(md.run())

                logger.info("Waiting for order book snapshots (timeout=%.0fs)…", config.WS_TIMEOUT)
                try:
                    await md.wait_for_snapshot(timeout=config.WS_TIMEOUT)
                except asyncio.TimeoutError:
                    logger.error("Timed out waiting for snapshots – will retry next cycle.")
                    last_epoch = None   # force a retry on the next loop iteration
                    await asyncio.sleep(config.LOOP_INTERVAL)
                    continue

                logger.info("Order books ready – quoting.")

            # ---- Market-making cycle ---------------------------------------
            filled = om.check_for_fills()
            if filled:
                handle_fills(filled, om)

            for label, token_id in token_map.items():
                run_market_making_cycle(token_id=token_id, label=label, md=md, om=om)

            active = om.get_active_orders()
            logger.info("Open orders: %d  |  buy_exposure=%.2f", len(active), om.total_buy_exposure())

            await asyncio.sleep(config.LOOP_INTERVAL)

    except KeyboardInterrupt:
        logger.info("Interrupted – cancelling all orders…")
        om.cancel_all()
        if ws_task is not None:
            ws_task.cancel()
        logger.info("All orders cancelled. Goodbye.")


if __name__ == "__main__":
    asyncio.run(main())
