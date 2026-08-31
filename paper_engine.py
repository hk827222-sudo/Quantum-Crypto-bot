"""
Paper Trading (Simulation) Engine for Crypto Futures
Allows safe testing of algorithmic strategies with realistic leverage, margin,
slippage, taker fees, and real-time PnL tracking.
"""

import time
import json
import os
import uuid
import logging
from typing import Dict, Any, List, Optional
from config import PAPER_WALLET_CONFIG

logger = logging.getLogger("PaperEngine")


class PaperTradingEngine:
    """
    Virtual Futures Exchange and Wallet for safe strategy evaluation.
    """

    def __init__(self, storage_file: str = "paper_trading_data.json"):
        self.storage_file = storage_file
        self.initial_balance = PAPER_WALLET_CONFIG.get("initial_balance_usdt", 10000.0)
        self.fee_rate = PAPER_WALLET_CONFIG.get("fee_rate_pct", 0.05) / 100.0
        self.slippage_rate = PAPER_WALLET_CONFIG.get("slippage_pct", 0.02) / 100.0

        self.balance_usdt = self.initial_balance
        self.saved_strategy = "trend_sniper"
        self.deployed_strategies = ["trend_sniper"]
        self.positions: Dict[str, Dict[str, Any]] = {}  # key: position_id or pair
        self.order_history: List[Dict[str, Any]] = []
        self.trade_logs: List[Dict[str, Any]] = []
        
        self._load_state()

    def _load_state(self):
        """Loads virtual wallet state if previously saved."""
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.balance_usdt = data.get("balance_usdt", self.initial_balance)
                    self.saved_strategy = data.get("saved_strategy", "trend_sniper")
                    self.deployed_strategies = data.get("deployed_strategies", [self.saved_strategy])
                    self.positions = data.get("positions", {})
                    self.order_history = data.get("order_history", [])
                    self.trade_logs = data.get("trade_logs", [])
                    logger.info(f"Loaded paper trading state: Balance = ${self.balance_usdt:,.2f}, Strategy = {self.saved_strategy}, Deployed = {self.deployed_strategies}")
            except Exception as e:
                logger.warning(f"Could not load paper state: {e}. Using clean balance.")

    def _save_state(self):
        """Saves virtual wallet state to disk."""
        try:
            data = {
                "balance_usdt": self.balance_usdt,
                "saved_strategy": self.saved_strategy,
                "deployed_strategies": self.deployed_strategies,
                "positions": self.positions,
                "order_history": self.order_history,
                "trade_logs": self.trade_logs[-500:],  # keep last 500 logs
                "updated_at": int(time.time() * 1000)
            }
            with open(self.storage_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save paper state: {e}")

    def reset_account(self, initial_balance: Optional[float] = None):
        """Resets virtual wallet to clean starting state."""
        self.balance_usdt = initial_balance or self.initial_balance
        self.positions.clear()
        self.order_history.clear()
        self.trade_logs.clear()
        self._save_state()
        logger.info(f"Paper account reset to ${self.balance_usdt:,.2f}")

    def open_position(
        self,
        pair: str,
        side: str,  # 'buy' (Long) or 'sell' (Short)
        quantity: float,
        current_price: float,
        leverage: int = 5,
        stop_loss_price: Optional[float] = None,
        take_profit_price: Optional[float] = None,
        strategy_name: str = "Default"
    ) -> Dict[str, Any]:
        """
        Simulates entering a Long or Short leveraged futures position.
        """
        side = side.lower()
        # Slippage calculation
        slippage = current_price * self.slippage_rate
        execution_price = current_price + slippage if side == "buy" else current_price - slippage
        
        position_value = execution_price * quantity
        required_margin = position_value / leverage
        entry_fee = position_value * self.fee_rate

        total_cost = required_margin + entry_fee

        if total_cost > self.balance_usdt:
            logger.warning(f"Paper Trade Rejected: Insufficient balance. Required: ${total_cost:.2f}, Available: ${self.balance_usdt:.2f}")
            return {"status": "error", "message": "Insufficient virtual balance"}

        # Deduct margin & fee from available balance
        self.balance_usdt -= total_cost
        
        # Calculate liquidation price estimation (isolated margin approx)
        if side == "buy":
            liq_price = execution_price * (1 - (1.0 / leverage) * 0.9)
        else:
            liq_price = execution_price * (1 + (1.0 / leverage) * 0.9)

        pos_id = f"pos_{uuid.uuid4().hex[:8]}"
        position = {
            "id": pos_id,
            "pair": pair,
            "side": side,  # 'buy' = LONG, 'sell' = SHORT
            "quantity": quantity,
            "entry_price": execution_price,
            "current_price": execution_price,
            "leverage": leverage,
            "margin": required_margin,
            "position_value": position_value,
            "liquidation_price": liq_price,
            "stop_loss_price": stop_loss_price,
            "take_profit_price": take_profit_price,
            "highest_price_seen": execution_price,
            "lowest_price_seen": execution_price,
            "strategy": strategy_name,
            "entry_time": int(time.time() * 1000),
            "unrealized_pnl": 0.0,
            "roe_pct": 0.0
        }

        self.positions[pos_id] = position

        log_entry = {
            "timestamp": int(time.time() * 1000),
            "type": "OPEN",
            "pos_id": pos_id,
            "pair": pair,
            "side": side.upper(),
            "quantity": quantity,
            "price": execution_price,
            "leverage": leverage,
            "margin": required_margin,
            "fee": entry_fee,
            "strategy": strategy_name
        }
        self.trade_logs.append(log_entry)
        self._save_state()

        logger.info(f"🟢 [PAPER OPEN] {side.upper()} {quantity} {pair} @ ${execution_price:,.2f} | Margin: ${required_margin:.2f} ({leverage}x)")
        return {"status": "success", "position": position}

    def close_position(
        self,
        pos_id: str,
        current_price: float,
        reason: str = "Manual / Signal"
    ) -> Dict[str, Any]:
        """
        Closes an open virtual position and realizes PnL.
        """
        if pos_id not in self.positions:
            return {"status": "error", "message": f"Position {pos_id} not found."}

        pos = self.positions.pop(pos_id)
        side = pos["side"]
        quantity = pos["quantity"]
        entry_price = pos["entry_price"]
        margin = pos["margin"]
        leverage = pos["leverage"]

        # Slippage on exit
        slippage = current_price * self.slippage_rate
        exit_price = current_price - slippage if side == "buy" else current_price + slippage

        exit_value = exit_price * quantity
        exit_fee = exit_value * self.fee_rate

        # Realized PnL computation
        if side == "buy":  # Long position
            gross_pnl = (exit_price - entry_price) * quantity
        else:  # Short position
            gross_pnl = (entry_price - exit_price) * quantity

        net_pnl = gross_pnl - exit_fee
        roe_pct = (net_pnl / margin) * 100.0

        # Return margin + net PnL back to balance
        returned_amount = margin + net_pnl
        self.balance_usdt = max(0.0, self.balance_usdt + returned_amount)

        closed_trade = {
            "id": pos_id,
            "pair": pos["pair"],
            "side": side.upper(),
            "quantity": quantity,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "leverage": leverage,
            "margin": margin,
            "gross_pnl": gross_pnl,
            "exit_fee": exit_fee,
            "net_pnl": net_pnl,
            "roe_pct": roe_pct,
            "entry_time": pos["entry_time"],
            "exit_time": int(time.time() * 1000),
            "reason": reason,
            "strategy": pos.get("strategy", "Unknown")
        }

        self.order_history.append(closed_trade)

        log_entry = {
            "timestamp": int(time.time() * 1000),
            "type": "CLOSE",
            "pos_id": pos_id,
            "pair": pos["pair"],
            "side": side.upper(),
            "pnl": net_pnl,
            "roe_pct": roe_pct,
            "reason": reason
        }
        self.trade_logs.append(log_entry)
        self._save_state()

        pnl_symbol = "🟢" if net_pnl >= 0 else "🔴"
        logger.info(f"{pnl_symbol} [PAPER CLOSE] {pos['pair']} ({side.upper()}) | Exit: ${exit_price:,.2f} | Net PnL: ${net_pnl:+,.2f} ({roe_pct:+.2f}%) | Reason: {reason}")
        return {"status": "success", "trade": closed_trade}

    def update_market_prices(self, price_dict: Dict[str, float]) -> List[Dict[str, Any]]:
        """
        Updates unrealized PnL for open positions and checks SL/TP triggers.
        Returns list of any closed positions.
        """
        closed_events = []
        for pos_id, pos in list(self.positions.items()):
            pair = pos["pair"]
            if pair not in price_dict or price_dict[pair] <= 0:
                continue

            current_price = price_dict[pair]
            pos["current_price"] = current_price
            side = pos["side"]
            entry_price = pos["entry_price"]
            quantity = pos["quantity"]
            margin = pos["margin"]

            # Update highest / lowest price seen
            pos["highest_price_seen"] = max(pos["highest_price_seen"], current_price)
            pos["lowest_price_seen"] = min(pos["lowest_price_seen"], current_price)

            # Unrealized PnL
            if side == "buy":
                u_pnl = (current_price - entry_price) * quantity
            else:
                u_pnl = (entry_price - current_price) * quantity

            pos["unrealized_pnl"] = u_pnl
            pos["roe_pct"] = (u_pnl / margin) * 100.0 if margin > 0 else 0.0

            # 1. Check Take Profit
            tp_price = pos.get("take_profit_price")
            if tp_price:
                if (side == "buy" and current_price >= tp_price) or (side == "sell" and current_price <= tp_price):
                    res = self.close_position(pos_id, current_price, reason="Take-Profit Hit (TP)")
                    closed_events.append(res)
                    continue

            # 2. Check Stop Loss
            sl_price = pos.get("stop_loss_price")
            if sl_price:
                if (side == "buy" and current_price <= sl_price) or (side == "sell" and current_price >= sl_price):
                    res = self.close_position(pos_id, current_price, reason="Stop-Loss Hit (SL)")
                    closed_events.append(res)
                    continue

            # 3. Check Liquidation
            liq_price = pos.get("liquidation_price")
            if liq_price:
                if (side == "buy" and current_price <= liq_price) or (side == "sell" and current_price >= liq_price):
                    res = self.close_position(pos_id, current_price, reason="Liquidation Triggered")
                    closed_events.append(res)
                    continue

        return closed_events

    def get_summary(self) -> Dict[str, Any]:
        """
        Returns comprehensive account summary, total balance, open positions, and statistics.
        """
        total_margin_used = sum(p["margin"] for p in self.positions.values())
        total_unrealized_pnl = sum(p["unrealized_pnl"] for p in self.positions.values())
        total_portfolio_value = self.balance_usdt + total_margin_used + total_unrealized_pnl

        # Performance stats
        total_trades = len(self.order_history)
        winning_trades = [t for t in self.order_history if t["net_pnl"] > 0]
        losing_trades = [t for t in self.order_history if t["net_pnl"] < 0]

        win_rate = (len(winning_trades) / total_trades * 100.0) if total_trades > 0 else 0.0
        total_profit = sum(t["net_pnl"] for t in winning_trades)
        total_loss = abs(sum(t["net_pnl"] for t in losing_trades))
        profit_factor = (total_profit / total_loss) if total_loss > 0 else (total_profit if total_profit > 0 else 1.0)
        net_realized_pnl = sum(t["net_pnl"] for t in self.order_history)

        return {
            "mode": "PAPER",
            "available_balance_usdt": round(self.balance_usdt, 2),
            "margin_locked_usdt": round(total_margin_used, 2),
            "unrealized_pnl_usdt": round(total_unrealized_pnl, 2),
            "total_portfolio_value": round(total_portfolio_value, 2),
            "open_positions_count": len(self.positions),
            "open_positions": list(self.positions.values()),
            "total_trades": total_trades,
            "win_rate_pct": round(win_rate, 2),
            "net_realized_pnl_usdt": round(net_realized_pnl, 2),
            "profit_factor": round(profit_factor, 2),
            "order_history": list(reversed(self.order_history[-30:])),
            "recent_logs": list(reversed(self.trade_logs[-20:]))
        }
