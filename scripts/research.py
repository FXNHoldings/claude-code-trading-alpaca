"""Read-only market research helpers for the trading agent.

Usage:
    python scripts/research.py account
    python scripts/research.py positions
    python scripts/research.py bars <SYMBOL> [days=10]
    python scripts/research.py news <SYMBOL> [limit=5]
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

API_KEY = os.environ["APCA_API_KEY_ID"]
API_SECRET = os.environ["APCA_API_SECRET_KEY"]
PAPER = "paper-api" in os.environ.get("APCA_BASE_URL", "")

from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.historical.news import NewsClient
from alpaca.data.requests import NewsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient


def _trading() -> TradingClient:
    return TradingClient(API_KEY, API_SECRET, paper=PAPER)


def _stock_data() -> StockHistoricalDataClient:
    return StockHistoricalDataClient(API_KEY, API_SECRET)


def _news() -> NewsClient:
    return NewsClient(API_KEY, API_SECRET)


def cmd_account() -> dict:
    acct = _trading().get_account()
    return {
        "status": acct.status,
        "cash": float(acct.cash),
        "equity": float(acct.equity),
        "buying_power": float(acct.buying_power),
        "portfolio_value": float(acct.portfolio_value),
        "pattern_day_trader": acct.pattern_day_trader,
    }


def cmd_positions() -> list:
    positions = _trading().get_all_positions()
    return [
        {
            "symbol": p.symbol,
            "qty": float(p.qty),
            "avg_entry_price": float(p.avg_entry_price),
            "current_price": float(p.current_price) if p.current_price else None,
            "market_value": float(p.market_value),
            "unrealized_pl": float(p.unrealized_pl),
            "unrealized_plpc": float(p.unrealized_plpc),
        }
        for p in positions
    ]


def cmd_bars(symbol: str, days: int = 10) -> list:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days * 2 + 5)
    req = StockBarsRequest(
        symbol_or_symbols=symbol.upper(),
        timeframe=TimeFrame.Day,
        start=start,
        end=end,
        limit=days,
        feed=DataFeed.IEX,
    )
    bars = _stock_data().get_stock_bars(req).data.get(symbol.upper(), [])
    return [
        {
            "timestamp": b.timestamp.isoformat(),
            "open": float(b.open),
            "high": float(b.high),
            "low": float(b.low),
            "close": float(b.close),
            "volume": int(b.volume),
        }
        for b in bars[-days:]
    ]


def cmd_news(symbol: str, limit: int = 5) -> list:
    req = NewsRequest(symbols=symbol.upper(), limit=limit)
    items = _news().get_news(req).data.get("news", [])
    return [
        {
            "headline": n.headline,
            "summary": n.summary,
            "author": n.author,
            "url": n.url,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in items
    ]


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 1

    action = argv[1].lower()
    try:
        if action == "account":
            out = cmd_account()
        elif action == "positions":
            out = cmd_positions()
        elif action == "bars":
            symbol = argv[2]
            days = int(argv[3]) if len(argv) > 3 else 10
            out = cmd_bars(symbol, days)
        elif action == "news":
            symbol = argv[2]
            limit = int(argv[3]) if len(argv) > 3 else 5
            out = cmd_news(symbol, limit)
        else:
            print(f"unknown action: {action}")
            print(__doc__)
            return 1
    except IndexError:
        print(__doc__)
        return 1

    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
