"""Order placement, cancellation, and market-status helpers.

All orders are limit, day-only. Position size and cash-reserve rules from
watchlist.json are enforced before any order hits the API.

Usage:
    python scripts/trade.py status
    python scripts/trade.py buy <SYMBOL> <QTY> <LIMIT_PRICE>
    python scripts/trade.py sell <SYMBOL> <QTY> <LIMIT_PRICE>
    python scripts/trade.py close <SYMBOL>
    python scripts/trade.py cancel-all
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

API_KEY = os.environ["APCA_API_KEY_ID"]
API_SECRET = os.environ["APCA_API_SECRET_KEY"]
BASE_URL = os.environ.get("APCA_BASE_URL", "")
PAPER = "paper-api" in BASE_URL

if not PAPER:
    sys.stderr.write(
        "REFUSING TO RUN: APCA_BASE_URL is not the paper endpoint.\n"
        "Expected https://paper-api.alpaca.markets. Got: " + BASE_URL + "\n"
        "If you intend to go live, remove this guard manually.\n"
    )
    sys.exit(2)

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import LimitOrderRequest

WATCHLIST_PATH = ROOT / "watchlist.json"


def _trading() -> TradingClient:
    return TradingClient(API_KEY, API_SECRET, paper=True)


def _load_watchlist() -> dict:
    with WATCHLIST_PATH.open() as f:
        return json.load(f)


def _symbol_cap(watchlist: dict, symbol: str) -> float:
    for s in watchlist["symbols"]:
        if s["symbol"].upper() == symbol.upper():
            return float(s["max_allocation_pct"])
    return float(watchlist.get("default_max_allocation_pct", 5))


def cmd_status() -> dict:
    clock = _trading().get_clock()
    return {
        "is_open": clock.is_open,
        "timestamp": clock.timestamp.isoformat(),
        "next_open": clock.next_open.isoformat(),
        "next_close": clock.next_close.isoformat(),
    }


def cmd_cancel_all() -> dict:
    cancelled = _trading().cancel_orders()
    return {"cancelled_count": len(cancelled)}


def cmd_close(symbol: str) -> dict:
    order = _trading().close_position(symbol.upper())
    return {"order_id": str(order.id), "symbol": order.symbol, "qty": str(order.qty)}


def _validate_buy(client: TradingClient, watchlist: dict, symbol: str, qty: float, limit_price: float) -> None:
    acct = client.get_account()
    equity = float(acct.equity)
    cash = float(acct.cash)
    order_value = qty * limit_price

    if not client.get_clock().is_open:
        raise ValueError("market is closed")

    if order_value > cash:
        raise ValueError(f"order value ${order_value:,.2f} exceeds cash ${cash:,.2f}")

    cash_after_pct = (cash - order_value) / equity * 100
    reserve = float(watchlist.get("cash_reserve_pct", 20))
    if cash_after_pct < reserve:
        raise ValueError(
            f"would breach cash reserve: post-trade cash {cash_after_pct:.2f}% < {reserve}%"
        )

    positions = {p.symbol: p for p in client.get_all_positions()}
    existing_value = float(positions[symbol.upper()].market_value) if symbol.upper() in positions else 0
    new_position_pct = (existing_value + order_value) / equity * 100
    cap = _symbol_cap(watchlist, symbol)
    if new_position_pct > cap:
        raise ValueError(
            f"would breach position cap for {symbol.upper()}: "
            f"post-trade {new_position_pct:.2f}% > {cap}%"
        )


def _place_limit(side: OrderSide, symbol: str, qty: float, limit_price: float) -> dict:
    client = _trading()
    watchlist = _load_watchlist()

    if side == OrderSide.BUY:
        _validate_buy(client, watchlist, symbol, qty, limit_price)
    elif not client.get_clock().is_open:
        raise ValueError("market is closed")

    req = LimitOrderRequest(
        symbol=symbol.upper(),
        qty=qty,
        side=side,
        time_in_force=TimeInForce.DAY,
        limit_price=round(limit_price, 2),
    )
    order = client.submit_order(req)
    return {
        "order_id": str(order.id),
        "symbol": order.symbol,
        "side": order.side.value,
        "qty": str(order.qty),
        "limit_price": str(order.limit_price),
        "status": order.status.value,
    }


def cmd_buy(symbol: str, qty: float, limit_price: float) -> dict:
    return _place_limit(OrderSide.BUY, symbol, qty, limit_price)


def cmd_sell(symbol: str, qty: float, limit_price: float) -> dict:
    return _place_limit(OrderSide.SELL, symbol, qty, limit_price)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 1

    action = argv[1].lower()
    try:
        if action == "status":
            out = cmd_status()
        elif action == "cancel-all":
            out = cmd_cancel_all()
        elif action == "close":
            out = cmd_close(argv[2])
        elif action == "buy":
            out = cmd_buy(argv[2], float(argv[3]), float(argv[4]))
        elif action == "sell":
            out = cmd_sell(argv[2], float(argv[3]), float(argv[4]))
        else:
            print(f"unknown action: {action}")
            print(__doc__)
            return 1
    except (IndexError, ValueError) as e:
        print(f"error: {e}")
        print(__doc__)
        return 1

    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
