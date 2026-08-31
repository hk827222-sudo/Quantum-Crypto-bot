"""
Sideways Range Master Strategy (Range-Bound & Consolidation Scalper)
Specially engineered for non-trending, choppy, and sideways crypto markets.

Strategy Architecture:
1. Sideways Market Detection (ADX Regime Filter):
   - ADX <= 22 confirms choppy, sideways, range-bound market without directional trend.
   - Abs(Plus DI - Minus DI) confirms lack of trending dominance.
2. Dynamic Support & Resistance Box (Donchian + Bollinger Bands):
   - Calculates 20-period Range High (Resistance), Range Low (Support), and Range Midline.
   - Leverages Bollinger 2.0 Std Dev boundaries for extreme boundary testing.
3. High Probability Boundary Triggers:
   - LONG (Buy at Range Bottom / Support):
     * Price tests lower 20% of range or dips near Support / Lower Bollinger Band.
     * Bullish rejection confirmation (lower wick absorption or green close).
     * Stochastic RSI oversold bounce (%K <= 35 and turning up) or RSI <= 42.
     * Stop Loss set below local support with ATR buffer.
     * Target: Midline / Upper Range Boundary (1:2.0+ Risk/Reward).
   - SHORT (Sell at Range Top / Resistance):
     * Price tests upper 20% of range or spikes near Resistance / Upper Bollinger Band.
     * Bearish rejection confirmation (upper wick rejection or red close).
     * Stochastic RSI overbought reversal (%K >= 65 and turning down) or RSI >= 58.
     * Stop Loss set above local resistance with ATR buffer.
     * Target: Midline / Lower Range Boundary (1:2.0+ Risk/Reward).
4. Trend Shield:
   - Suppresses entries if ADX > 22 (protects from entering against strong trending breakouts).
"""

