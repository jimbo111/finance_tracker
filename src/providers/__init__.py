"""Data providers for the finance tracker engine.

Each provider is an async HTTP client targeting a specific external data
source. All providers degrade gracefully — methods return None or an empty
list on failure rather than raising exceptions.
"""

from .bis import BISProvider
from .coingecko import CoinGeckoProvider
from .eia import EIAProvider
from .fear_greed import FearGreedProvider
from .finnhub import FinnhubProvider
from .fred import FREDProvider
from .polymarket import PolymarketProvider
from .wto import WTOProvider
from .yahoo_finance import YahooFinanceProvider

__all__ = [
    "BISProvider",
    "CoinGeckoProvider",
    "EIAProvider",
    "FearGreedProvider",
    "FinnhubProvider",
    "FREDProvider",
    "PolymarketProvider",
    "WTOProvider",
    "YahooFinanceProvider",
]
