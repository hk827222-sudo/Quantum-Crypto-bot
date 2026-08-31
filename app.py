"""
Web Control Center & Webhook Server for CoinDCX Crypto Algo Bot
Built with Flask, providing REST APIs, Live Telemetry, Strategy Controls,
Backtesting on demand, and TradingView Webhook Integrations.
"""

import os
import json
import time
import uuid
import logging
import pandas as pd
from flask import Flask, render_template, request, jsonify
from flask_cors import CORS

from config import WEB_HOST, WEB_PORT, WEBHOOK_SECRET_PASSPHRASE
from bot_engine import BotEngine
from backtester import Backtester
from coindcx_client import CoinDCXClient
from indicators import TechnicalIndicators

# Initialize Flask App
app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)

logger = logging.getLogger("WebApp")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Global Bot Instance
bot = BotEngine()
bot.start()  # Auto-start live bot engine loop on launch


# ==========================================
# WEB UI ROUTES
# ==========================================

@app.route("/")
def index():
    """Renders the main Crypto Algo Terminal dashboard."""
    return render_template("index.html")


# ==========================================
# REST API ENDPOINTS
# ==========================================

@app.route("/api/telemetry", methods=["GET"])
def get_telemetry():
    """Returns comprehensive real-time system state."""
    return jsonify(bot.get_dashboard_telemetry())


@app.route("/api/control/start", methods=["POST"])
def start_bot():
    """Starts the bot trading loop."""
    bot.start()
    return jsonify({"status": "success", "message": "Bot Engine started successfully."})


@app.route("/api/control/stop", methods=["POST"])
def stop_bot():
    """Stops the bot trading loop."""
    bot.stop()
    return jsonify({"status": "success", "message": "Bot Engine stopped."})


@app.route("/api/control/mode", methods=["POST"])
def switch_mode():
    """Switches trading mode between 'PAPER' and 'LIVE'."""
    data = request.get_json() or {}
    new_mode = data.get("mode", "PAPER")
    bot.set_trading_mode(new_mode)
    return jsonify({"status": "success", "mode": bot.mode})


@app.route("/api/control/strategy", methods=["POST"])
def switch_strategy():
    """Switches active strategy."""
    data = request.get_json() or {}
    strat = data.get("strategy", "trend_sniper")
    bot.set_strategy(strat)
    return jsonify({"status": "success", "strategy": bot.strategy.name, "params": bot.strategy.get_params()})


@app.route("/api/strategy/params", methods=["GET", "POST"])
def manage_strategy_params():
    """Gets or updates runtime strategy parameters."""
    if request.method == "GET":
        return jsonify({
            "status": "success",
            "strategy": bot.strategy.name,
            "strategy_key": bot.strategy_name,
            "params": bot.strategy.get_params()
        })
    else:
        data = request.get_json() or {}
        new_params = data.get("params", data)
        bot.strategy.set_params(new_params)
        bot.add_activity_log(f"Strategy parameters updated: {new_params}", "info")
        return jsonify({
            "status": "success",
            "message": "Strategy parameters updated successfully.",
            "params": bot.strategy.get_params()
        })


@app.route("/api/control/panic", methods=["POST"])
def panic_close():
    """Emergency close of all open positions."""
    res = bot.close_all_positions(reason="Web Panic Button Triggered")
    return jsonify(res)


@app.route("/api/control/reset_paper", methods=["POST"])
def reset_paper_wallet():
    """Resets paper account to clean initial state."""
    data = request.get_json() or {}
    initial_balance = float(data.get("balance", 10000.0))
    bot.paper_engine.reset_account(initial_balance)
    bot.add_activity_log(f"Paper wallet reset to ${initial_balance:,.2f}", "warning")
    return jsonify({"status": "success", "balance": initial_balance})


