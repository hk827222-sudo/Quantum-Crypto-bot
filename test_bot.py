"""
Unit & Integration Test Suite for CoinDCX Crypto Algo Bot
"""

import unittest
import pandas as pd
import numpy as np

from coindcx_client import CoinDCXClient
from indicators import TechnicalIndicators
from paper_engine import PaperTradingEngine
from risk_manager import RiskManager
from strategies import MomentumTrendStrategy, MeanReversionStrategy, BreakoutATRStrategy, SMCLiquidityFVGStrategy, BBOutsideTriggerStrategy, TripleSupertrendScalperStrategy, SidewaysRangeMasterStrategy
from backtester import Backtester


class TestCryptoAlgoBot(unittest.TestCase):

    def setUp(self):
        # Generate sample price series
        np.random.seed(42)
        n = 100
        closes = 60000.0 + np.cumsum(np.random.normal(10, 150, n))
        highs = closes + np.random.uniform(50, 200, n)
        lows = closes - np.random.uniform(50, 200, n)
        opens = (closes + np.random.normal(0, 50, n))
        volumes = np.random.uniform(10, 200, n)
        timestamps = [int(1700000000000 + i * 300000) for i in range(n)]

        self.df = pd.DataFrame({
            "timestamp": timestamps,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes
        })

    def test_signature_generation(self):
        """Test CoinDCX HMAC-SHA256 signature generator."""
        client = CoinDCXClient(api_key="mock_key", api_secret="mock_secret_key_12345")
        payload = {"side": "buy", "pair": "B-BTC_USDT", "timestamp": 1700000000000}
        sig = client._generate_signature(payload)
        self.assertTrue(isinstance(sig, str))
        self.assertEqual(len(sig), 64)  # SHA-256 is 64 hex characters

    def test_indicators(self):
        """Test all technical indicators calculations."""
        df_ind = TechnicalIndicators.apply_all(self.df.copy())
        
        self.assertIn("ema_9", df_ind.columns)
        self.assertIn("ema_21", df_ind.columns)
        self.assertIn("rsi", df_ind.columns)
        self.assertIn("supertrend", df_ind.columns)
        self.assertIn("supertrend_direction", df_ind.columns)
        self.assertIn("bb_upper", df_ind.columns)
        self.assertIn("macd_line", df_ind.columns)

        # Check RSI is in valid range 0 to 100
        latest_rsi = df_ind["rsi"].iloc[-1]
        self.assertTrue(0 <= latest_rsi <= 100)

    def test_strategies(self):
        """Test strategy evaluation and signal output."""
        strat_trend = MomentumTrendStrategy()
        sig = strat_trend.evaluate(self.df, "B-BTC_USDT")
        self.assertIn(sig.action, ["BUY", "SELL", "HOLD"])

        strat_mr = MeanReversionStrategy()
        sig_mr = strat_mr.evaluate(self.df, "B-BTC_USDT")
        self.assertIn(sig_mr.action, ["BUY", "SELL", "HOLD"])

        strat_bo = BreakoutATRStrategy()
        sig_bo = strat_bo.evaluate(self.df, "B-BTC_USDT")
        self.assertIn(sig_bo.action, ["BUY", "SELL", "HOLD"])

        strat_smc = SMCLiquidityFVGStrategy()
        sig_smc = strat_smc.evaluate(self.df, "B-BTC_USDT")
        self.assertIn(sig_smc.action, ["BUY", "SELL", "HOLD"])

        strat_tst = TripleSupertrendScalperStrategy()
        sig_tst = strat_tst.evaluate(self.df, "B-BTC_USDT")
        self.assertIn(sig_tst.action, ["BUY", "SELL", "HOLD"])

        strat_sideways = SidewaysRangeMasterStrategy()
        sig_sideways = strat_sideways.evaluate(self.df, "B-BTC_USDT")
        self.assertIn(sig_sideways.action, ["BUY", "SELL", "HOLD"])

    def test_paper_engine(self):
        """Test Paper trading simulation open, close and PnL calculation."""
        engine = PaperTradingEngine(storage_file="test_paper_data.json")
        engine.reset_account(10000.0)

        # 1. Open Long Position
        res = engine.open_position(
            pair="B-BTC_USDT",
            side="buy",
            quantity=0.1,
            current_price=60000.0,
            leverage=5,
            stop_loss_price=59000.0,
            take_profit_price=62000.0
        )
        self.assertEqual(res["status"], "success")
        pos_id = res["position"]["id"]
        self.assertEqual(len(engine.positions), 1)

        # 2. Update price in profit and close
        price_dict = {"B-BTC_USDT": 61000.0}
        engine.update_market_prices(price_dict)
        self.assertGreater(engine.positions[pos_id]["unrealized_pnl"], 0)

        close_res = engine.close_position(pos_id, 61000.0, reason="Take Profit Target")
        self.assertEqual(close_res["status"], "success")
        self.assertEqual(len(engine.positions), 0)
        self.assertGreater(engine.balance_usdt, 10000.0)

        # Clean test file
        import os
        if os.path.exists("test_paper_data.json"):
            os.remove("test_paper_data.json")

    def test_risk_manager(self):
        """Test risk sizing and trailing stop loss calculation."""
        rm = RiskManager()
        qty, sl, tp = rm.calculate_position_size(
            total_equity=10000.0,
            entry_price=60000.0,
            stop_loss_price=59000.0,
            leverage=5,
            pair="B-BTC_USDT"
        )
        self.assertGreater(qty, 0)
        self.assertEqual(sl, 59000.0)

        # Test Trailing SL
        pos = {
            "pair": "B-BTC_USDT",
            "side": "buy",
            "entry_price": 60000.0,
            "highest_price_seen": 62000.0,
            "stop_loss_price": 59000.0
        }
        new_sl = rm.update_trailing_stop_loss(pos, 61800.0)
        self.assertIsNotNone(new_sl)
        self.assertGreater(new_sl, 59000.0)

    def test_backtester(self):
        """Test backtester execution."""
        bt = Backtester(strategy_name="momentum_trend", initial_capital=10000.0)
        res = bt.run(df=self.df, pair="B-BTC_USDT")
        self.assertIn("win_rate_pct", res)
        self.assertIn("net_profit_usdt", res)
        self.assertIn("total_trades", res)

    def test_telegram_notifier(self):
        """Test Telegram Notifier formatting and dispatch logic."""
        from telegram_notifier import TelegramNotifier
        notifier = TelegramNotifier(bot_token="mock_token", chat_id="mock_chat", enabled=False)
        # Should not raise exception and should safely return False when disabled
        sent = notifier.send_message("Test message")
        self.assertFalse(sent)


if __name__ == "__main__":
    unittest.main()
