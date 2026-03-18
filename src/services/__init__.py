"""Services layer — aggregation, computation, and persistence logic.

Each service is the single source of truth for its domain.  Providers
live under ``src/providers/`` and are imported inside service methods to
avoid circular imports.

Services:
    - :class:`~src.services.markets.MarketService`   — equity indices, forex, crypto
    - :class:`~src.services.macro.MacroService`      — FRED indicators, central bank rates
    - :class:`~src.services.risk.RiskService`        — VIX, fear/greed, yield curve, stablecoin peg
    - :class:`~src.services.trade.TradeService`      — energy prices, tariffs, prediction markets
    - :class:`~src.services.briefing.BriefingService` — daily morning briefing (main output)
"""

from src.services.briefing import BriefingService
from src.services.macro import MacroService
from src.services.markets import MarketService
from src.services.risk import RiskService
from src.services.trade import TradeService

__all__ = [
    "MarketService",
    "MacroService",
    "RiskService",
    "TradeService",
    "BriefingService",
]