@app.route("/api/control/trade", methods=["POST"])
def manual_trade():
    """Manually places a live trade."""
    data = request.get_json() or {}
    pair = data.get("pair", "B-BTC_USDT")
    side = data.get("side", "BUY").upper()
    qty = float(data.get("quantity", 0))
    strat = data.get("strategy", bot.strategy.name)

    ticker = bot.client.get_ticker(pair)
    curr_price = float(ticker.get("last_price", 0.0))
    if curr_price <= 0:
        candles_df = bot.client.get_candles(pair=pair, interval="15m", limit=5)
        if not candles_df.empty:
            curr_price = float(candles_df.iloc[-1]["close"])
    if curr_price <= 0:
        curr_price = 87450.0  # Fallback market level

    equity = bot.paper_engine.balance_usdt if bot.mode == "PAPER" else 10000.0
    if qty <= 0:
        qty, sl, tp = bot.risk_manager.calculate_position_size(
            total_equity=equity,
            entry_price=curr_price,
            stop_loss_price=None,
            leverage=bot.leverage,
            pair=pair,
            side=side
        )
    else:
        sl_pct = bot.risk_manager.stop_loss_pct / 100.0
        tp_pct = bot.risk_manager.take_profit_pct / 100.0
        sl = curr_price * (1 - sl_pct) if side == "BUY" else curr_price * (1 + sl_pct)
        tp = curr_price * (1 + tp_pct) if side == "BUY" else curr_price * (1 - tp_pct)

    if bot.mode == "LIVE":
        res = bot.client.create_futures_order(
            pair=pair,
            side="buy" if side == "BUY" else "sell",
            order_type="market_order",
            total_quantity=qty,
            leverage=bot.leverage,
            stop_price=sl,
            take_profit_price=tp
        )
        trade_record = {
            "id": str(uuid.uuid4())[:8],
            "pair": pair,
            "side": side,
            "quantity": qty,
            "entry_price": curr_price,
            "exit_price": curr_price,
            "leverage": bot.leverage,
            "stop_loss": sl,
            "take_profit": tp,
            "net_pnl": 0.0,
            "roe_pct": 0.0,
            "status": "OPEN",
            "strategy": strat,
            "reason": "Manual Live Order",
            "timestamp": int(time.time() * 1000),
            "time_str": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        bot.live_trade_history.insert(0, trade_record)
        bot._save_live_trade_history()
        bot.add_activity_log(f"🚀 [REAL LIVE ORDER] Placed {side} {qty} {pair} @ ${curr_price:,.2f} | Strategy: {strat}", "success")
        bot.notifier.notify_trade_opened({
            "pair": pair,
            "side": side,
            "quantity": qty,
            "price": curr_price,
            "margin": (qty * curr_price) / bot.leverage,
            "stop_loss": sl,
            "take_profit": tp,
            "leverage": bot.leverage,
            "strategy_name": strat,
            "reason": "Manual Order from Dashboard"
        }, mode="LIVE")
        return jsonify({"status": "success", "order": res, "trade": trade_record})
    else:
        res = bot.paper_engine.open_position(
            pair=pair,
            side=side.lower(),
            quantity=qty,
            current_price=curr_price,
            leverage=bot.leverage,
            stop_loss_price=round(sl, 4) if sl else None,
            take_profit_price=round(tp, 4) if tp else None,
            strategy_name=strat
        )
        bot.add_activity_log(f"Live Trade Placed: {side} {pair} ({qty}) @ ${curr_price:,.2f} | Strategy: {strat}", "success")
        bot.notifier.notify_trade_opened({
            "pair": pair,
            "side": side,
            "quantity": qty,
            "price": curr_price,
            "margin": (qty * curr_price) / bot.leverage,
            "stop_loss": sl,
            "take_profit": tp,
            "leverage": bot.leverage,
            "strategy_name": strat,
            "reason": "Manual Order from Dashboard"
        }, mode="PAPER")
        return jsonify(res)


@app.route("/api/telegram/test", methods=["POST"])
def test_telegram_alert():
    """Sends a test broadcast notification to verify Telegram Bot configuration."""
    data = request.get_json() or {}
    token = data.get("token")
    chat_id = data.get("chat_id")
    
    if token:
        bot.notifier.bot_token = token
        bot.notifier.api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    if chat_id:
        bot.notifier.chat_id = chat_id

    test_msg = (
        f"🤖 <b>QUANTUM ALGO - TELEGRAM TEST NOTIFICATION</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ <b>Telegram Bot Connection:</b> <code>SUCCESSFUL</code>\n"
        f"🔹 <b>Trading Mode:</b> <code>{bot.mode} REAL MONEY</code>\n"
        f"🔹 <b>Leverage:</b> <code>{bot.leverage}x</code>\n"
        f"🔹 <b>High-Liquidity Pairs:</b> <code>{', '.join(bot.active_pairs)}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>You will receive instant alerts for every trade entry, exit, PnL & Trailing SL!</i>"
    )
    sent = bot.notifier.send_message(test_msg)
    if sent:
        bot.add_activity_log("✅ Telegram test message dispatched successfully.", "success")
        return jsonify({"status": "success", "message": "Test Telegram message sent!"})
    else:
        return jsonify({"status": "error", "message": "Telegram Bot Token or Chat ID not configured in .env"}), 400


@app.route("/api/control/settings", methods=["POST"])
def update_settings():
    """Updates bot runtime parameters like leverage, pairs, risk %, max trade INR, SL/TP INR."""
    data = request.get_json() or {}
    if "leverage" in data:
        bot.leverage = int(data["leverage"])
    if "pairs" in data and isinstance(data["pairs"], list):
        bot.active_pairs = data["pairs"]
    if "timeframe" in data:
        bot.timeframe = str(data["timeframe"])
    if "max_trade_margin_inr" in data:
        bot.risk_manager.max_trade_margin_inr = float(data["max_trade_margin_inr"])
    if "risk_per_trade_inr" in data:
        bot.risk_manager.risk_per_trade_inr = float(data["risk_per_trade_inr"])
    if "target_per_trade_inr" in data:
        bot.risk_manager.target_per_trade_inr = float(data["target_per_trade_inr"])
    if "usd_inr_rate" in data:
        bot.risk_manager.usd_inr_rate = float(data["usd_inr_rate"])
    if "risk_per_trade_pct" in data:
        bot.risk_manager.risk_per_trade_pct = float(data["risk_per_trade_pct"])
    if "lot_size_mode" in data:
        bot.risk_manager.lot_size_mode = str(data["lot_size_mode"])
    if "lot_size_value" in data:
        bot.risk_manager.lot_size_value = float(data["lot_size_value"])
    if "stop_loss_pct" in data:
        bot.risk_manager.stop_loss_pct = float(data["stop_loss_pct"])
    if "take_profit_pct" in data:
        bot.risk_manager.take_profit_pct = float(data["take_profit_pct"])
    if "trailing_stop_loss" in data:
        bot.risk_manager.trailing_enabled = bool(data["trailing_stop_loss"])

    bot.add_activity_log(
        f"Settings updated: Max Margin: ₹{bot.risk_manager.max_trade_margin_inr:.2f} | Risk: ₹{bot.risk_manager.risk_per_trade_inr:.2f} | Target: ₹{bot.risk_manager.target_per_trade_inr:.2f}",
        "info"
    )
    return jsonify({"status": "success", "message": "Settings updated."})


@app.route("/api/candles", methods=["GET"])
def get_candles():
    """Fetches candle data with precalculated technical indicators for live charting."""
    pair = request.args.get("pair", "B-BTC_USDT")
    timeframe = request.args.get("timeframe", "5m")
    limit = int(request.args.get("limit", 120))

    df = bot.client.get_candles(pair=pair, interval=timeframe, limit=limit)
    if df.empty:
        # Fallback to benchmark data
        backtester = Backtester()
        df = backtester.generate_synthetic_data(days=5, interval_mins=5)
    
    # Calculate all indicators for the chart
    df = TechnicalIndicators.apply_all(df)

    candles = []
    for _, row in df.iterrows():
        candles.append({
            "time": int(row.get("timestamp", 0)),
            "open": float(row.get("open", 0)),
            "high": float(row.get("high", 0)),
            "low": float(row.get("low", 0)),
            "close": float(row.get("close", 0)),
            "volume": float(row.get("volume", 0)),
            "ema_9": float(row["ema_9"]) if pd.notna(row.get("ema_9")) else None,
            "ema_21": float(row["ema_21"]) if pd.notna(row.get("ema_21")) else None,
            "ema_50": float(row["ema_50"]) if pd.notna(row.get("ema_50")) else None,
            "ema_200": float(row["ema_200"]) if pd.notna(row.get("ema_200")) else None,
            "bb_upper": float(row["bb_upper"]) if pd.notna(row.get("bb_upper")) else None,
            "bb_lower": float(row["bb_lower"]) if pd.notna(row.get("bb_lower")) else None,
            "bb_middle": float(row["bb_middle"]) if pd.notna(row.get("bb_middle")) else None,
            "supertrend": float(row["supertrend"]) if pd.notna(row.get("supertrend")) else None,
            "supertrend_direction": int(row["supertrend_direction"]) if pd.notna(row.get("supertrend_direction")) else 1,
            "rsi": float(row["rsi"]) if pd.notna(row.get("rsi")) else None,
            "atr": float(row["atr"]) if pd.notna(row.get("atr")) else None
        })
    return jsonify({"pair": pair, "candles": candles, "strategy": bot.strategy_name})


@app.route("/api/control/deployed_strategies", methods=["POST"])
def update_deployed_strategies():
    """Sets the list of strategies actively evaluated by the bot loop."""
    data = request.get_json() or {}
    strategies = data.get("strategies", [])
    if isinstance(strategies, list) and strategies:
        bot.set_deployed_strategies(strategies)
        return jsonify({
            "status": "success",
            "deployed_strategies": bot.deployed_strategies,
            "primary_strategy": bot.strategy_name
        })
    return jsonify({"status": "error", "message": "Invalid strategies list"}), 400


@app.route("/api/backtest", methods=["POST"])
def run_backtest():
    """Executes single or comparative multi-strategy backtesting."""
    data = request.get_json() or {}
    strategies = data.get("strategies")
    single_strat = data.get("strategy", "mean_reversion")
    pair = data.get("pair", "B-BTC_USDT")
    timeframe = data.get("timeframe", "15m")
    limit = int(data.get("candles", 500))
    capital = float(data.get("capital", 10000.0))
    leverage = int(data.get("leverage", 5))
    lot_size_mode = data.get("lot_size_mode", "auto")
    lot_size_value = float(data.get("lot_size_value", 0.0))
    start_date = data.get("start_date")
    end_date = data.get("end_date")

    # If list of multiple strategies provided
    if isinstance(strategies, list) and len(strategies) > 0:
        results_list = []
        for s_key in strategies:
            bt = Backtester(
                strategy_name=s_key,
                initial_capital=capital,
                leverage=leverage,
                lot_size_mode=lot_size_mode,
                lot_size_value=lot_size_value
            )
            res = bt.run(
                pair=pair,
                interval=timeframe,
                limit=limit,
                start_date=start_date,
                end_date=end_date
            )
            res["strategy_key"] = s_key
            res["strategy_name"] = res.get("strategy", s_key)
            results_list.append(res)

        # Sort by Net Profit descending
        sorted_results = sorted(results_list, key=lambda x: x.get("net_profit_usdt", -999999), reverse=True)
        best_strat = sorted_results[0] if sorted_results else {}

        return jsonify({
            "is_multi": True,
            "pair": pair,
            "interval": timeframe,
            "period_start": best_strat.get("period_start", start_date),
            "period_end": best_strat.get("period_end", end_date),
            "total_candles": best_strat.get("total_candles", 0),
            "best_strategy_key": best_strat.get("strategy_key", single_strat),
            "best_strategy_name": best_strat.get("strategy", ""),
            "multi_results": sorted_results
        })
    else:
        backtester = Backtester(
            strategy_name=single_strat,
            initial_capital=capital,
            leverage=leverage,
            lot_size_mode=lot_size_mode,
            lot_size_value=lot_size_value
        )
        results = backtester.run(
            pair=pair,
            interval=timeframe,
            limit=limit,
            start_date=start_date,
            end_date=end_date
        )
        results["is_multi"] = False
        results["strategy_key"] = single_strat
        return jsonify(results)


# ==========================================
# TRADINGVIEW WEBHOOK ENDPOINT
# ==========================================

@app.route("/api/webhook", methods=["POST"])
def receive_webhook():
    """
    Receives automated trading signals from TradingView pine script alerts.
    """
    payload = request.get_json(force=True, silent=True) or {}
    
    # Verify passphrase
    passphrase = payload.get("passphrase") or request.headers.get("X-Passphrase")
    if passphrase != WEBHOOK_SECRET_PASSPHRASE:
        logger.warning(f"Unauthorized webhook attempt with secret: {passphrase}")
        return jsonify({"status": "error", "message": "Invalid passphrase"}), 401

    res = bot.process_webhook_signal(payload)
    return jsonify(res)


def run_server():
    """Starts the Flask server."""
    logger.info(f"Starting Crypto Algo Bot Dashboard on http://{WEB_HOST}:{WEB_PORT}")
    app.run(host=WEB_HOST, port=WEB_PORT, debug=False)


if __name__ == "__main__":
    run_server()
