"""Wait for market open, then place a limit buy within 0.2% of the live ask.

Usage:
    python scripts/auto_buy.py <SYMBOL> <QTY>
"""
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

sys.path.insert(0, str(ROOT / "scripts"))
from trade import _place_limit  # reuses watchlist/cap/reserve validation

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestQuoteRequest
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide

API_KEY = os.environ["APCA_API_KEY_ID"]
API_SECRET = os.environ["APCA_API_SECRET_KEY"]

POLL_SECONDS = 15
SLIPPAGE_PCT = 0.002  # +0.2% above ask, matches the operating-rule ceiling


def _wait_for_open(client: TradingClient) -> None:
    while True:
        clock = client.get_clock()
        if clock.is_open:
            return
        time.sleep(POLL_SECONDS)


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 1

    symbol = argv[1].upper()
    qty = float(argv[2])

    trading = TradingClient(API_KEY, API_SECRET, paper=True)
    data = StockHistoricalDataClient(API_KEY, API_SECRET)

    _wait_for_open(trading)

    quote = data.get_stock_latest_quote(
        StockLatestQuoteRequest(symbol_or_symbols=symbol)
    )[symbol]
    ask = float(quote.ask_price)
    if ask <= 0:
        print(f"error: bad ask price for {symbol}: {ask}")
        return 1

    limit_price = round(ask * (1 + SLIPPAGE_PCT), 2)
    result = _place_limit(OrderSide.BUY, symbol, qty, limit_price)
    print(json.dumps({"ask": ask, **result}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
