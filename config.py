"""
Configuration settings for CoinDCX Futures Crypto Algo Bot
Supports Environment Variables, Paper Trading, and Live Trading configurations.
"""

import os
from pathlib import Path
from typing import List, Dict, Any

# Load .env file automatically
env_path = Path(__file__).resolve().parent / ".env"
if env_path.exists():
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip()

# Base URLs for CoinDCX
COINDCX_BASE_URL = os.getenv("COINDCX_BASE_URL", "https://api.coindcx.com")
COINDCX_PUBLIC_URL = os.getenv("COINDCX_PUBLIC_URL", "https://public.coindcx.com")

# API Credentials (Set in environment or .env file)
API_KEY = os.getenv("COINDCX_API_KEY", "")
API_SECRET = os.getenv("COINDCX_API_SECRET", "")

# Default Trading Mode: Strictly 'LIVE' (Real Money Execution)
TRADING_MODE = os.getenv("TRADING_MODE", "LIVE").upper()
if TRADING_MODE != "LIVE":
    TRADING_MODE = "LIVE"

# Whitelist of strictly Top High-Liquidity Crypto Futures Pairs on CoinDCX
# Low liquidity / shitcoins are strictly filtered out to prevent slippage and manipulation
HIGH_LIQUIDITY_PAIRS: List[str] = [
    "B-BTC_USDT",
    "B-ETH_USDT",
    "B-SOL_USDT",
    "B-BNB_USDT",
    "B-XRP_USDT",
    "B-DOGE_USDT",
    "B-ADA_USDT"
]

# Default Trading Pairs (CoinDCX Futures pair format)
DEFAULT_PAIRS: List[str] = [
    "B-BTC_USDT",
    "B-ETH_USDT",
    "B-SOL_USDT",
    "B-BNB_USDT",
    "B-XRP_USDT"
]

# Telegram Instant Alerts Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
TELEGRAM_ENABLED = os.getenv("TELEGRAM_ENABLED", "True").lower() == "true"

# Timeframes for analysis: '1m', '5m', '15m', '30m', '1h', '4h', '1d'
DEFAULT_TIMEFRAME = os.getenv("DEFAULT_TIMEFRAME", "15m")

# Default Futures Leverage Multiplier (1x to 25x or higher based on pair limits)
DEFAULT_LEVERAGE = int(os.getenv("DEFAULT_LEVERAGE", "20"))

# Risk Management Parameters
MAX_TRADE_MARGIN_INR = float(os.getenv("MAX_TRADE_MARGIN_INR", "1000.0"))
RISK_PER_TRADE_INR = float(os.getenv("RISK_PER_TRADE_INR", "50.0"))
TARGET_PER_TRADE_INR = float(os.getenv("TARGET_PER_TRADE_INR", "150.0"))
USD_INR_RATE = float(os.getenv("USD_INR_RATE", "90.0"))

RISK_CONFIG: Dict[str, Any] = {
    # Maximum margin/capital per single trade in INR (Strictly under Rs 1000)
    "max_trade_margin_inr": MAX_TRADE_MARGIN_INR,
    # Fixed SL / TP in INR (Rs 50 Risk, Rs 150 Target)
    "risk_per_trade_inr": RISK_PER_TRADE_INR,
    "target_per_trade_inr": TARGET_PER_TRADE_INR,
    "usd_inr_rate": USD_INR_RATE,
    # Percentage of total capital to risk per single trade (e.g. 1.5%)
    "risk_per_trade_pct": float(os.getenv("RISK_PER_TRADE_PCT", "2.0")),
    # Stop Loss percentage fallback
    "stop_loss_pct": float(os.getenv("STOP_LOSS_PCT", "0.5")),
    # Take Profit percentage fallback
    "take_profit_pct": float(os.getenv("TAKE_PROFIT_PCT", "1.5")),
    # Trailing Stop Loss enabled
    "trailing_stop_loss": os.getenv("TRAILING_STOP_LOSS", "True").lower() == "true",
    # Trailing Stop Loss trigger percentage (e.g. activate trailing once 0.5% in profit)
    "trailing_activation_pct": float(os.getenv("TRAILING_ACTIVATION_PCT", "0.5")),
    # Trailing distance percentage
    "trailing_callback_pct": float(os.getenv("TRAILING_CALLBACK_PCT", "0.3")),
    # Maximum concurrent open positions allowed
    "max_open_positions": int(os.getenv("MAX_OPEN_POSITIONS", "3")),
    # Max daily loss percentage to trigger circuit breaker
    "max_daily_drawdown_pct": float(os.getenv("MAX_DAILY_DRAWDOWN_PCT", "5.0")),
}

# Paper Trading Virtual Wallet Defaults
PAPER_WALLET_CONFIG: Dict[str, Any] = {
    "initial_balance_usdt": float(os.getenv("PAPER_INITIAL_BALANCE", "10000.0")),
    "fee_rate_pct": 0.05,  # 0.05% taker fee simulation
    "slippage_pct": 0.02   # 0.02% slippage simulation
}

# Web Dashboard and Webhook Server Settings
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", "5000"))
WEBHOOK_SECRET_PASSPHRASE = os.getenv("WEBHOOK_PASSPHRASE", "supersecret_crypto_webhook_key")
