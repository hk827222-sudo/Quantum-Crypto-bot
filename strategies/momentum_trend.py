"""
Momentum & Trend Following Strategy
Combines Supertrend (ATR-based trend filter), EMA 9/21 Crossover, and RSI Momentum.
Optimized for high-probability Crypto Futures swing and trend trades.
"""

import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class MomentumTrendStrategy(BaseStrategy):
    """
    Supertrend + Dual EMA + RSI Filter Strategy
    """

    DEFAULT_PARAMS = {
        "supertrend_period": 10,
        "supertrend_multiplier": 3.0,
        "ema_fast": 9,
        "ema_slow": 21,
        "rsi_filter_min": 42.0,
        "rsi_filter_max": 68.0,
        "atr_sl_multiplier": 1.2,
        "risk_reward_ratio": 2.4
    }

    def __init__(self, params: dict = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="Momentum Trend (Supertrend + EMA + RSI)",
            description="Trend following using Supertrend with EMA 9/21 cross confirmation and RSI momentum filter.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        if df.empty or len(df) < 30:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient candle history")

        # Apply customized indicators
        st_p = int(self.params.get("supertrend_period", 10))
        st_m = float(self.params.get("supertrend_multiplier", 3.0))
        ema_f = int(self.params.get("ema_fast", 9))
        ema_s = int(self.params.get("ema_slow", 21))
        rr = float(self.params.get("risk_reward_ratio", 2.0))
        sl_m = float(self.params.get("atr_sl_multiplier", 1.5))

        df = TechnicalIndicators.add_supertrend(df, st_p, st_m)
        df = TechnicalIndicators.add_ema(df, ema_f, output_col="ema_9")
        df = TechnicalIndicators.add_ema(df, ema_s, output_col="ema_21")
        df = TechnicalIndicators.add_ema(df, 50, output_col="ema_50")
        df = TechnicalIndicators.add_rsi(df, 14, output_col="rsi")
        df = TechnicalIndicators.add_atr(df, 14, output_col="atr")
        df = TechnicalIndicators.add_adx(df, 14)

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2]

        current_price = float(last_row["close"])
        open_price = float(last_row["open"])
        low_price = float(last_row["low"])
        high_price = float(last_row["high"])

        supertrend_dir = int(last_row.get("supertrend_direction", 1))
        prev_supertrend_dir = int(prev_row.get("supertrend_direction", 1))

        ema_9 = float(last_row.get("ema_9", current_price))
        ema_21 = float(last_row.get("ema_21", current_price))
        ema_50 = float(last_row.get("ema_50", current_price))

        rsi = float(last_row.get("rsi", 50.0))
        atr = float(last_row.get("atr", current_price * 0.015))
        adx = float(last_row.get("adx", 20.0))

        # 1. LONG SIGNAL (BUY)
        if supertrend_dir == 1 and ema_9 > ema_21 and current_price > ema_50 and adx >= 14.0:
            supertrend_flip_up = (prev_supertrend_dir == -1 and supertrend_dir == 1)
            pullback_bounce = (low_price <= ema_9 * 1.003 and current_price > open_price and current_price > ema_9)

            if (supertrend_flip_up or pullback_bounce) and (44.0 <= rsi <= 66.0):
                sl = round(current_price - (1.2 * atr), 4)
                tp = round(current_price + (2.8 * atr), 4)
                reason = f"Supertrend Bullish: Direction=1, EMA9 ({ema_9:.2f}) > EMA21 ({ema_21:.2f}) > EMA50, ADX={adx:.1f}, RSI={rsi:.1f}"
                return TradingSignal(
                    action="BUY",
                    symbol=symbol,
                    price=current_price,
                    confidence=0.92,
                    stop_loss=sl,
                    take_profit=tp,
                    strategy_name=self.name,
                    reason=reason,
                    extra_data={"rsi": rsi, "atr": atr, "ema_9": ema_9, "ema_21": ema_21}
                )

        # 2. SHORT SIGNAL (SELL)
        if supertrend_dir == -1 and ema_9 < ema_21 and current_price < ema_50 and adx >= 14.0:
            supertrend_flip_down = (prev_supertrend_dir == 1 and supertrend_dir == -1)
            pullback_bounce = (high_price >= ema_9 * 0.997 and current_price < open_price and current_price < ema_9)

            if (supertrend_flip_down or pullback_bounce) and (34.0 <= rsi <= 56.0):
                sl = round(current_price + (1.2 * atr), 4)
                tp = round(current_price - (2.8 * atr), 4)
                reason = f"Supertrend Bearish: Direction=-1, EMA9 ({ema_9:.2f}) < EMA21 ({ema_21:.2f}) < EMA50, ADX={adx:.1f}, RSI={rsi:.1f}"
                return TradingSignal(
                    action="SELL",
                    symbol=symbol,
                    price=current_price,
                    confidence=0.92,
                    stop_loss=sl,
                    take_profit=tp,
                    strategy_name=self.name,
                    reason=reason,
                    extra_data={"rsi": rsi, "atr": atr, "ema_9": ema_9, "ema_21": ema_21}
                )

        return TradingSignal(action="HOLD", symbol=symbol, price=current_price, reason="Supertrend criteria neutral")
