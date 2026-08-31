"""
Telegram Notification Engine for CoinDCX Crypto Algo Bot
Sends instant real-time alerts for Trade Entries, Exits, PnL, Trailing SL, and System Events.
"""

import time
import logging
import threading
import requests
from typing import Dict, Any, Optional

from config import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_ENABLED,
    USD_INR_RATE
)

logger = logging.getLogger("TelegramNotifier")


class TelegramNotifier:
    """
    Handles real-time Telegram alerts asynchronously without blocking the trading loop.
    """

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        enabled: Optional[bool] = None
    ):
        self.bot_token = bot_token or TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or TELEGRAM_CHAT_ID
        self.enabled = enabled if enabled is not None else TELEGRAM_ENABLED
        self.api_url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage" if self.bot_token else None

    def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """
        Sends an HTML-formatted message to the configured Telegram chat in background thread.
        """
        if not self.enabled or not self.bot_token or not self.chat_id:
            return False

        def _send():
            try:
                payload = {
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": parse_mode,
                    "disable_web_page_preview": True
                }
                res = requests.post(self.api_url, json=payload, timeout=8)
                if res.status_code != 200:
                    logger.warning(f"Telegram alert failed: {res.text}")
            except Exception as e:
                logger.warning(f"Failed to dispatch Telegram message: {e}")

        # Run async in daemon thread to avoid stalling bot execution
        threading.Thread(target=_send, daemon=True).start()
        return True

    def notify_bot_started(self, mode: str, strategy: str, pairs: list, leverage: int):
        """Alerts that Bot Engine has launched."""
        pairs_str = ", ".join(pairs)
        msg = (
            f"🚀 <b>QUANTUM ALGO BOT STARTED</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🔹 <b>Mode:</b> <code>{mode} TRADING</code>\n"
            f"🔹 <b>Primary Strategy:</b> <code>{strategy}</code>\n"
            f"🔹 <b>Active Pairs:</b> <code>{pairs_str}</code>\n"
            f"🔹 <b>Leverage:</b> <code>{leverage}x</code>\n"
            f"🔹 <b>Time:</b> <code>{time.strftime('%Y-%m-%d %H:%M:%S')}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>Bot is actively monitoring high-liquidity order books...</i>"
        )
        self.send_message(msg)

    def notify_bot_stopped(self):
        """Alerts that Bot Engine was stopped."""
        msg = (
            f"🛑 <b>QUANTUM ALGO BOT STOPPED</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ Bot engine has been halted. No new orders will be generated.\n"
            f"🔹 <b>Time:</b> <code>{time.strftime('%Y-%m-%d %H:%M:%S')}</code>"
        )
        self.send_message(msg)

    def notify_trade_opened(self, trade: Dict[str, Any], mode: str = "LIVE"):
        """Sends rich alert when a new Futures trade is executed."""
        side = str(trade.get("side", "BUY")).upper()
        pair = trade.get("pair", "B-BTC_USDT")
        price = float(trade.get("price", trade.get("entry_price", 0.0)))
        qty = float(trade.get("quantity", trade.get("size", 0.0)))
        margin_usd = float(trade.get("margin", 0.0))
        margin_inr = margin_usd * USD_INR_RATE
        sl = float(trade.get("stop_loss", trade.get("stop_loss_price", 0.0)))
        tp = float(trade.get("take_profit", trade.get("take_profit_price", 0.0)))
        strat = trade.get("strategy_name", trade.get("strategy", "Algo Strategy"))
        reason = trade.get("reason", "Technical Setup")
        leverage = trade.get("leverage", 20)

        side_emoji = "🟢 <b>BUY / LONG</b>" if side == "BUY" else "🔴 <b>SELL / SHORT</b>"
        mode_badge = "🔥 [REAL LIVE ORDER]" if mode == "LIVE" else "📝 [PAPER SIMULATION]"

        msg = (
            f"{mode_badge}\n"
            f"⚡ <b>NEW POSITION OPENED</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Pair:</b> <code>{pair}</code>\n"
            f"🎯 <b>Signal:</b> {side_emoji} (<b>{leverage}x</b>)\n"
            f"💵 <b>Entry Price:</b> <code>${price:,.2f}</code>\n"
            f"📦 <b>Size:</b> <code>{qty}</code>\n"
            f"💰 <b>Capital Margin:</b> <code>₹{margin_inr:,.2f}</code> (${margin_usd:,.2f})\n"
            f"🛑 <b>Stop Loss:</b> <code>${sl:,.2f}</code>\n"
            f"🎯 <b>Take Profit:</b> <code>${tp:,.2f}</code>\n"
            f"🧠 <b>Strategy:</b> <code>{strat}</code>\n"
            f"📝 <b>Reason:</b> <i>{reason}</i>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🕒 <code>{time.strftime('%Y-%m-%d %H:%M:%S')}</code>"
        )
        self.send_message(msg)

    def notify_trade_closed(self, trade: Dict[str, Any], mode: str = "LIVE"):
        """Sends rich alert when an open position is closed with full PnL."""
        side = str(trade.get("side", "BUY")).upper()
        pair = trade.get("pair", "B-BTC_USDT")
        entry_price = float(trade.get("entry_price", 0.0))
        exit_price = float(trade.get("exit_price", 0.0))
        net_pnl_usd = float(trade.get("net_pnl", 0.0))
        net_pnl_inr = net_pnl_usd * USD_INR_RATE
        roe_pct = float(trade.get("roe_pct", 0.0))
        reason = trade.get("reason", "Target Reached")

        is_win = net_pnl_usd >= 0
        pnl_emoji = "🎉 <b>PROFIT WON</b> 🤑" if is_win else "🛑 <b>STOP LOSS HIT</b> 📉"
        mode_badge = "🔥 [REAL LIVE TRADE]" if mode == "LIVE" else "📝 [PAPER TRADE]"

        msg = (
            f"{mode_badge}\n"
            f"{pnl_emoji}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Pair:</b> <code>{pair}</code> ({side})\n"
            f"📥 <b>Entry:</b> <code>${entry_price:,.2f}</code>\n"
            f"📤 <b>Exit:</b> <code>${exit_price:,.2f}</code>\n"
            f"💰 <b>Net PnL (INR):</b> <b>{'₹+' if net_pnl_inr >= 0 else '₹'}{net_pnl_inr:,.2f}</b>\n"
            f"💵 <b>Net PnL (USDT):</b> <code>{'+$' if net_pnl_usd >= 0 else '-$'}{abs(net_pnl_usd):,.2f}</code>\n"
            f"📈 <b>ROE Return:</b> <code>{roe_pct:+.2f}%</code>\n"
            f"📋 <b>Exit Reason:</b> <code>{reason}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🕒 <code>{time.strftime('%Y-%m-%d %H:%M:%S')}</code>"
        )
        self.send_message(msg)

    def notify_trailing_sl(self, pair: str, side: str, old_sl: float, new_sl: float, peak_price: float):
        """Sends alert when trailing stop loss locks in profit."""
        msg = (
            f"🛡️ <b>TRAILING STOP LOSS UPDATED</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Pair:</b> <code>{pair}</code> ({side})\n"
            f"🚀 <b>Peak Price:</b> <code>${peak_price:,.2f}</code>\n"
            f"🔄 <b>New Locked SL:</b> <code>${new_sl:,.2f}</code> (Old: ${old_sl:,.2f})\n"
            f"<i>Profit secured against market reversals!</i>"
        )
        self.send_message(msg)

    def notify_circuit_breaker(self, equity: float, drop_pct: float):
        """Sends emergency warning when maximum daily drawdown circuit breaker trips."""
        msg = (
            f"🚨 <b>EMERGENCY CIRCUIT BREAKER ACTIVATED</b> 🚨\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ Maximum daily drawdown exceeded (<b>{drop_pct:.2f}%</b> drop today)!\n"
            f"🔒 All new order entries are temporarily blocked to protect remaining capital.\n"
            f"💰 <b>Current Balance:</b> <code>${equity:,.2f}</code>"
        )
        self.send_message(msg)
