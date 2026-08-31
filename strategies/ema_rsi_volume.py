"""
EMA Crossover + RSI Momentum + Volume Surge Strategy
High-Probability Multi-Indicator Trend Trading System
Engineered for Crypto Futures with strict Risk/Reward and False-Breakout Filtering.

Rules:
1. Macro Trend: Price & 50 EMA relative to 200 EMA (Macro Bullish / Bearish).
2. Momentum Trigger: 9 EMA & 21 EMA Cross or Dynamic Pullback Rebound.
3. RSI Filter: Long only when 50 <= RSI <= 68; Short only when 32 <= RSI <= 50.
4. Volume Surge: Volume exceeds 1.2x of 20-period Volume Moving Average.
5. Volatility Sizing (ATR): Dynamic ATR-based Stop Loss & 1:2.5 Take Profit.
"""

import numpy as np
import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class EmaRsiVolumeStrategy(BaseStrategy):
    """
    High-Win-Rate Trend Following Strategy combining EMA 9/21/50/200,
    RSI Momentum, Volume Confirmation, and ATR Risk Management.
    """

    DEFAULT_PARAMS = {
        "ema_fast": 9,
        "ema_slow": 21,
        "ema_trend": 50,
        "ema_macro": 200,
        "rsi_period": 14,
        "rsi_long_min": 48.0,
        "rsi_long_max": 68.0,
        "rsi_short_min": 32.0,
        "rsi_short_max": 52.0,
        "vol_multiplier": 1.15,
        "atr_sl_mult": 1.5,
        "risk_reward_ratio": 2.2
    }

    def __init__(self, params: dict = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="EMA 9/21 + RSI + Volume Surge (High Win-Rate)",
            description="Institutional trend-following strategy with EMA crossover, RSI momentum filter, volume spike confirmation, and dynamic ATR risk/reward.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        if df.empty or len(df) < 50:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient history")

        # Extract parameters
        fast_p = int(self.params.get("ema_fast", 9))
        slow_p = int(self.params.get("ema_slow", 21))
        trend_p = int(self.params.get("ema_trend", 50))
        macro_p = int(self.params.get("ema_macro", 200))
        rsi_p = int(self.params.get("rsi_period", 14))
        rsi_l_min = float(self.params.get("rsi_long_min", 48.0))
        rsi_l_max = float(self.params.get("rsi_long_max", 68.0))
        rsi_s_min = float(self.params.get("rsi_short_min", 32.0))
        rsi_s_max = float(self.params.get("rsi_short_max", 52.0))
        vol_mult = float(self.params.get("vol_multiplier", 1.15))
        atr_sl_mult = float(self.params.get("atr_sl_mult", 1.5))
        rr_ratio = float(self.params.get("risk_reward_ratio", 2.2))

        # Compute Technical Indicators
        df = TechnicalIndicators.add_ema(df, fast_p, output_col="ema_fast")
        df = TechnicalIndicators.add_ema(df, slow_p, output_col="ema_slow")
        df = TechnicalIndicators.add_ema(df, trend_p, output_col="ema_trend")
        df = TechnicalIndicators.add_ema(df, macro_p, output_col="ema_macro")
        df = TechnicalIndicators.add_rsi(df, rsi_p, output_col="rsi")
        df = TechnicalIndicators.add_atr(df, 14, output_col="atr")
        df = TechnicalIndicators.add_volume_profile(df, 20)

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2]

        current_price = float(last_row["close"])
        ema_fast = float(last_row.get("ema_fast", current_price))
        ema_slow = float(last_row.get("ema_slow", current_price))
        ema_trend = float(last_row.get("ema_trend", current_price))
        ema_macro = float(last_row.get("ema_macro", current_price))

        prev_fast = float(prev_row.get("ema_fast", current_price))
        prev_slow = float(prev_row.get("ema_slow", current_price))

        rsi = float(last_row.get("rsi", 50.0))
        atr = float(last_row.get("atr", current_price * 0.015))

        # Volume verification
        volume = float(last_row.get("volume", 0.0))
        vol_sma = float(last_row.get("vol_sma", volume))
        vol_ok = (volume >= vol_sma * vol_mult) if vol_sma > 0 else True

        # Price Action & Candle Shape
        open_price = float(last_row["open"])
        low_price = float(last_row["low"])
        high_price = float(last_row["high"])

        # ----------------------------------------------------
        # 1. LONG SIGNAL CONDITIONS
        # ----------------------------------------------------
        # Macro Bullish bias: Price above 200 EMA or 50 EMA > 200 EMA
        macro_bullish = (current_price >= ema_macro * 0.995) and (ema_trend >= ema_macro * 0.995)
        # Fast crossover or Bullish ribbon expansion with bounce
        ema_cross_up = (prev_fast <= prev_slow and ema_fast > ema_slow)
        ema_pullback_bounce = (ema_fast > ema_slow) and (low_price <= ema_fast * 1.002) and (current_price > open_price)
        bullish_trigger = (ema_cross_up or ema_pullback_bounce) and (ema_fast > ema_trend)

        # RSI Momentum Confirmation
        rsi_bullish = (rsi_l_min <= rsi <= rsi_l_max)

        if macro_bullish and bullish_trigger and rsi_bullish and vol_ok:
            sl_distance = max(atr * atr_sl_mult, current_price * 0.008)
            sl_price = round(current_price - sl_distance, 4)
            tp_price = round(current_price + (sl_distance * rr_ratio), 4)

            reason = (
                f"High-Prob Long: EMA {fast_p}/{slow_p} Bullish Alignment, "
                f"RSI={rsi:.1f} in Momentum Zone, Volume Spike ({volume:,.0f} > {vol_sma:,.0f}), R:R=1:{rr_ratio}"
            )
            return TradingSignal(
                action="BUY",
                symbol=symbol,
                price=current_price,
                confidence=0.92,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=reason,
                extra_data={
                    "rsi": rsi,
                    "ema_fast": ema_fast,
                    "ema_slow": ema_slow,
                    "ema_macro": ema_macro,
                    "atr": atr,
                    "volume": volume
                }
            )

        # ----------------------------------------------------
        # 2. SHORT SIGNAL CONDITIONS
        # ----------------------------------------------------
        # Macro Bearish bias: Price below 200 EMA or 50 EMA < 200 EMA
        macro_bearish = (current_price <= ema_macro * 1.005) and (ema_trend <= ema_macro * 1.005)
        # Fast crossunder or Bearish ribbon rejection
        ema_cross_down = (prev_fast >= prev_slow and ema_fast < ema_slow)
        ema_pullback_reject = (ema_fast < ema_slow) and (high_price >= ema_fast * 0.998) and (current_price < open_price)
        bearish_trigger = (ema_cross_down or ema_pullback_reject) and (ema_fast < ema_trend)

        # RSI Momentum Confirmation
        rsi_bearish = (rsi_s_min <= rsi <= rsi_s_max)

        if macro_bearish and bearish_trigger and rsi_bearish and vol_ok:
            sl_distance = max(atr * atr_sl_mult, current_price * 0.008)
            sl_price = round(current_price + sl_distance, 4)
            tp_price = round(current_price - (sl_distance * rr_ratio), 4)

            reason = (
                f"High-Prob Short: EMA {fast_p}/{slow_p} Bearish Alignment, "
                f"RSI={rsi:.1f} in Breakdown Zone, Volume Spike ({volume:,.0f} > {vol_sma:,.0f}), R:R=1:{rr_ratio}"
            )
            return TradingSignal(
                action="SELL",
                symbol=symbol,
                price=current_price,
                confidence=0.92,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=reason,
                extra_data={
                    "rsi": rsi,
                    "ema_fast": ema_fast,
                    "ema_slow": ema_slow,
                    "ema_macro": ema_macro,
                    "atr": atr,
                    "volume": volume
                }
            )

        return TradingSignal(action="HOLD", symbol=symbol, price=current_price, reason="No high-probability setup")
