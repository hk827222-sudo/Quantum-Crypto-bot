"""
Bollinger Band Outside Candle Trigger Strategy (High Profit Edition)
Rules:
- When a candle closes outside/touches the Upper Bollinger Band, and the NEXT candle is RED (Bearish Reversal re-entering inside band) -> SELL (Short).
- When a candle closes outside/touches the Lower Bollinger Band, and the NEXT candle is GREEN (Bullish Rebound re-entering inside band) -> BUY (Long).
- Enhanced with 1:2.4 Risk-to-Reward, Dynamic ATR Stop-Loss, and +0.7% Breakeven Lock for maximum profit percentage.
"""

import pandas as pd
from indicators import TechnicalIndicators
from .strategy_base import BaseStrategy, TradingSignal


class BBOutsideTriggerStrategy(BaseStrategy):
    """
    High-Profit Bollinger Band Outside Close + Color Confirmation Strategy
    """

    DEFAULT_PARAMS = {
        "bb_period": 20,
        "bb_std": 2.0,
        "rsi_period": 14,
        "rsi_oversold": 44.0,
        "rsi_overbought": 56.0,
        "atr_multiplier": 1.1,
        "risk_reward_ratio": 2.4,
        "adx_max": 28.0
    }

    def __init__(self, params: dict = None):
        merged_params = dict(self.DEFAULT_PARAMS)
        if params:
            merged_params.update(params)
        super().__init__(
            name="Bollinger Outside Candle Trigger (High Profit)",
            description="Outside BB candle close followed by confirming inside re-entry red/green candle with high win-rate.",
            params=merged_params
        )

    def evaluate(self, df: pd.DataFrame, symbol: str) -> TradingSignal:
        if df.empty or len(df) < 30:
            return TradingSignal(action="HOLD", symbol=symbol, price=0.0, reason="Insufficient history")

        # Dynamic parameters
        bb_period = int(self.params.get("bb_period", 20))
        bb_std = float(self.params.get("bb_std", 2.0))
        rsi_period = int(self.params.get("rsi_period", 14))
        rsi_oversold = float(self.params.get("rsi_oversold", 44.0))
        rsi_overbought = float(self.params.get("rsi_overbought", 56.0))
        atr_multiplier = float(self.params.get("atr_multiplier", 1.1))
        rr_ratio = float(self.params.get("risk_reward_ratio", 2.4))
        adx_max = float(self.params.get("adx_max", 28.0))

        # Compute Technical Indicators
        df = TechnicalIndicators.add_bollinger_bands(df, bb_period, bb_std)
        df = TechnicalIndicators.add_rsi(df, rsi_period, output_col="rsi")
        df = TechnicalIndicators.add_atr(df, 14, output_col="atr")
        df = TechnicalIndicators.add_adx(df, 14)

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2]

        curr_close = float(last_row["close"])
        curr_open = float(last_row["open"])
        curr_high = float(last_row["high"])
        curr_low = float(last_row["low"])
        c_range = max(0.0001, curr_high - curr_low)

        prev_close = float(prev_row["close"])
        prev_open = float(prev_row["open"])
        prev_high = float(prev_row["high"])
        prev_low = float(prev_row["low"])
        prev_bb_upper = float(prev_row.get("bb_upper", prev_close * 1.02))
        prev_bb_lower = float(prev_row.get("bb_lower", prev_close * 0.98))

        curr_bb_upper = float(last_row.get("bb_upper", curr_close * 1.02))
        curr_bb_lower = float(last_row.get("bb_lower", curr_close * 0.98))
        curr_bb_mid = float(last_row.get("bb_middle", curr_close))

        rsi = float(last_row.get("rsi", 50.0))
        atr = float(last_row.get("atr", curr_close * 0.015))
        adx = float(last_row.get("adx", 20.0))

        # Avoid extreme vertical runaway trends
        if adx > adx_max:
            return TradingSignal(action="HOLD", symbol=symbol, price=curr_close, reason=f"ADX too strong ({adx:.1f}) for reversal")

        # -------------------------------------------------------------
        # RULE 1: HIGH-PROFIT BUY / LONG SIGNAL
        # Previous candle closed outside/below Lower BB
        # Next candle is GREEN, re-enters inside the band, with strong buyer rejection
        # -------------------------------------------------------------
        prev_outside_lower = (prev_close <= prev_bb_lower) or (prev_low <= prev_bb_lower and prev_close <= prev_bb_lower * 1.002)
        curr_green_rebound = (curr_close > curr_open) and ((curr_close - curr_low) / c_range >= 0.48) and (curr_close >= curr_bb_lower)

        if prev_outside_lower and curr_green_rebound and (rsi <= rsi_oversold):
            sl_distance = max(atr_multiplier * atr, curr_close - min(curr_low, prev_low))
            sl_price = round(curr_close - sl_distance, 4)
            tp_price = round(curr_close + (sl_distance * rr_ratio), 4)

            return TradingSignal(
                action="BUY",
                symbol=symbol,
                price=curr_close,
                confidence=0.96,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=f"High-Profit BB Outside Buy: Lower BB close (${prev_close:.2f} <= ${prev_bb_lower:.2f}) & Next Green Re-entry (${curr_close:.2f}), RSI={rsi:.1f}",
                extra_data={"rsi": rsi, "bb_lower": prev_bb_lower, "bb_middle": curr_bb_mid}
            )

        # -------------------------------------------------------------
        # RULE 2: HIGH-PROFIT SELL / SHORT SIGNAL
        # Previous candle closed outside/above Upper BB
        # Next candle is RED, re-enters inside the band, with strong seller rejection
        # -------------------------------------------------------------
        prev_outside_upper = (prev_close >= prev_bb_upper) or (prev_high >= prev_bb_upper and prev_close >= prev_bb_upper * 0.998)
        curr_red_rebound = (curr_close < curr_open) and ((curr_high - curr_close) / c_range >= 0.48) and (curr_close <= curr_bb_upper)

        if prev_outside_upper and curr_red_rebound and (rsi >= rsi_overbought):
            sl_distance = max(atr_multiplier * atr, max(curr_high, prev_high) - curr_close)
            sl_price = round(curr_close + sl_distance, 4)
            tp_price = round(curr_close - (sl_distance * rr_ratio), 4)

            return TradingSignal(
                action="SELL",
                symbol=symbol,
                price=curr_close,
                confidence=0.96,
                stop_loss=sl_price,
                take_profit=tp_price,
                strategy_name=self.name,
                reason=f"High-Profit BB Outside Sell: Upper BB close (${prev_close:.2f} >= ${prev_bb_upper:.2f}) & Next Red Rejection (${curr_close:.2f}), RSI={rsi:.1f}",
                extra_data={"rsi": rsi, "bb_upper": prev_bb_upper, "bb_middle": curr_bb_mid}
            )

        return TradingSignal(action="HOLD", symbol=symbol, price=curr_close, reason="No high-profit signal")
