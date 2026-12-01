#!/usr/bin/env python3
"""Simple FX + crypto breakout paper bot. No order endpoints or credentials."""
from __future__ import annotations
import argparse, json, os, time, urllib.parse, urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path

START_BALANCE = 1000.0
RISK_FRACTION = 0.005
MAX_POSITIONS = 3
LOOKBACK = 20
POLL_SECONDS = 60
STATE_FILE = Path(os.environ.get("PAPER_STATE_FILE", "paper_state.json"))

@dataclass
class Candle:
    ts: int
    open: float
    high: float
    low: float
    close: float

@dataclass
class Position:
    symbol: str
    entry: float
    quantity: float
    stop: float
    target: float
    opened_at: int


def fetch_kraken(pair: str) -> list[Candle]:
    url = "https://api.kraken.com/0/public/OHLC?" + urllib.parse.urlencode({"pair": pair, "interval": 15})
    req = urllib.request.Request(url, headers={"User-Agent": "SimplePaperBot/1.0"})
    with urllib.request.urlopen(req, timeout=15) as response:
        payload = json.loads(response.read())
    if payload.get("error"):
        raise RuntimeError("; ".join(payload["error"]))
    key = next(k for k in payload["result"] if k != "last")
    rows = payload["result"][key][:-1]
    return [Candle(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows]


def fetch_yahoo(symbol: str) -> list[Candle]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range=5d&interval=15m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SimplePaperBot/1.0"})
    with urllib.request.urlopen(req, timeout=15) as response:
        payload = json.loads(response.read())
    result = payload["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    candles = []
    for i, ts in enumerate(result.get("timestamp") or []):
        values = [quote[k][i] for k in ("open", "high", "low", "close")]
        if all(v is not None for v in values):
            candles.append(Candle(int(ts), *(float(v) for v in values)))
    return candles[:-1]


def atr(candles: list[Candle], period: int = 14) -> float:
    trs = []
    for i in range(1, len(candles)):
        c, p = candles[i], candles[i - 1]
        trs.append(max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close)))
    if len(trs) < period:
        raise ValueError("Not enough candles to calculate ATR")
    return sum(trs[-period:]) / period


def breakout_signal(candles: list[Candle]) -> tuple[bool, float]:
    if len(candles) < LOOKBACK + 15:
        return False, 0.0
    last = candles[-1]
    prior_high = max(c.high for c in candles[-LOOKBACK - 1:-1])
    current_atr = atr(candles)
    return last.close > prior_high and last.close > last.open, current_atr


class PaperAccount:
    def __init__(self, state: dict | None = None):
        self.cash = float((state or {}).get("cash", START_BALANCE))
        self.positions = {k: Position(**v) for k, v in (state or {}).get("positions", {}).items()}
        self.closed = list((state or {}).get("closed", []))

    def open(self, symbol: str, price: float, volatility: float, ts: int):
        if symbol in self.positions or len(self.positions) >= MAX_POSITIONS or price <= 0:
            return
        stop_distance = 1.5 * volatility
        if stop_distance <= 0:
            return
        risk_cash = self.cash * RISK_FRACTION
        qty = min(risk_cash / stop_distance, self.cash / price)
        cost = qty * price
        if qty <= 0 or cost > self.cash:
            return
        self.cash -= cost
        self.positions[symbol] = Position(symbol, price, qty, price - stop_distance, price + 2 * stop_distance, ts)
        print(f"PAPER BUY {symbol} qty={qty:.6f} entry={price:.6f} stop={price-stop_distance:.6f} target={price+2*stop_distance:.6f}", flush=True)

    def mark(self, symbol: str, candle: Candle):
        p = self.positions.get(symbol)
        if not p or candle.ts <= p.opened_at:
            return
        exit_price = None
        reason = ""
        if candle.low <= p.stop:
            exit_price, reason = p.stop, "stop"
        elif candle.high >= p.target:
            exit_price, reason = p.target, "target"
        if exit_price is not None:
            proceeds = p.quantity * exit_price
            pnl = p.quantity * (exit_price - p.entry)
            self.cash += proceeds
            self.closed.append({"symbol": symbol, "entry": p.entry, "exit": exit_price, "quantity": p.quantity, "pnl": pnl, "reason": reason, "closed_at": candle.ts})
            del self.positions[symbol]
            print(f"PAPER SELL {symbol} exit={exit_price:.6f} pnl={pnl:+.2f} USDT ({reason})", flush=True)

    def equity(self, prices: dict[str, float]) -> float:
        return self.cash + sum(p.quantity * prices.get(s, p.entry) for s, p in self.positions.items())

    def save(self):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {"cash": self.cash, "positions": {k: asdict(v) for k, v in self.positions.items()}, "closed": self.closed}
        temporary = STATE_FILE.with_suffix(STATE_FILE.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2))
        temporary.replace(STATE_FILE)


def load_account() -> PaperAccount:
    if STATE_FILE.exists():
        return PaperAccount(json.loads(STATE_FILE.read_text()))
    return PaperAccount()


def run(once: bool = False):
    feeds = {
        "BTC/USD": lambda: fetch_kraken("XBTUSD"),
        "ETH/USD": lambda: fetch_kraken("ETHUSD"),
        "EUR/USD": lambda: fetch_yahoo("EURUSD=X"),
        "GBP/USD": lambda: fetch_yahoo("GBPUSD=X"),
    }
    account = load_account()
    print("SIMPLE PAPER BOT | 1,000 USDT starting balance | no real orders", flush=True)
    while True:
        prices = {}
        for symbol, fetch in feeds.items():
            try:
                bars = fetch()
                if not bars:
                    print(f"{symbol}: no completed candles", flush=True)
                    continue
                last = bars[-1]
                prices[symbol] = last.close
                account.mark(symbol, last)
                signal, vol = breakout_signal(bars)
                if signal:
                    account.open(symbol, last.close, vol, last.ts)
                print(f"{symbol}: {last.close:.6f} | candles={len(bars)}", flush=True)
            except Exception as exc:
                print(f"{symbol}: feed unavailable ({exc})", flush=True)
        equity = account.equity(prices)
        print(f"ACCOUNT cash={account.cash:.2f} USDT | equity={equity:.2f} USDT | open={len(account.positions)} | closed={len(account.closed)}", flush=True)
        account.save()
        if once:
            break
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simple FX + crypto breakout paper bot")
    parser.add_argument("--once", action="store_true", help="fetch one update and exit")
    args = parser.parse_args()
    run(once=args.once)
