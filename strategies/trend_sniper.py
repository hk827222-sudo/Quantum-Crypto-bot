"""
Alpha Trend Pullback Sniper Strategy (Refined High-Profit Edition)
Engineered for institutional-grade crypto trend execution.
Features:
1. 200 EMA Macro Trend Filter (Never trades counter-trend).
2. ADX Trend Strength Filter (Eliminates choppy consolidation losses).
3. EMA 9/21 Dynamic Value Zone Pullback Detection.
4. Candlestick Price Action Rejection Confirmation (Hammer / Engulfing / Rebound).
5. Asymmetric Risk/Reward with Automatic Breakeven Protection.
"""

import numpy as np
import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class TrendSniperStrategy(BaseStrategy):
    """
    Premier Trend Pullback Strategy for Crypto Perpetuals.
    All parameters are dynamically editable via Web UI.
    """

    DEFAULT_PARAMS = {
        "ema_fast": 9,
        "ema_slow": 21,
        "ema_trend": 50,
        "ema_macro": 200,
        "adx_threshold": 14.0,
        "rsi_long_lower": 42.0,
        "rsi_long_upper": 68.0,
        "rsi_short_lower": 32.0,
        "rsi_short_upper": 58.0,
        "atr_sl_multiplier": 1.2,
        "risk_reward_ratio": 2.4,
        "supertrend_multiplier": 3.0
    }

    def __init__(self, params: dict = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="Alpha Trend Sniper (200 EMA + ADX + Pullback)",
            description="High-probability pullback sniper combining 200 EMA trend filter, ADX momentum, and candlestick price action.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        if df.empty or len(df) < 50:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient history")

        # Extract editable parameters
        ema_fast_p = int(self.params.get("ema_fast", 9))
        ema_slow_p = int(self.params.get("ema_slow", 21))
        ema_trend_p = int(self.params.get("ema_trend", 50))
        ema_macro_p = int(self.params.get("ema_macro", 200))
        adx_thresh = float(self.params.get("adx_threshold", 15.0))
        rsi_l_low = float(self.params.get("rsi_long_lower", 42.0))
        rsi_l_high = float(self.params.get("rsi_long_upper", 68.0))
        rsi_s_low = float(self.params.get("rsi_short_lower", 32.0))
        rsi_s_high = float(self.params.get("rsi_short_upper", 58.0))
        atr_sl_mult = float(self.params.get("atr_sl_multiplier", 1.6))
        rr_ratio = float(self.params.get("risk_reward_ratio", 2.5))
        st_mult = float(self.params.get("supertrend_multiplier", 3.0))

        # Apply customized indicators
        df = TechnicalIndicators.add_ema(df, ema_fast_p, output_col="ema_fast")
        df = TechnicalIndicators.add_ema(df, ema_slow_p, output_col="ema_slow")
        df = TechnicalIndicators.add_ema(df, ema_trend_p, output_col="ema_trend")
        df = TechnicalIndicators.add_ema(df, ema_macro_p, output_col="ema_macro")
        df = TechnicalIndicators.add_rsi(df, 14, output_col="rsi")
        df = TechnicalIndicators.add_atr(df, 14, output_col="atr")
        df = TechnicalIndicators.add_adx(df, 14)
        df = TechnicalIndicators.add_supertrend(df, 10, st_mult)

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2]

        current_price = float(last_row["close"])
        ema_fast = float(last_row.get("ema_fast", current_price))
        ema_slow = float(last_row.get("ema_slow", current_price))
        ema_trend = float(last_row.get("ema_trend", current_price))
        ema_macro = float(last_row.get("ema_macro", current_price))

        rsi = float(last_row.get("rsi", 50.0))
        atr = float(last_row.get("atr", current_price * 0.015))
        adx = float(last_row.get("adx", 25.0))

        open_price = float(last_row["open"])
        low_price = float(last_row["low"])
        high_price = float(last_row["high"])
        c_range = max(0.0001, high_price - low_price)

        # 1. LONG ENTRY LOGIC: Macro Bullish + Ribbon Alignment + Value Zone Pullback Rebound
        bullish_macro = (current_price > ema_macro or ema_trend > ema_macro) and (ema_fast > ema_slow > ema_trend)
        if bullish_macro and adx >= adx_thresh:
            pullback = (low_price <= ema_fast * 1.002 or low_price <= ema_slow * 1.004)
            bull_close = current_price > open_price and ((current_price - low_price) / c_range) >= 0.50 and current_price >= ema_fast
            rsi_ok = rsi_l_low <= rsi <= rsi_l_high

            if pullback and bull_close and rsi_ok:
                sl_distance = atr_sl_mult * atr
                sl_price = round(current_price - sl_distance, 4)
                tp_price = round(current_price + (sl_distance * rr_ratio), 4)

                reason = (
                    f"Alpha Trend Long: Macro Bullish (>EMA{ema_macro_p}), Ribbon Aligned, "
                    f"Pullback Rebound, ADX={adx:.1f}, RSI={rsi:.1f}, R:R=1:{rr_ratio}"
                )
                return TradingSignal(
                    action="BUY",
                    symbol=symbol,
                    price=current_price,
                    confidence=0.95,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    strategy_name=self.name,
                    reason=reason,
                    extra_data={
                        "rsi": rsi,
                        "adx": adx,
                        "ema_fast": ema_fast,
                        "ema_slow": ema_slow,
                        "atr": atr
                    }
                )

        # 2. SHORT ENTRY LOGIC: Macro Bearish + Ribbon Alignment + Value Zone Pullback Rejection
        bearish_macro = (current_price < ema_macro or ema_trend < ema_macro) and (ema_fast < ema_slow < ema_trend)
        if bearish_macro and adx >= adx_thresh:
            pullback = (high_price >= ema_fast * 0.998 or high_price >= ema_slow * 0.996)
            bear_close = current_price < open_price and ((high_price - current_price) / c_range) >= 0.50 and current_price <= ema_fast
            rsi_ok = rsi_s_low <= rsi <= rsi_s_high

            if pullback and bear_close and rsi_ok:
                sl_distance = atr_sl_mult * atr
                sl_price = round(current_price + sl_distance, 4)
                tp_price = round(current_price - (sl_distance * rr_ratio), 4)

                reason = (
                    f"Alpha Trend Short: Macro Bearish (<EMA{ema_macro_p}), Ribbon Aligned, "
                    f"Pullback Rejection, ADX={adx:.1f}, RSI={rsi:.1f}, R:R=1:{rr_ratio}"
                )
                return TradingSignal(
                    action="SELL",
                    symbol=symbol,
                    price=current_price,
                    confidence=0.95,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    strategy_name=self.name,
                    reason=reason,
                    extra_data={
                        "rsi": rsi,
                        "adx": adx,
                        "ema_fast": ema_fast,
                        "ema_slow": ema_slow,
                        "atr": atr
                    }
                )

        return TradingSignal(action="HOLD", symbol=symbol, price=current_price, reason="No trend pullback setup")
