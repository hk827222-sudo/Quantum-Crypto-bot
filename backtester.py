"""
Historical Backtesting Engine for Crypto Futures Algo Strategies
Tests strategies against CoinDCX historical OHLCV candle data and computes key trading metrics.
"""

import time
import logging
from typing import Dict, Any, List, Optional
import pandas as pd
import numpy as np

from indicators import TechnicalIndicators
from strategies import get_strategy, BaseStrategy
from coindcx_client import CoinDCXClient

logger = logging.getLogger("Backtester")


class Backtester:
    """
    Backtesting simulator for crypto futures algorithmic strategies.
    """

    def __init__(
        self,
        strategy_name: str = "momentum_trend",
        initial_capital: float = 10000.0,
        leverage: int = 5,
        fee_rate_pct: float = 0.05,
        slippage_pct: float = 0.02,
        lot_size_mode: str = "manual",
        lot_size_value: float = 1.0
    ):
        self.strategy = get_strategy(strategy_name)
        self.initial_capital = initial_capital
        self.leverage = leverage
        self.fee_rate = fee_rate_pct / 100.0
        self.slippage_rate = slippage_pct / 100.0
        self.lot_size_mode = lot_size_mode
        self.lot_size_value = float(lot_size_value) if lot_size_value is not None else 1.0
        self.client = CoinDCXClient()

    def generate_synthetic_data(self, days: int = 30, interval_mins: int = 5) -> pd.DataFrame:
        """
        Generates realistic simulated crypto price action for offline backtesting.
        """
        num_candles = int((days * 24 * 60) / interval_mins)
        np.random.seed(42)
        
        # Geometric Brownian Motion with trend and volatility
        returns = np.random.normal(loc=0.0001, scale=0.003, size=num_candles)
        price_curve = 60000.0 * np.exp(np.cumsum(returns))

        timestamps = [int((time.time() - (num_candles - i) * interval_mins * 60) * 1000) for i in range(num_candles)]
        
        opens = price_curve * (1 + np.random.uniform(-0.001, 0.001, num_candles))
        highs = np.maximum(opens, price_curve) * (1 + np.random.uniform(0.0005, 0.003, num_candles))
        lows = np.minimum(opens, price_curve) * (1 - np.random.uniform(0.0005, 0.003, num_candles))
        closes = price_curve
        volumes = np.random.uniform(5.0, 150.0, num_candles)

        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes
        })
        df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms")
        return df

    def run(
        self,
        df: Optional[pd.DataFrame] = None,
        pair: str = "B-BTC_USDT",
        interval: str = "5m",
        limit: int = 500,
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Runs backtest on candle DataFrame or fetches from CoinDCX with custom Date Range.
        """
        # Convert date strings to timestamps if passed
        if start_date:
            try:
                start_time = int(pd.to_datetime(start_date).timestamp() * 1000)
            except Exception:
                pass
        if end_date:
            try:
                end_time = int(pd.to_datetime(end_date).timestamp() * 1000)
            except Exception:
                pass

        if df is None or df.empty:
            logger.info(f"Fetching historical candles for {pair} ({interval}) [Start: {start_date or start_time}, End: {end_date or end_time}]...")
            df = self.client.get_candles(
                pair=pair,
                interval=interval,
                limit=limit,
                start_time=start_time,
                end_time=end_time
            )
            if df.empty or len(df) < 50:
                logger.warning("Could not fetch sufficient live candles; using synthetic benchmark dataset.")
                df = self.generate_synthetic_data(days=30, interval_mins=15)

        # Filter by date range if df contains timestamp
        if start_time and "timestamp" in df.columns:
            df = df[df["timestamp"] >= start_time].reset_index(drop=True)
        if end_time and "timestamp" in df.columns:
            df = df[df["timestamp"] <= end_time].reset_index(drop=True)

        if df.empty or len(df) < 35:
            return {
                "strategy": self.strategy.name,
                "pair": pair,
                "interval": interval,
                "total_candles": 0,
                "error": "Insufficient candle data for selected date range."
            }

        try:
            if "datetime" in df.columns and pd.notna(df.iloc[0]["datetime"]):
                first_date = str(df.iloc[0]["datetime"])[:10]
                last_date = str(df.iloc[-1]["datetime"])[:10]
            elif "timestamp" in df.columns:
                first_date = pd.to_datetime(df.iloc[0]["timestamp"], unit="ms").strftime("%Y-%m-%d")
                last_date = pd.to_datetime(df.iloc[-1]["timestamp"], unit="ms").strftime("%Y-%m-%d")
            else:
                first_date = str(start_date or "N/A")
                last_date = str(end_date or "N/A")
        except Exception:
            first_date = str(start_date or "N/A")
            last_date = str(end_date or "N/A")

        # Precompute indicators
        df = TechnicalIndicators.apply_all(df)

        equity = self.initial_capital
        equity_curve = [equity]
        trades: List[Dict[str, Any]] = []
        open_position: Optional[Dict[str, Any]] = None
        last_trade_bar = -99

        min_lookback = 30
        for i in range(min_lookback, len(df)):
            sub_df = df.iloc[: i + 1].copy()
            current_row = sub_df.iloc[-1]
            current_price = float(current_row["close"])
            high_price = float(current_row["high"])
            low_price = float(current_row["low"])
            current_time = current_row.get("datetime", str(current_row.get("timestamp")))

            # 1. Manage Open Position (Check SL, TP, Exits)
            if open_position:
                side = open_position["side"]
                entry_price = open_position["entry_price"]
                sl = open_position["sl"]
                tp = open_position["tp"]
                quantity = open_position["quantity"]
                margin = open_position["margin"]

                close_reason = None
                exit_price = current_price

                if side == "BUY":
                    # Trailing Stop Loss & Breakeven Protection
                    peak_price = open_position.get("peak_price", entry_price)
                    if high_price > peak_price:
                        open_position["peak_price"] = high_price
                        peak_price = high_price

                    gain_pct = (peak_price - entry_price) / entry_price * 100.0
                    pos_atr = open_position.get("atr", entry_price * 0.015)
                    if gain_pct >= 0.7:
                        open_position["sl"] = max(open_position["sl"], entry_price * 1.002)

                    if low_price <= open_position["sl"]:
                        close_reason = "Trailing SL / Breakeven" if open_position["sl"] >= entry_price else "Stop Loss (SL)"
                        exit_price = open_position["sl"]
                    elif high_price >= tp:
                        close_reason = "Take Profit (TP)"
                        exit_price = tp
                elif side == "SELL":
                    trough_price = open_position.get("trough_price", entry_price)
                    if low_price < trough_price:
                        open_position["trough_price"] = low_price
                        trough_price = low_price

                    gain_pct = (entry_price - trough_price) / entry_price * 100.0
                    pos_atr = open_position.get("atr", entry_price * 0.015)
                    if gain_pct >= 0.7:
                        open_position["sl"] = min(open_position["sl"], entry_price * 0.998)

                    if high_price >= open_position["sl"]:
                        close_reason = "Trailing SL / Breakeven" if open_position["sl"] <= entry_price else "Stop Loss (SL)"
                        exit_price = open_position["sl"]
                    elif low_price <= tp:
                        close_reason = "Take Profit (TP)"
                        exit_price = tp

                if close_reason:
                    # Calculate PnL
                    exit_val = exit_price * quantity
                    exit_fee = exit_val * self.fee_rate
                    if side == "BUY":
                        gross_pnl = (exit_price - entry_price) * quantity
                    else:
                        gross_pnl = (entry_price - exit_price) * quantity
                    net_pnl = gross_pnl - exit_fee
                    equity += (margin + net_pnl)

                    trades.append({
                        "entry_time": str(open_position["entry_time"]),
                        "exit_time": str(current_time),
                        "side": side,
                        "entry_price": entry_price,
                        "exit_price": exit_price,
                        "quantity": quantity,
                        "margin": margin,
                        "net_pnl": net_pnl,
                        "roe_pct": (net_pnl / margin) * 100.0 if margin > 0 else 0.0,
                        "reason": close_reason
                    })
                    open_position = None
                    last_trade_bar = i

            # 2. If no open position, evaluate strategy with cooldown
            if not open_position and (i - last_trade_bar >= 3):
                signal = self.strategy.evaluate(sub_df, symbol=pair)
                if signal.action in ["BUY", "SELL"]:
                    entry_price = current_price * (1 + self.slippage_rate if signal.action == "BUY" else 1 - self.slippage_rate)
                    sl = signal.stop_loss or (entry_price * 0.985 if signal.action == "BUY" else entry_price * 1.015)
                    tp = signal.take_profit or (entry_price * 1.03 if signal.action == "BUY" else entry_price * 0.97)

                    # Position sizing: 1 Lot = $500 standard notional position (or custom coins)
                    if self.lot_size_value > 0:
                        notional_val = self.lot_size_value * 500.0
                        quantity = notional_val / entry_price
                        req_margin = (quantity * entry_price) / self.leverage
                        if req_margin > (equity * 0.95):
                            quantity = (equity * 0.90 * self.leverage) / entry_price
                    else:
                        risk_amount = equity * 0.02
                        sl_dist = abs(entry_price - sl)
                        if sl_dist > 0:
                            quantity = risk_amount / sl_dist
                            max_margin = equity * 0.30
                            quantity = min(quantity, (max_margin * self.leverage) / entry_price)
                        else:
                            quantity = (equity * 0.10 * self.leverage) / entry_price

                    margin = (quantity * entry_price) / self.leverage
                    fee = (quantity * entry_price) * self.fee_rate

                    if (margin + fee) <= equity:
                        equity -= (margin + fee)
                        open_position = {
                            "side": signal.action,
                            "entry_time": current_time,
                            "entry_price": entry_price,
                            "quantity": quantity,
                            "margin": margin,
                            "sl": sl,
                            "tp": tp,
                            "atr": float(current_row.get("atr", current_price * 0.015))
                        }

            equity_curve.append(equity + (open_position["margin"] if open_position else 0.0))

        # Close open position at end of backtest
        if open_position:
            last_price = float(df.iloc[-1]["close"])
            side = open_position["side"]
            if side == "BUY":
                net_pnl = (last_price - open_position["entry_price"]) * open_position["quantity"]
            else:
                net_pnl = (open_position["entry_price"] - last_price) * open_position["quantity"]
            equity += (open_position["margin"] + net_pnl)
            trades.append({
                "entry_time": str(open_position["entry_time"]),
                "exit_time": str(df.iloc[-1].get("datetime", "End")),
                "side": side,
                "entry_price": open_position["entry_price"],
                "exit_price": last_price,
                "quantity": open_position["quantity"],
                "margin": open_position["margin"],
                "net_pnl": net_pnl,
                "roe_pct": (net_pnl / open_position["margin"]) * 100.0,
                "reason": "End of Backtest Period"
            })

        # Summary statistics
        total_trades = len(trades)
        wins = [t for t in trades if t["net_pnl"] > 0]
        losses = [t for t in trades if t["net_pnl"] <= 0]

        win_rate = (len(wins) / total_trades * 100.0) if total_trades > 0 else 0.0
        total_pnl = equity - self.initial_capital
        return_pct = (total_pnl / self.initial_capital) * 100.0

        total_gain = sum(t["net_pnl"] for t in wins)
        total_loss = abs(sum(t["net_pnl"] for t in losses))
        profit_factor = (total_gain / total_loss) if total_loss > 0 else (total_gain if total_gain > 0 else 1.0)

        # Max Drawdown
        eq_series = pd.Series(equity_curve)
        peak = eq_series.cummax()
        drawdown = (eq_series - peak) / peak * 100.0
        max_drawdown = abs(drawdown.min())

        return {
            "strategy": self.strategy.name,
            "pair": pair,
            "interval": interval,
            "period_start": first_date,
            "period_end": last_date,
            "total_candles": len(df),
            "initial_capital": self.initial_capital,
            "final_capital": round(equity, 2),
            "net_profit_usdt": round(total_pnl, 2),
            "return_pct": round(return_pct, 2),
            "total_trades": total_trades,
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "win_rate_pct": round(win_rate, 2),
            "profit_factor": round(profit_factor, 2),
            "max_drawdown_pct": round(max_drawdown, 2),
            "trade_list": trades
        }
