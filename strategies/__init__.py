"""
Trading Strategies Module for Crypto Futures Bot
"""

from .strategy_base import BaseStrategy, TradingSignal
from .ema_rsi_volume import EmaRsiVolumeStrategy
from .trend_sniper import TrendSniperStrategy
from .momentum_trend import MomentumTrendStrategy
from .mean_reversion import MeanReversionStrategy
from .breakout_atr import BreakoutATRStrategy
from .bb_outside_trigger import BBOutsideTriggerStrategy
from .smc_liquidity_fvg import SMCLiquidityFVGStrategy
from .triple_supertrend_scalper import TripleSupertrendScalperStrategy
from .sideways_range_master import SidewaysRangeMasterStrategy

AVAILABLE_STRATEGIES = {
    "sideways_range_master": SidewaysRangeMasterStrategy,
    "triple_supertrend_scalper": TripleSupertrendScalperStrategy,
    "smc_liquidity_fvg": SMCLiquidityFVGStrategy,
    "ema_rsi_volume": EmaRsiVolumeStrategy,
    "trend_sniper": TrendSniperStrategy,
    "momentum_trend": MomentumTrendStrategy,
    "mean_reversion": MeanReversionStrategy,
    "bb_outside_trigger": BBOutsideTriggerStrategy,
    "breakout_atr": BreakoutATRStrategy
}

def get_strategy(name: str = "ema_rsi_volume") -> BaseStrategy:
    """Returns an instance of the requested strategy."""
    strategy_cls = AVAILABLE_STRATEGIES.get(name.lower(), EmaRsiVolumeStrategy)
    return strategy_cls()
