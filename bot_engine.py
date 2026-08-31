"""
Core Algorithmic Trading Bot Engine & Orchestrator
Coordinates market data fetching, strategy evaluation, risk checking,
and order execution across Paper Trading and CoinDCX Live Trading modes.
"""

import time
import json
import uuid
import threading
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
import pandas as pd

from config import (
    TRADING_MODE, DEFAULT_PAIRS, DEFAULT_TIMEFRAME,
    DEFAULT_LEVERAGE, RISK_CONFIG, HIGH_LIQUIDITY_PAIRS
)
from coindcx_client import CoinDCXClient
from paper_engine import PaperTradingEngine
from risk_manager import RiskManager
from strategies import get_strategy, BaseStrategy, AVAILABLE_STRATEGIES
from telegram_notifier import TelegramNotifier

logger = logging.getLogger("BotEngine")


class BotEngine:
    """
    Multithreaded Bot Controller and Orchestrator.
    """

    def __init__(self):
        self.mode = "LIVE"  # Strictly 'LIVE' Real Money Trading on CoinDCX
        self.high_liquidity_pairs = list(HIGH_LIQUIDITY_PAIRS)
        # Filter active pairs to ensure ONLY high-liquidity coins are traded
        self.active_pairs = [p for p in DEFAULT_PAIRS if p in self.high_liquidity_pairs] or list(self.high_liquidity_pairs[:5])
        self.timeframe = DEFAULT_TIMEFRAME
        self.leverage = DEFAULT_LEVERAGE
        self.strategy_name = "ema_rsi_volume"
        self.strategy: BaseStrategy = get_strategy(self.strategy_name)

        # Core subsystems
        self.client = CoinDCXClient()
        self.paper_engine = PaperTradingEngine()
        self.risk_manager = RiskManager(RISK_CONFIG)
        self.notifier = TelegramNotifier()

        # Restore saved strategy from disk
        saved_strat = getattr(self.paper_engine, "saved_strategy", "ema_rsi_volume")
        if saved_strat in AVAILABLE_STRATEGIES:
            self.strategy_name = saved_strat
            self.strategy = get_strategy(self.strategy_name)

        self.deployed_strategies: List[str] = getattr(self.paper_engine, "deployed_strategies", [self.strategy_name])
        if not self.deployed_strategies:
            self.deployed_strategies = [self.strategy_name]

        # Execution Control
        self.is_running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self.lock = threading.Lock()

        # Telemetry & Status
        self.market_prices: Dict[str, float] = {}
        self.last_signals: Dict[str, Dict[str, Any]] = {}
        self.recent_activities: List[Dict[str, Any]] = []
        self.last_cycle_time: Optional[float] = None
        self.iteration_count = 0

        # Live Real Trading Persistent History
        self.live_history_path = Path(__file__).resolve().parent / "live_trades_history.json"
        self.live_trade_history: List[Dict[str, Any]] = self._load_live_trade_history()

    def _load_live_trade_history(self) -> List[Dict[str, Any]]:
        """Loads real live trading history from JSON."""
        if self.live_history_path.exists():
            try:
                with open(self.live_history_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Error reading live trade history: {e}")
        return []

    def _save_live_trade_history(self):
        """Persists real live trading history to JSON."""
        try:
            with open(self.live_history_path, "w", encoding="utf-8") as f:
                json.dump(self.live_trade_history, f, indent=2)
        except Exception as e:
            logger.warning(f"Error saving live trade history: {e}")

    def add_activity_log(self, text: str, level: str = "info"):
        """Records timestamped event log for UI stream."""
        entry = {
            "timestamp": int(time.time() * 1000),
            "time_str": time.strftime("%H:%M:%S"),
            "text": text,
            "level": level
        }
        with self.lock:
            self.recent_activities.append(entry)
            if len(self.recent_activities) > 100:
                self.recent_activities = self.recent_activities[-100:]
        logger.info(f"[{level.upper()}] {text}")

    def set_trading_mode(self, mode: str):
        """Switches between 'PAPER' and 'LIVE' mode."""
        mode = mode.upper()
        if mode in ["PAPER", "LIVE"]:
            self.mode = mode
            self.add_activity_log(f"Trading Mode changed to: {self.mode}", "warning")

    def set_strategy(self, strategy_name: str):
        """Switches the primary active strategy for chart & params, and adds to deployed."""
        strat_clean = strategy_name.lower()
        if strat_clean in AVAILABLE_STRATEGIES:
            self.strategy_name = strat_clean
            self.strategy = get_strategy(self.strategy_name)
            if strat_clean not in self.deployed_strategies:
                self.deployed_strategies.append(strat_clean)
            self.paper_engine.saved_strategy = self.strategy_name
            self.paper_engine.deployed_strategies = self.deployed_strategies
            self.paper_engine._save_state()
            self.add_activity_log(f"Primary Chart Strategy: {self.strategy.name}", "info")

    def set_deployed_strategies(self, strategies: List[str]):
        """Updates the list of strategies executed live by the bot engine."""
        valid = [s.lower() for s in strategies if s.lower() in AVAILABLE_STRATEGIES]
        if valid:
            self.deployed_strategies = valid
            if self.strategy_name not in self.deployed_strategies:
                self.strategy_name = self.deployed_strategies[0]
                self.strategy = get_strategy(self.strategy_name)
            self.paper_engine.deployed_strategies = self.deployed_strategies
            self.paper_engine.saved_strategy = self.strategy_name
            self.paper_engine._save_state()
            self.add_activity_log(f"Deployed Bot Strategies: {', '.join(self.deployed_strategies)}", "info")

    def start(self):
        """Starts the bot analysis and execution loop in a background daemon thread."""
        if self.is_running:
            return
        
        self.is_running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="BotLoopThread")
        self._thread.start()
        self.add_activity_log(f"🚀 Bot Engine Started ({self.mode} Mode | Strategy: {self.strategy.name})", "success")
        self.notifier.notify_bot_started(
            mode=self.mode,
            strategy=self.strategy.name,
            pairs=self.active_pairs,
            leverage=self.leverage
        )

    def stop(self):
        """Gracefully stops the bot execution loop."""
        if not self.is_running:
            return
        
        self.is_running = False
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self.add_activity_log("🛑 Bot Engine Stopped", "warning")
        self.notifier.notify_bot_stopped()

    def close_all_positions(self, reason: str = "Manual Emergency Panic Button") -> Dict[str, Any]:
        """
        Emergency liquidation / close of all active open positions.
        """
        self.add_activity_log(f"⚠️ Emergency Close All triggered: {reason}", "warning")
        closed_count = 0

        if self.mode == "PAPER":
            for pos_id in list(self.paper_engine.positions.keys()):
                pair = self.paper_engine.positions[pos_id]["pair"]
                curr_p = self.market_prices.get(pair, self.paper_engine.positions[pos_id]["entry_price"])
                self.paper_engine.close_position(pos_id, curr_p, reason=reason)
                closed_count += 1
        else:
            # LIVE mode: cancel all orders & send market opposite orders
            self.client.cancel_all_futures_orders()
            positions = self.client.get_futures_positions()
            for pos in positions:
                pair = pos.get("pair")
                qty = float(pos.get("active_units", 0))
                if qty > 0 and pair:
                    side = "sell" if pos.get("side", "").lower() in ["buy", "long"] else "buy"
                    self.client.create_futures_order(
                        pair=pair,
                        side=side,
                        order_type="market_order",
                        total_quantity=qty,
                        leverage=self.leverage
                    )
                    closed_count += 1

        self.add_activity_log(f"Closed {closed_count} open position(s) successfully.", "success")
        return {"status": "success", "closed_positions": closed_count}

    def _run_loop(self):
        """Internal background polling loop."""
        logger.info("Bot execution background loop initiated.")
        while not self._stop_event.is_set():
            try:
                self.iteration_count += 1
                self.last_cycle_time = time.time()
                self._execute_cycle()
            except Exception as e:
                logger.exception(f"Error in bot execution loop: {e}")
                self.add_activity_log(f"Loop Exception: {str(e)}", "error")

            # Sleep interval between cycle iterations (e.g., 6 seconds)
            time.sleep(6)

    def _execute_cycle(self):
        """Processes one complete cycle for all active pairs."""
        # 1. Update Market Tickers
        current_prices = {}
        for pair in self.active_pairs:
            ticker = self.client.get_ticker(pair)
            price = ticker.get("last_price", 0.0)
            if price > 0:
                current_prices[pair] = price
                self.market_prices[pair] = price

        # 2. Update and check trailing SL/TP in Paper Engine
        if self.mode == "PAPER":
            closed_events = self.paper_engine.update_market_prices(self.market_prices)
            for evt in closed_events:
                if evt.get("status") == "success":
                    tr = evt.get("trade", {})
                    self.add_activity_log(
                        f"Auto-Closed {tr.get('pair')}: PnL=${tr.get('net_pnl'):+,.2f} ({tr.get('reason')})",
                        "success" if tr.get("net_pnl", 0) >= 0 else "error"
                    )
                    self.notifier.notify_trade_closed(tr, mode="PAPER")

            # Check trailing stop-loss adjustments
            for pos_id, pos in self.paper_engine.positions.items():
                pair = pos["pair"]
                curr_p = self.market_prices.get(pair, pos["current_price"])
                old_sl = pos.get("stop_loss_price", 0.0)
                new_sl = self.risk_manager.update_trailing_stop_loss(pos, curr_p)
                if new_sl and new_sl != old_sl:
                    pos["stop_loss_price"] = new_sl
                    self.notifier.notify_trailing_sl(
                        pair=pair,
                        side=pos.get("side", "buy").upper(),
                        old_sl=old_sl,
                        new_sl=new_sl,
                        peak_price=pos.get("highest_price_seen", curr_p)
                    )

        # 3. Check Daily Drawdown Circuit Breaker & Equity
        if self.mode == "PAPER":
            equity = self.paper_engine.balance_usdt
            current_open_count = len(self.paper_engine.positions)
        else:
            # LIVE Mode: Get real balance & active positions from CoinDCX
            balances = self.client.get_balances()
            usdt_bal = 0.0
            inr_bal = 0.0
            if isinstance(balances, list):
                for b in balances:
                    cur = str(b.get("currency", "")).upper()
                    if cur == "USDT":
                        usdt_bal = float(b.get("balance", 0.0))
                    elif cur == "INR":
                        inr_bal = float(b.get("balance", 0.0))
            
            usd_rate = self.risk_manager.usd_inr_rate or 90.0
            inr_to_usdt = inr_bal / usd_rate if usd_rate > 0 else 0.0
            equity = usdt_bal + inr_to_usdt
            
            raw_pos = self.client.get_futures_positions()
            current_open_count = len([p for p in raw_pos if float(p.get("active_pos", 0.0)) != 0.0]) if isinstance(raw_pos, list) else 0

        allowed, msg = self.risk_manager.check_daily_circuit_breaker(equity)
        if not allowed:
            self.add_activity_log(msg, "error")
            self.notifier.notify_circuit_breaker(equity, drop_pct=self.risk_manager.max_daily_drawdown_pct)
            return

        # 4. Check Open Position Limit
        if current_open_count >= self.risk_manager.max_open_positions:
            return  # Portfolio already at max capacity

        # 5. Evaluate Strategies for each high-liquidity pair
        for pair in self.active_pairs:
            if self._stop_event.is_set():
                break

            # STRICT LIQUIDITY PROTECTION: Ignore any non-whitelisted low-liquidity coins
            if pair not in self.high_liquidity_pairs:
                continue

            # If we already have an open position on this pair in paper mode, skip opening another
            if self.mode == "PAPER":
                existing_pos = any(p["pair"] == pair for p in self.paper_engine.positions.values())
                if existing_pos:
                    continue

            # Fetch OHLCV candles
            candles_df = self.client.get_candles(pair=pair, interval=self.timeframe, limit=120)
            if candles_df.empty or len(candles_df) < 30:
                continue

            current_price = float(candles_df.iloc[-1]["close"])
            self.market_prices[pair] = current_price

            # Evaluate each deployed strategy for this pair
            for strat_key in self.deployed_strategies:
                strat_inst = get_strategy(strat_key)
                signal = strat_inst.evaluate(candles_df, symbol=pair)
                self.last_signals[f"{pair}_{strat_key}"] = signal.to_dict()

                if signal.action in ["BUY", "SELL"]:
                    self._handle_signal_execution(signal, current_price, equity)
                    break  # Opened position for this pair

    def _handle_signal_execution(self, signal, current_price: float, total_equity: float):
        """Processes an entry signal through risk sizing and routes to Paper or Live."""
        pair = signal.symbol
        side = signal.action  # BUY or SELL

        # STRICT LIQUIDITY CHECK: Block any trade if coin is not high liquidity tier-1
        if pair not in self.high_liquidity_pairs:
            self.add_activity_log(f"⚠️ Blocked trade on {pair}: Low Liquidity coin not allowed.", "warning")
            return

        # Calculate safe quantity & SL/TP (Rs 50 Risk, Rs 150 Target)
        qty, sl, tp = self.risk_manager.calculate_position_size(
            total_equity=total_equity,
            entry_price=current_price,
            stop_loss_price=signal.stop_loss,
            leverage=self.leverage,
            pair=pair,
            side=side
        )

        if qty <= 0:
            return

        sl = signal.stop_loss or sl
        tp = signal.take_profit or tp

        self.add_activity_log(
            f"⚡ Signal Generated: {side} {pair} @ ${current_price:,.2f} | Strategy: {signal.strategy_name} | {signal.reason}",
            "info"
        )

        trade_info = {
            "pair": pair,
            "side": side,
            "quantity": qty,
            "entry_price": current_price,
            "margin": (qty * current_price) / self.leverage,
            "stop_loss": sl,
            "take_profit": tp,
            "leverage": self.leverage,
            "strategy_name": signal.strategy_name,
            "reason": signal.reason
        }

        if self.mode == "PAPER":
            res = self.paper_engine.open_position(
                pair=pair,
                side=side.lower(),
                quantity=qty,
                current_price=current_price,
                leverage=self.leverage,
                stop_loss_price=sl,
                take_profit_price=tp,
                strategy_name=signal.strategy_name
            )
            if res.get("status") == "success":
                self.add_activity_log(f"🟢 [PAPER] Executed {side} {qty} {pair} (SL: ${sl:,.2f}, TP: ${tp:,.2f})", "success")
                self.notifier.notify_trade_opened(trade_info, mode="PAPER")
            else:
                self.add_activity_log(f"Paper execution failed: {res.get('message')}", "error")
        else:
            # LIVE TRADING EXECUTION
            res = self.client.create_futures_order(
                pair=pair,
                side="buy" if side == "BUY" else "sell",
                order_type="market_order",
                total_quantity=qty,
                leverage=self.leverage,
                stop_price=sl,
                take_profit_price=tp
            )
            trade_record = {
                "id": str(uuid.uuid4())[:8],
                "pair": pair,
                "side": side,
                "quantity": qty,
                "entry_price": current_price,
                "exit_price": current_price,
                "leverage": self.leverage,
                "stop_loss": sl,
                "take_profit": tp,
                "net_pnl": 0.0,
                "roe_pct": 0.0,
                "status": "OPEN",
                "strategy": signal.strategy_name,
                "reason": signal.reason,
                "timestamp": int(time.time() * 1000),
                "time_str": time.strftime("%Y-%m-%d %H:%M:%S")
            }
            self.live_trade_history.insert(0, trade_record)
            self._save_live_trade_history()
            self.add_activity_log(f"🚀 [REAL LIVE ORDER] Executed {side} {qty} {pair} @ ${current_price:,.2f} | API: {res.get('status', 'OK')}", "success")
            self.notifier.notify_trade_opened(trade_info, mode="LIVE")

    def process_webhook_signal(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Receives and processes direct external TradingView Webhook Alerts.
        """
        action = payload.get("action", "").upper()
        pair = payload.get("pair", "B-BTC_USDT")
        price = float(payload.get("price", self.market_prices.get(pair, 0.0)))
        sl = payload.get("stop_loss")
        tp = payload.get("take_profit")

        if action not in ["BUY", "SELL", "CLOSE"]:
            return {"status": "error", "message": "Invalid action in webhook payload."}

        self.add_activity_log(f"📩 Webhook Alert Received: {action} {pair} @ ${price:,.2f}", "warning")

        if action == "CLOSE":
            if self.mode == "PAPER":
                for pos_id, pos in list(self.paper_engine.positions.items()):
                    if pos["pair"] == pair:
                        self.paper_engine.close_position(pos_id, price or pos["current_price"], reason="Webhook Close")
            return {"status": "success", "message": f"Closed positions for {pair}"}

        # Entry signal from Webhook
        equity = self.paper_engine.balance_usdt if self.mode == "PAPER" else 10000.0
        qty, default_sl, default_tp = self.risk_manager.calculate_position_size(
            total_equity=equity,
            entry_price=price,
            stop_loss_price=float(sl) if sl else None,
            leverage=self.leverage,
            pair=pair,
            side=action
        )

        final_sl = float(sl) if sl else default_sl
        final_tp = float(tp) if tp else default_tp

        if self.mode == "PAPER":
            res = self.paper_engine.open_position(
                pair=pair,
                side=action.lower(),
                quantity=qty,
                current_price=price,
                leverage=self.leverage,
                stop_loss_price=final_sl,
                take_profit_price=final_tp,
                strategy_name="TradingView Webhook"
            )
            return res
        else:
            return self.client.create_futures_order(
                pair=pair,
                side="buy" if action == "BUY" else "sell",
                order_type="market_order",
                total_quantity=qty,
                leverage=self.leverage,
                stop_price=final_sl,
                take_profit_price=final_tp
            )

    def get_dashboard_telemetry(self) -> Dict[str, Any]:
        """
        Aggregates complete real-time system state for the Web UI.
        """
        if self.mode == "LIVE":
            # Fetch live real wallet balances from CoinDCX API
            balances = self.client.get_balances()
            usdt_bal = 0.0
            inr_bal = 0.0
            if isinstance(balances, list):
                for b in balances:
                    cur = str(b.get("currency", "")).upper()
                    if cur == "USDT":
                        usdt_bal = float(b.get("balance", 0.0))
                    elif cur == "INR":
                        inr_bal = float(b.get("balance", 0.0))

            # Fetch live futures positions from CoinDCX API
            raw_positions = self.client.get_futures_positions()
            live_open_positions = []
            locked_margin = 0.0
            unrealized_pnl = 0.0

            if isinstance(raw_positions, list):
                for p in raw_positions:
                    qty = float(p.get("active_pos", 0.0))
                    if qty != 0.0:
                        pair = p.get("pair", "")
                        side = "BUY" if qty > 0 else "SELL"
                        abs_qty = abs(qty)
                        entry_p = float(p.get("avg_price", 0.0))
                        curr_p = self.market_prices.get(pair, entry_p)
                        lev = float(p.get("leverage", 5.0) or 5.0)
                        pos_margin = float(p.get("locked_user_margin", 0.0) or p.get("locked_margin", 0.0) or 0.0)
                        if pos_margin == 0 and entry_p > 0 and lev > 0:
                            pos_margin = (abs_qty * entry_p) / lev
                        locked_margin += pos_margin

                        pnl = (curr_p - entry_p) * abs_qty if side == "BUY" else (entry_p - curr_p) * abs_qty
                        roe = (pnl / pos_margin * 100) if pos_margin > 0 else 0.0
                        unrealized_pnl += pnl

                        live_open_positions.append({
                            "id": p.get("id", str(uuid.uuid4())[:8]),
                            "pair": pair,
                            "side": side.lower(),
                            "quantity": abs_qty,
                            "entry_price": entry_p,
                            "current_price": curr_p,
                            "leverage": int(lev),
                            "margin": pos_margin,
                            "liquidation_price": float(p.get("liquidation_price", 0.0) or 0.0),
                            "stop_loss_price": float(p.get("stop_loss_trigger", 0.0)) if p.get("stop_loss_trigger") else None,
                            "take_profit_price": float(p.get("take_profit_trigger", 0.0)) if p.get("take_profit_trigger") else None,
                            "unrealized_pnl": pnl,
                            "roe_pct": roe
                        })

            usd_inr = self.risk_manager.usd_inr_rate or 90.0
            inr_in_usdt = inr_bal / usd_inr if usd_inr > 0 else 0.0
            total_equity = usdt_bal + inr_in_usdt + locked_margin + unrealized_pnl
            total_inr_val = inr_bal + (usdt_bal * usd_inr) + (locked_margin * usd_inr) + (unrealized_pnl * usd_inr)
            self.live_trade_history = self._load_live_trade_history()
            wins = sum(1 for t in self.live_trade_history if float(t.get("net_pnl", 0)) > 0)
            total_t = len(self.live_trade_history)
            wr = round((wins / total_t * 100), 1) if total_t > 0 else 0.0

            account_summary = {
                "balance_usdt": round(usdt_bal, 4),
                "inr_balance": round(inr_bal, 4),
                "total_portfolio_value": round(total_equity, 2),
                "total_inr_value": round(total_inr_val, 2),
                "available_balance_usdt": round(usdt_bal, 4),
                "margin_locked_usdt": round(locked_margin, 2),
                "unrealized_pnl_usdt": round(unrealized_pnl, 2),
                "open_positions": live_open_positions,
                "open_positions_count": len(live_open_positions),
                "order_history": self.live_trade_history,
                "total_trades": total_t,
                "winning_trades": wins,
                "win_rate_pct": wr,
                "profit_factor": "1.00"
            }
        else:
            account_summary = self.paper_engine.get_summary()

        return {
            "status": "RUNNING" if self.is_running else "STOPPED",
            "mode": self.mode,
            "strategy": self.strategy.name,
            "strategy_key": self.strategy_name,
            "deployed_strategies": self.deployed_strategies,
            "available_strategies": list(AVAILABLE_STRATEGIES.keys()),
            "timeframe": self.timeframe,
            "leverage": self.leverage,
            "active_pairs": self.active_pairs,
            "market_prices": self.market_prices,
            "last_signals": self.last_signals,
            "paper_account": account_summary,
            "risk_settings": {
                "max_trade_margin_inr": self.risk_manager.max_trade_margin_inr,
                "risk_per_trade_inr": self.risk_manager.risk_per_trade_inr,
                "target_per_trade_inr": self.risk_manager.target_per_trade_inr,
                "usd_inr_rate": self.risk_manager.usd_inr_rate,
                "risk_per_trade_pct": self.risk_manager.risk_per_trade_pct,
                "lot_size_mode": self.risk_manager.lot_size_mode,
                "lot_size_value": self.risk_manager.lot_size_value,
                "stop_loss_pct": self.risk_manager.stop_loss_pct,
                "take_profit_pct": self.risk_manager.take_profit_pct,
                "trailing_stop_loss": self.risk_manager.trailing_enabled,
                "max_open_positions": self.risk_manager.max_open_positions,
                "max_daily_drawdown_pct": self.risk_manager.max_daily_drawdown_pct
            },
            "recent_logs": self.recent_activities[-30:],
            "iteration_count": self.iteration_count,
            "last_updated": int(time.time() * 1000)
        }
