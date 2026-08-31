"""
Main Entry Point for CoinDCX Crypto Algo Bot
Supports starting the Web Dashboard, CLI Bot runner, and CLI Backtester.
"""

import sys
import argparse
import logging

# Ensure UTF-8 output encoding for Windows CMD / PowerShell
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from config import WEB_HOST, WEB_PORT, TRADING_MODE
from bot_engine import BotEngine
from backtester import Backtester
from app import app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("Main")


def run_cli_backtest(strategy: str, pair: str, timeframe: str, candles: int, leverage: int):
    """Executes backtest from command line and prints report."""
    print("=" * 60)
    print(f">> RUNNING HISTORICAL BACKTEST: {strategy.upper()} on {pair} ({timeframe})")
    print("=" * 60)

    bt = Backtester(strategy_name=strategy, initial_capital=10000.0, leverage=leverage)
    res = bt.run(pair=pair, interval=timeframe, limit=candles)

    print(f"Strategy        : {res['strategy']}")
    print(f"Pair / Timeframe: {res['pair']} ({res['interval']})")
    print(f"Candles Tested  : {res['total_candles']}")
    print(f"Initial Capital : ${res['initial_capital']:,.2f}")
    print(f"Final Equity    : ${res['final_capital']:,.2f}")
    print(f"Net Profit/Loss : ${res['net_profit_usdt']:+,.2f} ({res['return_pct']:+.2f}%)")
    print(f"Total Trades    : {res['total_trades']} (Wins: {res['winning_trades']}, Losses: {res['losing_trades']})")
    print(f"Win Rate        : {res['win_rate_pct']}%")
    print(f"Profit Factor   : {res['profit_factor']}")
    print(f"Max Drawdown    : -{res['max_drawdown_pct']}%")
    print("=" * 60)


def run_self_test():
    """Runs automated diagnostics on indicators, client, paper engine, and strategies."""
    print("Running system diagnostics...")
    import subprocess
    ret = subprocess.run([sys.executable, "test_bot.py"])
    sys.exit(ret.returncode)


def main():
    parser = argparse.ArgumentParser(description="CoinDCX Futures Crypto Algo Bot")
    parser.add_argument("--backtest", action="store_true", help="Run backtest mode")
    parser.add_argument("--strategy", type=str, default="momentum_trend", help="Strategy key (momentum_trend, mean_reversion, breakout_atr)")
    parser.add_argument("--pair", type=str, default="B-BTC_USDT", help="Trading pair")
    parser.add_argument("--timeframe", type=str, default="5m", help="Candle timeframe (1m, 5m, 15m, 1h)")
    parser.add_argument("--candles", type=int, default=300, help="Number of candles")
    parser.add_argument("--leverage", type=int, default=5, help="Leverage multiplier")
    parser.add_argument("--port", type=int, default=WEB_PORT, help="Web dashboard port")
    parser.add_argument("--test", action="store_true", help="Run unit & integration tests")

    args = parser.parse_args()

    if args.test:
        run_self_test()
        return

    if args.backtest:
        run_cli_backtest(args.strategy, args.pair, args.timeframe, args.candles, args.leverage)
        return

    # Default mode: Start Web Control Dashboard & Terminal
    print("=" * 65)
    print(">>> QUANTUM ALGO - COINDCX FUTURES TRADING TERMINAL <<<")
    print(f"Mode      : {TRADING_MODE} TRADING")
    print(f"Dashboard : http://localhost:{args.port}")
    print(f"Webhook   : http://localhost:{args.port}/api/webhook")
    print("=" * 65)
    app.run(host=WEB_HOST, port=args.port, debug=False)


if __name__ == "__main__":
    main()
