"""
Risk Management Engine for Crypto Futures Algo Trading
Implements dynamic position sizing, risk per trade, trailing stop-loss,
daily loss limits (circuit breaker), and leverage management.
"""

import time
import logging
from typing import Dict, Any, Optional, Tuple
from config import RISK_CONFIG

logger = logging.getLogger("RiskManager")


class RiskManager:
    """
    Guards portfolio capital and calculates strict position sizes and stop-losses.
    Enforces maximum margin per trade (default strictly under Rs. 1000).
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or RISK_CONFIG
        self.max_trade_margin_inr = float(self.config.get("max_trade_margin_inr", 1000.0))
        self.risk_per_trade_inr = float(self.config.get("risk_per_trade_inr", 50.0))
        self.target_per_trade_inr = float(self.config.get("target_per_trade_inr", 150.0))
        self.usd_inr_rate = float(self.config.get("usd_inr_rate", 90.0))
        self.risk_per_trade_pct = float(self.config.get("risk_per_trade_pct", 2.0))
        self.lot_size_mode = str(self.config.get("lot_size_mode", "inr"))  # "inr", "manual", "auto"
        self.lot_size_value = float(self.config.get("lot_size_value", 1.0))   # Custom lot/qty if manual
        self.stop_loss_pct = float(self.config.get("stop_loss_pct", 0.5))
        self.take_profit_pct = float(self.config.get("take_profit_pct", 1.5))
        self.trailing_enabled = bool(self.config.get("trailing_stop_loss", True))
        self.trailing_activation_pct = float(self.config.get("trailing_activation_pct", 0.5))
        self.trailing_callback_pct = float(self.config.get("trailing_callback_pct", 0.3))
        self.max_open_positions = int(self.config.get("max_open_positions", 3))
        self.max_daily_drawdown_pct = float(self.config.get("max_daily_drawdown_pct", 5.0))

        # Daily loss tracking
        self.day_start_timestamp = time.strftime("%Y-%m-%d")
        self.day_start_equity = 0.0
        self.daily_realized_loss = 0.0

    def check_daily_circuit_breaker(self, current_equity: float) -> Tuple[bool, str]:
        """
        Checks if the account has exceeded daily max drawdown limit.
        Returns (is_allowed: bool, message: str).
        """
        current_day = time.strftime("%Y-%m-%d")
        if current_day != self.day_start_timestamp:
            self.day_start_timestamp = current_day
            self.day_start_equity = current_equity
            self.daily_realized_loss = 0.0

        if self.day_start_equity <= 0 or current_equity <= 0:
            self.day_start_equity = current_equity
            return True, "Risk limits OK"

        drawdown = ((self.day_start_equity - current_equity) / self.day_start_equity) * 100.0
        if drawdown >= self.max_daily_drawdown_pct and current_equity > 50.0:
            msg = f"⛔ Daily Drawdown Circuit Breaker Triggered: -{drawdown:.2f}% (Limit: -{self.max_daily_drawdown_pct}%)"
            logger.warning(msg)
            return False, msg

        return True, "Risk limits OK"

    def calculate_position_size(
        self,
        total_equity: float,
        entry_price: float,
        stop_loss_price: Optional[float] = None,
        leverage: int = 20,
        pair: str = "B-BTC_USDT",
        side: str = "BUY"
    ) -> Tuple[float, float, float]:
        """
        Calculates safe position quantity strictly under Rs. 1000 margin with exact Rs 50 Risk & Rs 150 Target.
        Returns (quantity, stop_loss_price, take_profit_price).
        """
        if entry_price <= 0 or total_equity <= 0:
            return 0.0, 0.0, 0.0

        leverage = max(1, int(leverage))

        # 1. Calculate Maximum Allowed Margin in USDT for Rs 1000 limit
        max_margin_usdt = (self.max_trade_margin_inr / self.usd_inr_rate) if self.max_trade_margin_inr > 0 else 11.11
        # Never exceed available wallet equity (keep 90% buffer for fees/safety)
        effective_margin = min(max_margin_usdt, total_equity * 0.90)

        # 2. Position Notional Value = Margin * Leverage
        target_position_value = effective_margin * leverage
        target_quantity = target_position_value / entry_price

        # 3. Precision handling per asset
        pair_upper = pair.upper()
        if "BTC" in pair_upper:
            step = 0.0001
            final_quantity = round(target_quantity, 4)
            if final_quantity < 0.0001:
                final_quantity = 0.0001
        elif "ETH" in pair_upper:
            step = 0.001
            final_quantity = round(target_quantity, 3)
            if final_quantity < 0.001:
                final_quantity = 0.001
        elif "SOL" in pair_upper or "BNB" in pair_upper:
            step = 0.01
            final_quantity = round(target_quantity, 2)
            if final_quantity < 0.01:
                final_quantity = 0.01
        elif "XRP" in pair_upper or "DOGE" in pair_upper or "ADA" in pair_upper:
            step = 0.1
            final_quantity = round(target_quantity, 1)
            if final_quantity < 0.1:
                final_quantity = 0.1
        else:
            step = 0.01
            final_quantity = round(target_quantity, 2)

        # 4. Strict Cap Check: Ensure margin in INR does not exceed max_trade_margin_inr
        margin_used_usdt = (final_quantity * entry_price) / leverage
        margin_used_inr = margin_used_usdt * self.usd_inr_rate

        # If rounded quantity slightly exceeded Rs 1000 due to step size, ratchet down by step
        while margin_used_inr > self.max_trade_margin_inr and final_quantity > step:
            final_quantity = round(final_quantity - step, 4)
            margin_used_usdt = (final_quantity * entry_price) / leverage
            margin_used_inr = margin_used_usdt * self.usd_inr_rate

        # 5. Calculate Exact SL (Rs 50 Risk) and TP (Rs 150 Target)
        if self.risk_per_trade_inr > 0 and final_quantity > 0:
            sl_distance = (self.risk_per_trade_inr / self.usd_inr_rate) / final_quantity
        else:
            sl_distance = entry_price * (self.stop_loss_pct / 100.0)

        if self.target_per_trade_inr > 0 and final_quantity > 0:
            tp_distance = (self.target_per_trade_inr / self.usd_inr_rate) / final_quantity
        else:
            tp_distance = entry_price * (self.take_profit_pct / 100.0)

        is_short = str(side).upper() in ["SELL", "SHORT"]
        if is_short:
            calc_sl = entry_price + sl_distance
            calc_tp = max(0.0001, entry_price - tp_distance)
        else:
            calc_sl = max(0.0001, entry_price - sl_distance)
            calc_tp = entry_price + tp_distance

        final_sl = stop_loss_price if stop_loss_price else calc_sl
        final_tp = calc_tp

        logger.info(
            f"🎯 [RISK SIZING] {side} {pair} | Entry: ${entry_price:,.2f} | Leverage: {leverage}x | "
            f"Qty: {final_quantity} | Margin: ₹{margin_used_inr:.2f} | SL: ${final_sl:,.2f} (-₹{self.risk_per_trade_inr:.2f}) | "
            f"TP: ${final_tp:,.2f} (+₹{self.target_per_trade_inr:.2f})"
        )

        return final_quantity, round(final_sl, 4), round(final_tp, 4)

    def update_trailing_stop_loss(self, position: Dict[str, Any], current_price: float) -> Optional[float]:
        """
        Checks and recalculates trailing stop-loss for an open position.
        Returns new stop-loss price if ratcheted, otherwise None.
        """
        if not self.trailing_enabled:
            return None

        side = position.get("side", "").lower()
        entry_price = position.get("entry_price", current_price)
        current_sl = position.get("stop_loss_price")
        highest_price = position.get("highest_price_seen", current_price)
        lowest_price = position.get("lowest_price_seen", current_price)

        if side in ["buy", "long"]:
            # Profit percentage from entry
            profit_pct = ((highest_price - entry_price) / entry_price) * 100.0
            if profit_pct >= self.trailing_activation_pct:
                # Calculate trailing SL below highest price
                new_sl = round(highest_price * (1.0 - (self.trailing_callback_pct / 100.0)), 4)
                if current_sl is None or new_sl > current_sl:
                    logger.info(f"📈 [TRAILING SL] Long {position['pair']}: SL ratcheted to ${new_sl:,.2f} (Peak: ${highest_price:,.2f})")
                    return new_sl
        else:  # Short position
            profit_pct = ((entry_price - lowest_price) / entry_price) * 100.0
            if profit_pct >= self.trailing_activation_pct:
                # Calculate trailing SL above lowest price
                new_sl = round(lowest_price * (1.0 + (self.trailing_callback_pct / 100.0)), 4)
                if current_sl is None or new_sl < current_sl:
                    logger.info(f"📉 [TRAILING SL] Short {position['pair']}: SL ratcheted to ${new_sl:,.2f} (Trough: ${lowest_price:,.2f})")
                    return new_sl

        return None
