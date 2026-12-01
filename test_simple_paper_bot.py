import unittest
from simple_paper_bot import Candle, PaperAccount, breakout_signal

class SimpleBotTests(unittest.TestCase):
    def test_breakout_needs_price_above_previous_20_bar_high(self):
        bars = []
        for i in range(40):
            p = 100 + i * 0.01
            bars.append(Candle(i * 900, p, p + 0.2, p - 0.2, p + 0.05))
        bars.append(Candle(40 * 900, 100.5, 101.2, 100.4, 101.1))
        signal, volatility = breakout_signal(bars)
        self.assertTrue(signal)
        self.assertGreater(volatility, 0)

    def test_paper_account_opens_and_stops_position(self):
        account = PaperAccount()
        account.open("BTC/USD", 100, 2, 900)
        self.assertIn("BTC/USD", account.positions)
        p = account.positions["BTC/USD"]
        account.mark("BTC/USD", Candle(1800, 100, p.stop - 0.1, p.stop - 0.2, p.stop - 0.1))
        self.assertNotIn("BTC/USD", account.positions)
        self.assertEqual(account.closed[-1]["reason"], "stop")
        self.assertLess(account.closed[-1]["pnl"], 0)

    def test_maximum_three_positions(self):
        account = PaperAccount()
        for symbol in ("A", "B", "C", "D"):
            account.open(symbol, 10, 1, 900)
        self.assertEqual(len(account.positions), 3)

if __name__ == "__main__":
    unittest.main()