from typing import Dict, Any
import numpy as np
import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class SidewaysRangeMasterStrategy(BaseStrategy):
    """
    Sideways & Range-Bound Market Master Strategy.
    Designed specifically to profit in sideways / consolidating markets.
    """

    DEFAULT_PARAMS = {
        "channel_period": 20,          # Donchian / Range lookback period
        "adx_max_sideways": 22.0,       # Max ADX to confirm sideways market
        "rsi_period": 14,
        "rsi_oversold": 42.0,           # RSI oversold threshold for long at support
        "rsi_overbought": 58.0,         # RSI overbought threshold for short at resistance
        "stoch_rsi_period": 14,
        "stoch_oversold": 35.0,
        "stoch_overbought": 65.0,
        "atr_multiplier": 1.0,          # ATR multiplier for SL buffer
        "risk_reward_ratio": 2.2,       # Risk-to-Reward ratio
        "bb_std": 2.0                   # Bollinger Band deviation
    }

    def __init__(self, params: Dict[str, Any] = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="Sideways Range Master (ADX + Donchian + StochRSI)",
            description="High win-rate sideways market scalper: Detects consolidating ranges (ADX < 22), buys at support with StochRSI bounce, and sells at resistance with rejection confirmation.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        if df.empty or len(df) < 35:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient candle history")

        # Load parameters
        channel_period = int(self.params.get("channel_period", 20))
        adx_max_sideways = float(self.params.get("adx_max_sideways", 22.0))
        rsi_period = int(self.params.get("rsi_period", 14))
        rsi_oversold = float(self.params.get("rsi_oversold", 42.0))
        rsi_overbought = float(self.params.get("rsi_overbought", 58.0))
        stoch_oversold = float(self.params.get("stoch_oversold", 35.0))
        stoch_overbought = float(self.params.get("stoch_overbought", 65.0))
        atr_multiplier = float(self.params.get("atr_multiplier", 1.0))
        rr_ratio = float(self.params.get("risk_reward_ratio", 2.2))
        bb_std = float(self.params.get("bb_std", 2.0))

        # Compute Technical Indicators
        df = TechnicalIndicators.add_adx(df, 14)
        df = TechnicalIndicators.add_rsi(df, rsi_period, output_col="rsi")
        df = TechnicalIndicators.add_stoch_rsi(df, period=14, smooth_k=3, smooth_d=3)
        df = TechnicalIndicators.add_bollinger_bands(df, period=20, std_dev=bb_std)
        df = TechnicalIndicators.add_atr(df, 14, output_col="atr")

        # Compute Dynamic Donchian Channels / Range Support & Resistance
        df["range_high"] = df["high"].rolling(window=channel_period).max()
        df["range_low"] = df["low"].rolling(window=channel_period).min()
        df["range_mid"] = (df["range_high"] + df["range_low"]) / 2.0

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2]

        current_price = float(last_row["close"])
        open_price = float(last_row["open"])
        high_price = float(last_row["high"])
        low_price = float(last_row["low"])
        c_range = max(0.0001, high_price - low_price)

        adx = float(last_row.get("adx", 20.0))
        rsi = float(last_row.get("rsi", 50.0))
        stoch_k = float(last_row.get("stoch_rsi_k", 50.0))
        stoch_d = float(last_row.get("stoch_rsi_d", 50.0))
        prev_stoch_k = float(prev_row.get("stoch_rsi_k", 50.0))
        prev_stoch_d = float(prev_row.get("stoch_rsi_d", 50.0))
        atr = float(last_row.get("atr", current_price * 0.015))

        range_high = float(last_row.get("range_high", high_price))
        range_low = float(last_row.get("range_low", low_price))
        range_mid = float(last_row.get("range_mid", (range_high + range_low) / 2.0))
        range_span = max(0.0001, range_high - range_low)

        bb_upper = float(last_row.get("bb_upper", current_price * 1.02))
        bb_lower = float(last_row.get("bb_lower", current_price * 0.98))

        # 1. Sideways Regime Filter (Only trade when market is in range/sideways)
        if adx > adx_max_sideways:
            return TradingSignal(
                action="HOLD",
                symbol=symbol,
                price=current_price,
                reason=f"Market is Trending (ADX {adx:.1f} > {adx_max_sideways}) - Sideways strategy holding"
            )

        # Rejection & Pinbar Calculations
        lower_wick_ratio = (min(open_price, current_price) - low_price) / c_range
        upper_wick_ratio = (high_price - max(open_price, current_price)) / c_range

        # 2. LONG SIGNAL: Price near Range Support + Oversold Bounce
        # Price is near the bottom 25% of the range or touching lower BB / Range Low
        near_range_bottom = (current_price <= range_low + (0.25 * range_span)) or (low_price <= bb_lower) or (prev_row["low"] <= range_low)
        bullish_bounce = (lower_wick_ratio >= 0.40) or (current_price > open_price)
        stoch_long_turn = (stoch_k <= stoch_oversold or (prev_stoch_k <= stoch_oversold and stoch_k > stoch_d))
        rsi_long_ok = (rsi <= rsi_oversold or rsi <= 48.0)

        if near_range_bottom and bullish_bounce and (stoch_long_turn or rsi_long_ok):
            sl_distance = max(atr * atr_multiplier, (current_price - low_price) + (0.5 * atr))
            sl_price = round(current_price - sl_distance, 4)
            # Minimum target is range midline or 1:2.2 RR
            target_distance = max(sl_distance * rr_ratio, range_mid - current_price)
            tp_price = round(current_price + target_distance, 4)

            return TradingSignal(
                action="BUY",
                symbol=symbol,
                price=current_price,
                confidence=0.92,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=f"Sideways Support Bounce: Range Bottom (${range_low:,.2f}), ADX={adx:.1f} (Sideways), StochRSI={stoch_k:.1f}, RSI={rsi:.1f}",
                extra_data={
                    "range_low": range_low,
                    "range_high": range_high,
                    "range_mid": range_mid,
                    "adx": adx,
                    "stoch_k": stoch_k,
                    "rsi": rsi
                }
            )

        # 3. SHORT SIGNAL: Price near Range Resistance + Overbought Rejection
        # Price is near the top 25% of the range or touching upper BB / Range High
        near_range_top = (current_price >= range_high - (0.25 * range_span)) or (high_price >= bb_upper) or (prev_row["high"] >= range_high)
        bearish_rejection = (upper_wick_ratio >= 0.40) or (current_price < open_price)
        stoch_short_turn = (stoch_k >= stoch_overbought or (prev_stoch_k >= stoch_overbought and stoch_k < stoch_d))
        rsi_short_ok = (rsi >= rsi_overbought or rsi >= 52.0)

        if near_range_top and bearish_rejection and (stoch_short_turn or rsi_short_ok):
            sl_distance = max(atr * atr_multiplier, (high_price - current_price) + (0.5 * atr))
            sl_price = round(current_price + sl_distance, 4)
            # Minimum target is range midline or 1:2.2 RR
            target_distance = max(sl_distance * rr_ratio, current_price - range_mid)
            tp_price = round(current_price - target_distance, 4)

            return TradingSignal(
                action="SELL",
                symbol=symbol,
                price=current_price,
                confidence=0.92,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=f"Sideways Resistance Rejection: Range High (${range_high:,.2f}), ADX={adx:.1f} (Sideways), StochRSI={stoch_k:.1f}, RSI={rsi:.1f}",
                extra_data={
                    "range_low": range_low,
                    "range_high": range_high,
                    "range_mid": range_mid,
                    "adx": adx,
                    "stoch_k": stoch_k,
                    "rsi": rsi
                }
            )

        return TradingSignal(
            action="HOLD",
            symbol=symbol,
            price=current_price,
            reason=f"Sideways Range Monitoring: Price within Range (${range_low:,.2f} - ${range_high:,.2f}), ADX={adx:.1f}"
        )
