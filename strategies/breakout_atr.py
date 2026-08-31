"""
Volatility & Volume Breakout Strategy
Captures explosive breakouts from consolidation zones confirmed by Volume Spikes and ATR expansion.
"""

import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class BreakoutATRStrategy(BaseStrategy):
    """
    Donchian Channel / Range Breakout with Volume Confirmation
    """

    DEFAULT_PARAMS = {
        "lookback_period": 20,
        "atr_sl_multiplier": 1.5,
        "atr_tp_multiplier": 3.0,
        "risk_reward_ratio": 2.0
    }

    def __init__(self, params: dict = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="ATR Volume Breakout",
            description="Explosive breakout detection using 20-candle high/low breaks and volume spikes.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        lookback = int(self.params.get("lookback_period", 20))
        sl_m = float(self.params.get("atr_sl_multiplier", 1.5))
        tp_m = float(self.params.get("atr_tp_multiplier", 3.0))

        if df.empty or len(df) < lookback + 5:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient history")

        df = TechnicalIndicators.apply_all(df)
        df = TechnicalIndicators.add_ema(df, 50, output_col="ema_50")

        # Calculate Donchian Channel High and Low excluding current candle
        high_roll = df["high"].shift(1).rolling(window=lookback).max()
        low_roll = df["low"].shift(1).rolling(window=lookback).min()

        last_row = df.iloc[-1]
        current_price = float(last_row["close"])
        open_price = float(last_row["open"])
        low_price = float(last_row["low"])
        high_price = float(last_row["high"])
        c_range = max(0.0001, high_price - low_price)

        atr = float(last_row.get("atr", current_price * 0.015))
        vol_spike = bool(last_row.get("vol_spike", False))
        highest_prev = float(high_roll.iloc[-1])
        lowest_prev = float(low_roll.iloc[-1])

        ema_50 = float(last_row.get("ema_50", current_price))
        adx = float(last_row.get("adx", 20.0))
        rsi = float(last_row.get("rsi", 50.0))

        # Bullish Breakout: 20-bar high break + Volume Spike + > EMA50 + ADX >= 16
        bullish_body = ((current_price - open_price) / c_range) >= 0.50
        if current_price > highest_prev and current_price > ema_50 and bullish_body and vol_spike and adx >= 16.0 and (48.0 <= rsi <= 72.0):
            sl = round(current_price - (1.2 * atr), 4)
            tp = round(current_price + (2.8 * atr), 4)
            return TradingSignal(
                action="BUY",
                symbol=symbol,
                price=current_price,
                confidence=0.92,
                stop_loss=sl,
                take_profit=tp,
                strategy_name=self.name,
                reason=f"Bullish Breakout: Closed above {lookback}-bar High ({highest_prev:.2f}) > EMA50 with Volume Surge & ADX={adx:.1f}",
                extra_data={"breakout_level": highest_prev, "atr": atr}
            )

        # Bearish Breakdown: 20-bar low break + Volume Spike + < EMA50 + ADX >= 16
        bearish_body = ((open_price - current_price) / c_range) >= 0.50
        if current_price < lowest_prev and current_price < ema_50 and bearish_body and vol_spike and adx >= 16.0 and (28.0 <= rsi <= 52.0):
            sl = round(current_price + (1.2 * atr), 4)
            tp = round(current_price - (2.8 * atr), 4)
            return TradingSignal(
                action="SELL",
                symbol=symbol,
                price=current_price,
                confidence=0.92,
                stop_loss=sl,
                take_profit=tp,
                strategy_name=self.name,
                reason=f"Bearish Breakdown: Closed below {lookback}-bar Low ({lowest_prev:.2f}) < EMA50 with Volume Surge & ADX={adx:.1f}",
                extra_data={"breakout_level": lowest_prev, "atr": atr}
            )

        return TradingSignal(
            action="HOLD",
            symbol=symbol,
            price=current_price,
            strategy_name=self.name,
            reason=f"Inside range [{lowest_prev:.2f} - {highest_prev:.2f}]"
        )
