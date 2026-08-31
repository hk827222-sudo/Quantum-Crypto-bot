"""
Mean Reversion / Scalping Strategy
Uses Bollinger Bands and RSI extremes for identifying oversold bounces and overbought pullbacks.
"""

import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class MeanReversionStrategy(BaseStrategy):
    """
    Bollinger Bands + RSI Reversion Strategy
    """

    DEFAULT_PARAMS = {
        "bb_period": 20,
        "bb_std": 2.0,
        "rsi_period": 14,
        "rsi_oversold": 44.0,
        "rsi_overbought": 56.0,
        "atr_multiplier": 1.1,
        "risk_reward_ratio": 2.4,
        "adx_max": 30.0
    }

    def __init__(self, params: dict = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="Mean Reversion (Bollinger + RSI)",
            description="Scalping and mean reversion when price touches Bollinger extremes with RSI confirmation.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        if df.empty or len(df) < 30:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient history")

        # Dynamic parameters
        bb_period = int(self.params.get("bb_period", 20))
        bb_std = float(self.params.get("bb_std", 2.0))
        rsi_period = int(self.params.get("rsi_period", 14))
        rsi_oversold = float(self.params.get("rsi_oversold", 40.0))
        rsi_overbought = float(self.params.get("rsi_overbought", 60.0))
        atr_multiplier = float(self.params.get("atr_multiplier", 1.1))
        rr_ratio = float(self.params.get("risk_reward_ratio", 2.4))
        adx_max = float(self.params.get("adx_max", 28.0))

        # Compute indicators
        df = TechnicalIndicators.add_bollinger_bands(df, bb_period, bb_std)
        df = TechnicalIndicators.add_rsi(df, rsi_period, output_col="rsi")
        df = TechnicalIndicators.add_atr(df, 14, output_col="atr")
        df = TechnicalIndicators.add_adx(df, 14)

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2]

        current_price = float(last_row["close"])
        open_price = float(last_row["open"])
        low_price = float(last_row["low"])
        high_price = float(last_row["high"])
        c_range = max(0.0001, high_price - low_price)

        bb_upper = float(last_row.get("bb_upper", current_price * 1.02))
        bb_lower = float(last_row.get("bb_lower", current_price * 0.98))
        bb_middle = float(last_row.get("bb_middle", current_price))
        rsi = float(last_row.get("rsi", 50.0))
        atr = float(last_row.get("atr", current_price * 0.015))
        adx = float(last_row.get("adx", 20.0))

        # Filter out runaway trends (ADX > 28)
        if adx > adx_max:
            return TradingSignal(action="HOLD", symbol=symbol, price=current_price, reason=f"ADX too high ({adx:.1f} > {adx_max}) for mean reversion")

        # 1. LONG: Oversold bounce off Lower BB + Bullish Pinbar
        prev_touched_lower = (prev_row["low"] <= prev_row.get("bb_lower", low_price) or low_price <= bb_lower)
        bullish_reversal = (current_price > open_price) and ((current_price - low_price) / c_range) >= 0.55 and (current_price >= bb_lower)

        if prev_touched_lower and bullish_reversal and (rsi <= rsi_oversold):
            sl_distance = atr_multiplier * atr
            sl_price = round(current_price - sl_distance, 4)
            tp_price = round(current_price + (sl_distance * rr_ratio), 4)

            return TradingSignal(
                action="BUY",
                symbol=symbol,
                price=current_price,
                confidence=0.95,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=f"Bollinger Reversal Long: Lower BB Rebound, RSI={rsi:.1f} (<= {rsi_oversold}), Pinbar Confirmation",
                extra_data={"rsi": rsi, "bb_lower": bb_lower, "adx": adx}
            )

        # 2. SHORT: Overbought rejection off Upper BB + Bearish Pinbar
        prev_touched_upper = (prev_row["high"] >= prev_row.get("bb_upper", high_price) or high_price >= bb_upper)
        bearish_reversal = (current_price < open_price) and ((high_price - current_price) / c_range) >= 0.55 and (current_price <= bb_upper)

        if prev_touched_upper and bearish_reversal and (rsi >= rsi_overbought):
            sl_distance = atr_multiplier * atr
            sl_price = round(current_price + sl_distance, 4)
            tp_price = round(current_price - (sl_distance * rr_ratio), 4)

            return TradingSignal(
                action="SELL",
                symbol=symbol,
                price=current_price,
                confidence=0.95,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=f"Bollinger Rejection Short: Upper BB Rejection, RSI={rsi:.1f} (>= {rsi_overbought}), Pinbar Confirmation",
                extra_data={"rsi": rsi, "bb_upper": bb_upper, "adx": adx}
            )

        return TradingSignal(action="HOLD", symbol=symbol, price=current_price, reason="No Bollinger extremes detected")
