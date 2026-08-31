"""
Technical Indicators Engine for Algorithmic Trading
Pure, high-performance vectorized calculations using Pandas & Numpy.
Includes EMA, RSI, Supertrend, Bollinger Bands, MACD, ATR, and Volume indicators.
"""

from typing import Tuple
import numpy as np
import pandas as pd


class TechnicalIndicators:
    """
    Computes technical indicators on OHLCV pandas DataFrames.
    """

    @staticmethod
    def add_ema(df: pd.DataFrame, period: int = 20, column: str = "close", output_col: str = None) -> pd.DataFrame:
        """Adds Exponential Moving Average (EMA)."""
        col_name = output_col or f"ema_{period}"
        df[col_name] = df[column].ewm(span=period, adjust=False).mean()
        return df

    @staticmethod
    def add_sma(df: pd.DataFrame, period: int = 20, column: str = "close", output_col: str = None) -> pd.DataFrame:
        """Adds Simple Moving Average (SMA)."""
        col_name = output_col or f"sma_{period}"
        df[col_name] = df[column].rolling(window=period).mean()
        return df

    @staticmethod
    def add_rsi(df: pd.DataFrame, period: int = 14, column: str = "close", output_col: str = "rsi") -> pd.DataFrame:
        """
        Adds Relative Strength Index (RSI) using standard Wilder's smoothing.
        """
        delta = df[column].diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        # Exponential moving average for Wilder's smoothing
        avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

        rs = avg_gain / (avg_loss + 1e-10)
        df[output_col] = 100 - (100 / (1 + rs))
        return df

    @staticmethod
    def add_atr(df: pd.DataFrame, period: int = 14, output_col: str = "atr") -> pd.DataFrame:
        """
        Adds Average True Range (ATR).
        """
        high = df["high"]
        low = df["low"]
        close_prev = df["close"].shift(1)

        tr1 = high - low
        tr2 = (high - close_prev).abs()
        tr3 = (low - close_prev).abs()

        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        df[output_col] = true_range.rolling(window=period).mean()
        return df

    @staticmethod
    def add_supertrend(df: pd.DataFrame, period: int = 10, multiplier: float = 3.0) -> pd.DataFrame:
        """
        Adds Supertrend Indicator (Supertrend Line, Direction: 1 for Bullish, -1 for Bearish).
        """
        # Ensure ATR is calculated
        df = TechnicalIndicators.add_atr(df, period=period, output_col="st_atr")
        
        hl2 = (df["high"] + df["low"]) / 2.0
        basic_upperband = hl2 + (multiplier * df["st_atr"])
        basic_lowerband = hl2 - (multiplier * df["st_atr"])

        final_upperband = basic_upperband.copy()
        final_lowerband = basic_lowerband.copy()
        supertrend = pd.Series(0.0, index=df.index)
        direction = pd.Series(1, index=df.index)

        closes = df["close"].values
        u_band = basic_upperband.values
        l_band = basic_lowerband.values
        f_u_band = np.zeros(len(df))
        f_l_band = np.zeros(len(df))
        st_arr = np.zeros(len(df))
        dir_arr = np.ones(len(df), dtype=int)

        for i in range(1, len(df)):
            # Final Upper Band
            if u_band[i] < f_u_band[i-1] or closes[i-1] > f_u_band[i-1]:
                f_u_band[i] = u_band[i]
            else:
                f_u_band[i] = f_u_band[i-1]

            # Final Lower Band
            if l_band[i] > f_l_band[i-1] or closes[i-1] < f_l_band[i-1]:
                f_l_band[i] = l_band[i]
            else:
                f_l_band[i] = f_l_band[i-1]

            # Supertrend value & Direction
            if dir_arr[i-1] == 1:
                if closes[i] < f_l_band[i]:
                    dir_arr[i] = -1
                    st_arr[i] = f_u_band[i]
                else:
                    dir_arr[i] = 1
                    st_arr[i] = f_l_band[i]
            else:
                if closes[i] > f_u_band[i]:
                    dir_arr[i] = 1
                    st_arr[i] = f_l_band[i]
                else:
                    dir_arr[i] = -1
                    st_arr[i] = f_u_band[i]

        df["supertrend"] = st_arr
        df["supertrend_direction"] = dir_arr  # 1 = Bullish (Long), -1 = Bearish (Short)
        return df

    @staticmethod
    def add_bollinger_bands(df: pd.DataFrame, period: int = 20, std_dev: float = 2.0) -> pd.DataFrame:
        """
        Adds Bollinger Bands (Upper, Middle, Lower, Bandwidth).
        """
        df["bb_middle"] = df["close"].rolling(window=period).mean()
        df["bb_std"] = df["close"].rolling(window=period).std()
        df["bb_upper"] = df["bb_middle"] + (std_dev * df["bb_std"])
        df["bb_lower"] = df["bb_middle"] - (std_dev * df["bb_std"])
        df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / (df["bb_middle"] + 1e-10) * 100.0
        df["bb_pct"] = (df["close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"] + 1e-10)
        return df

    @staticmethod
    def add_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
        """
        Adds MACD line, Signal line, and MACD Histogram.
        """
        ema_fast = df["close"].ewm(span=fast, adjust=False).mean()
        ema_slow = df["close"].ewm(span=slow, adjust=False).mean()
        df["macd_line"] = ema_fast - ema_slow
        df["macd_signal"] = df["macd_line"].ewm(span=signal, adjust=False).mean()
        df["macd_hist"] = df["macd_line"] - df["macd_signal"]
        return df

    @staticmethod
    def add_volume_profile(df: pd.DataFrame, period: int = 20) -> pd.DataFrame:
        """
        Adds Volume moving average and detects volume spikes (> 1.5x average).
        """
        if "volume" in df.columns:
            df["vol_sma"] = df["volume"].rolling(window=period).mean()
            df["vol_spike"] = df["volume"] > (df["vol_sma"] * 1.5)
        return df

    @staticmethod
    def add_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        """
        Adds Average Directional Index (ADX) and +DI / -DI to measure trend strength.
        ADX > 22 indicates strong trend, ADX < 20 indicates choppy/sideways range.
        """
        high = df["high"]
        low = df["low"]
        close = df["close"]

        # True Range
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Directional Movement
        up_move = high - high.shift(1)
        down_move = low.shift(1) - low

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

        tr_smooth = pd.Series(tr).ewm(alpha=1.0/period, adjust=False).mean()
        plus_di = 100.0 * (pd.Series(plus_dm, index=df.index).ewm(alpha=1.0/period, adjust=False).mean() / (tr_smooth + 1e-10))
        minus_di = 100.0 * (pd.Series(minus_dm, index=df.index).ewm(alpha=1.0/period, adjust=False).mean() / (tr_smooth + 1e-10))

        dx = 100.0 * ((plus_di - minus_di).abs() / (plus_di + minus_di + 1e-10))
        adx = dx.ewm(alpha=1.0/period, adjust=False).mean()

        df["plus_di"] = plus_di
        df["minus_di"] = minus_di
        df["adx"] = adx
        return df

    @staticmethod
    def add_stoch_rsi(df: pd.DataFrame, period: int = 14, smooth_k: int = 3, smooth_d: int = 3) -> pd.DataFrame:
        """
        Adds Stochastic RSI (Fast %K and Slow %D).
        Stoch RSI = (RSI - Min RSI) / (Max RSI - Min RSI) * 100
        """
        if "rsi" not in df.columns:
            df = TechnicalIndicators.add_rsi(df, period=period)
        
        rsi = df["rsi"]
        min_rsi = rsi.rolling(window=period).min()
        max_rsi = rsi.rolling(window=period).max()
        stoch_rsi = 100.0 * (rsi - min_rsi) / (max_rsi - min_rsi + 1e-10)
        
        df["stoch_rsi_k"] = stoch_rsi.rolling(window=smooth_k).mean()
        df["stoch_rsi_d"] = df["stoch_rsi_k"].rolling(window=smooth_d).mean()
        return df

    @classmethod
    def apply_all(cls, df: pd.DataFrame) -> pd.DataFrame:
        """
        Computes the complete suite of technical indicators in one unified call.
        """
        if df.empty or len(df) < 30:
            return df
        
        df = cls.add_ema(df, 9, output_col="ema_9")
        df = cls.add_ema(df, 21, output_col="ema_21")
        df = cls.add_ema(df, 50, output_col="ema_50")
        df = cls.add_ema(df, 200, output_col="ema_200")
        df = cls.add_rsi(df, 14, output_col="rsi")
        df = cls.add_atr(df, 14, output_col="atr")
        df = cls.add_adx(df, 14)
        df = cls.add_supertrend(df, 10, 3.0)
        df = cls.add_bollinger_bands(df, 20, 2.0)
        df = cls.add_macd(df, 12, 26, 9)
        df = cls.add_volume_profile(df, 20)
        return df
