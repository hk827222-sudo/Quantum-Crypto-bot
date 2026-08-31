"""
CoinDCX Futures REST API Client
Provides full authentication, market data retrieval, order routing,
and futures position management for CoinDCX.
"""

import time
import json
import hmac
import hashlib
import logging
from typing import Dict, Any, List, Optional
import requests
import pandas as pd

from config import COINDCX_BASE_URL, COINDCX_PUBLIC_URL, API_KEY, API_SECRET

logger = logging.getLogger("CoinDCXClient")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


class CoinDCXClient:
    """
    Official API Client for CoinDCX Spot & Futures Market.
    """

    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None):
        self.api_key = api_key or API_KEY
        self.api_secret = api_secret or API_SECRET
        self.base_url = COINDCX_BASE_URL.rstrip('/')
        self.public_url = COINDCX_PUBLIC_URL.rstrip('/')
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "CryptoAlgoBot/1.0 (CoinDCX-Futures-Engine)",
            "Accept": "application/json"
        })

    def _generate_signature(self, payload: Dict[str, Any]) -> str:
        """
        Generates HMAC-SHA256 signature required by CoinDCX authenticated endpoints.
        """
        if not self.api_secret:
            raise ValueError("API_SECRET is required to sign private requests.")
        
        json_body = json.dumps(payload, separators=(',', ':'))
        secret_bytes = bytes(self.api_secret, encoding='utf-8')
        signature = hmac.new(secret_bytes, json_body.encode('utf-8'), hashlib.sha256).hexdigest()
        return signature

    def _authenticated_request(self, method: str, endpoint: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Performs authenticated POST / GET requests with HMAC headers and timestamp.
        """
        if not self.api_key or not self.api_secret:
            return {"status": "error", "message": "CoinDCX API Key or Secret not configured."}

        url = f"{self.base_url}{endpoint}"
        payload = payload or {}
        
        # Mandatory epoch timestamp in milliseconds
        payload["timestamp"] = int(round(time.time() * 1000))
        
        try:
            signature = self._generate_signature(payload)
            headers = {
                "Content-Type": "application/json",
                "X-AUTH-APIKEY": self.api_key,
                "X-AUTH-SIGNATURE": signature
            }

            if method.upper() == "POST":
                response = self.session.post(url, data=json.dumps(payload, separators=(',', ':')), headers=headers, timeout=10)
            elif method.upper() == "GET":
                response = self.session.get(url, params=payload, headers=headers, timeout=10)
            else:
                response = self.session.request(method, url, json=payload, headers=headers, timeout=10)

            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP Error on {endpoint}: {e.response.text if e.response else str(e)}")
            try:
                return e.response.json()
            except Exception:
                return {"status": "error", "message": str(e), "code": e.response.status_code if e.response else 500}
        except Exception as e:
            logger.error(f"Request failed for {endpoint}: {str(e)}")
            return {"status": "error", "message": str(e)}

    # ==========================================
    # PUBLIC MARKET DATA ENDPOINTS
    # ==========================================

    def get_active_instruments(self) -> List[Dict[str, Any]]:
        """
        Fetches list of active futures derivatives instruments.
        """
        url = f"{self.base_url}/exchange/v1/derivatives/futures/data/active_instruments"
        try:
            res = self.session.get(url, timeout=8)
            if res.status_code == 200:
                data = res.json()
                return data if isinstance(data, list) else []
            return []
        except Exception as e:
            logger.warning(f"Error fetching active futures instruments: {e}")
            return []

    def get_ticker(self, pair: str = "B-BTC_USDT") -> Dict[str, Any]:
        """
        Fetches current ticker price and 24h market stats.
        """
        # CoinDCX Public Ticker
        url = f"{self.public_url}/market_data/ticker"
        try:
            res = self.session.get(url, timeout=6)
            if res.status_code == 200:
                data = res.json()
                # Find specific pair
                for item in data:
                    if item.get("market") == pair or item.get("symbol") == pair:
                        return {
                            "pair": pair,
                            "last_price": float(item.get("last_price", 0.0)),
                            "high": float(item.get("high", 0.0)),
                            "low": float(item.get("low", 0.0)),
                            "volume": float(item.get("volume", 0.0)),
                            "bid": float(item.get("bid", 0.0)),
                            "ask": float(item.get("ask", 0.0)),
                            "change_24_hour": float(item.get("change_24_hour", 0.0))
                        }
                # Fallback: if formatted as BTCUSDT
                clean_pair = pair.replace("B-", "").replace("_", "")
                for item in data:
                    if item.get("market") == clean_pair or item.get("symbol") == clean_pair:
                        return {
                            "pair": pair,
                            "last_price": float(item.get("last_price", 0.0)),
                            "high": float(item.get("high", 0.0)),
                            "low": float(item.get("low", 0.0)),
                            "volume": float(item.get("volume", 0.0)),
                            "bid": float(item.get("bid", 0.0)),
                            "ask": float(item.get("ask", 0.0)),
                            "change_24_hour": float(item.get("change_24_hour", 0.0))
                        }
            return {"pair": pair, "last_price": 0.0}
        except Exception as e:
            logger.warning(f"Error fetching ticker for {pair}: {e}")
            return {"pair": pair, "last_price": 0.0}

    def get_candles(self, pair: str = "B-BTC_USDT", interval: str = "15m", limit: int = 150, start_time: Optional[int] = None, end_time: Optional[int] = None) -> pd.DataFrame:
        """
        Fetches historical candlestick (OHLCV) data from CoinDCX with automatic pagination and resampling.
        Supported native intervals on CoinDCX: '1m', '15m', '1h', '1d'.
        Other intervals like '5m' are fetched as '1m' and automatically resampled in pandas.
        """
        url = f"{self.public_url}/market_data/candles"
        
        native_intervals = ["1m", "15m", "1h", "1d"]
        fetch_interval = interval
        need_resample = False
        resample_rule = None

        if interval not in native_intervals:
            if interval == "5m":
                fetch_interval = "1m"
                need_resample = True
                resample_rule = "5min"
            elif interval == "30m":
                fetch_interval = "15m"
                need_resample = True
                resample_rule = "30min"
            elif interval == "4h":
                fetch_interval = "1h"
                need_resample = True
                resample_rule = "4h"
            else:
                fetch_interval = "15m"

        target_raw_candles = limit * (5 if interval == "5m" else 2 if interval == "30m" else 4 if interval == "4h" else 1)
        all_raw_candles: List[Dict[str, Any]] = []
        current_end_time = end_time

        # Multi-page fetch loop
        max_pages = max(1, min(10, (target_raw_candles + 999) // 1000))
        for _ in range(max_pages):
            params = {
                "pair": pair,
                "interval": fetch_interval,
                "limit": min(1000, target_raw_candles - len(all_raw_candles))
            }
            if start_time:
                params["startTime"] = start_time
            if current_end_time:
                params["endTime"] = current_end_time

            try:
                res = self.session.get(url, params=params, timeout=10)
                if res.status_code == 200:
                    batch = res.json()
                    if not batch or not isinstance(batch, list):
                        break
                    all_raw_candles.extend(batch)
                    if len(batch) < 100 or len(all_raw_candles) >= target_raw_candles:
                        break
                    # Prepare next page by stepping back in time
                    oldest_ts = int(batch[-1].get("time", 0))
                    if oldest_ts <= 0:
                        break
                    current_end_time = oldest_ts - 1
                else:
                    break
            except Exception as e:
                logger.warning(f"Error in candle fetch page: {e}")
                break

        if not all_raw_candles:
            return pd.DataFrame(columns=["timestamp", "datetime", "open", "high", "low", "close", "volume"])

        # Deduplicate and sort ascending by time
        seen_times = set()
        unique_candles = []
        for c in all_raw_candles:
            t = int(c.get("time", 0))
            if t not in seen_times and t > 0:
                seen_times.add(t)
                unique_candles.append(c)

        unique_candles.sort(key=lambda x: int(x.get("time", 0)))

        df = pd.DataFrame(unique_candles)
        df.rename(columns={"time": "timestamp"}, inplace=True)
        for col in ["open", "high", "low", "close", "volume"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms")

        # Resample if needed
        if need_resample and resample_rule and len(df) > 0:
            df.set_index("datetime", inplace=True)
            resampled = df.resample(resample_rule).agg({
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "volume": "sum",
                "timestamp": "first"
            }).dropna().reset_index()
            df = resampled

        return df.tail(limit).reset_index(drop=True)

    def get_order_book(self, pair: str = "B-BTC_USDT") -> Dict[str, Any]:
        """
        Fetches current Order Book depth (Bids & Asks).
        """
        url = f"{self.public_url}/market_data/orderbook"
        try:
            res = self.session.get(url, params={"pair": pair}, timeout=6)
            if res.status_code == 200:
                return res.json()
            return {"bids": {}, "asks": {}}
        except Exception as e:
            logger.warning(f"Error fetching order book for {pair}: {e}")
            return {"bids": {}, "asks": {}}

    # ==========================================
    # PRIVATE AUTHENTICATED ENDPOINTS
    # ==========================================

    def get_balances(self) -> List[Dict[str, Any]]:
        """
        Fetches user wallet balances for USDT and crypto assets.
        """
        endpoint = "/exchange/v1/users/balances"
        return self._authenticated_request("POST", endpoint, {})

    def get_futures_positions(self) -> List[Dict[str, Any]]:
        """
        Fetches all open futures positions, leverage, entry price, and unrealized PnL.
        Supports both INR and USDT margin modes.
        """
        endpoint = "/exchange/v1/derivatives/futures/positions"
        payload = {
            "page": "1",
            "size": "20",
            "margin_currency_short_name": ["INR", "USDT"]
        }
        res = self._authenticated_request("POST", endpoint, payload)
        if isinstance(res, list):
            return res
        elif isinstance(res, dict) and "positions" in res:
            return res["positions"]
        return []

    def create_futures_order(
        self,
        pair: str,
        side: str,  # 'buy' (Long) or 'sell' (Short)
        order_type: str,  # 'market_order', 'limit_order', 'stop_limit'
        total_quantity: float,
        price: Optional[float] = None,
        leverage: int = 20,
        stop_price: Optional[float] = None,
        take_profit_price: Optional[float] = None,
        margin_type: str = "isolated",
        margin_currency_short_name: str = "INR"
    ) -> Dict[str, Any]:
        """
        Creates a futures order on CoinDCX with nested order structure.
        """
        endpoint = "/exchange/v1/derivatives/futures/orders/create"
        
        order_data: Dict[str, Any] = {
            "pair": pair,
            "side": side.lower(),
            "order_type": "market_order" if "market" in order_type.lower() else order_type.lower(),
            "total_quantity": float(total_quantity),
            "leverage": int(leverage),
            "position_margin_type": margin_type,
            "margin_currency_short_name": margin_currency_short_name
        }
        
        if order_type.lower() in ["limit_order", "limit"] and price is not None:
            order_data["price"] = float(price)
            order_data["time_in_force"] = "good_till_cancel"
            
        if stop_price is not None:
            order_data["stop_loss_price"] = float(stop_price)
            
        if take_profit_price is not None:
            order_data["take_profit_price"] = float(take_profit_price)

        payload = {
            "order": order_data
        }

        logger.info(f"Placing Live Futures Order: {side.upper()} {total_quantity} {pair} (Margin: {margin_currency_short_name})")
        res = self._authenticated_request("POST", endpoint, payload)
        if isinstance(res, list) and len(res) > 0:
            return res[0]
        return res

    def cancel_futures_order(self, order_id: str) -> Dict[str, Any]:
        """
        Cancels an active futures order by ID.
        """
        endpoint = "/exchange/v1/derivatives/futures/orders/cancel"
        payload = {"id": order_id}
        return self._authenticated_request("POST", endpoint, payload)

    def cancel_all_futures_orders(self, pair: Optional[str] = None) -> Dict[str, Any]:
        """
        Emergency cancel all open orders for a pair or account.
        """
        endpoint = "/exchange/v1/derivatives/futures/orders/cancel_all"
        payload = {}
        if pair:
            payload["pair"] = pair
        return self._authenticated_request("POST", endpoint, payload)

    def get_active_orders(self, pair: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Fetches currently active open orders.
        """
        endpoint = "/exchange/v1/derivatives/futures/orders"
        payload = {"status": "open"}
        if pair:
            payload["pair"] = pair
        res = self._authenticated_request("POST", endpoint, payload)
        if isinstance(res, list):
            return res
        return []
