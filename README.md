# Simple FX + Crypto Paper Bot

A deliberately small paper-trading prototype: one breakout strategy, one simulated 1,000 USDT account, and no real order execution.

## Markets
- BTC/USD and ETH/USD: Kraken public OHLC data.
- EUR/USD and GBP/USD: Yahoo Finance public chart data (unofficial and may be delayed or unavailable).

## Rules
- Completed 15-minute candles.
- Buy after a bullish close above the previous 20-candle high.
- Stop: 1.5 x ATR(14); target: 2 x stop distance.
- Risk budget: 0.5% of available cash per trade.
- Maximum three simultaneous positions; no leverage or shorting.
- If stop and target are both touched in one candle, stop is assumed first.

## Safety
No exchange/broker accounts, API keys, wallets, signing or live-order endpoints. All orders are simulated. This is a software test, not a profitability claim. Spread, slippage, commissions and financing are not modelled, so results are optimistic.

## Run locally
Python 3.10+; standard library only:
```bash
python simple_paper_bot.py --once
python simple_paper_bot.py
python -m unittest -v
```

## Render
The Render Blueprint defines a continuously running background worker and a 1 GB persistent disk. It stores the paper account at `/var/data/paper_state.json`. The worker checks every 60 seconds. Feed failures are logged and retried on the next cycle.
