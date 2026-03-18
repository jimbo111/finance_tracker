"""Finnhub data provider.

Fetches stock quotes, US market status, and sector performance via the
Finnhub REST API. Requires a FINNHUB_API_KEY; degrades gracefully when
the key is absent.
"""

import logging
from typing import Any

from src.config import settings

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://finnhub.io/api/v1"

# Sector ETFs mapped to GICS sector names
_SECTOR_ETFS: list[tuple[str, str]] = [
    ("XLK", "Technology"),
    ("XLF", "Financials"),
    ("XLE", "Energy"),
    ("XLV", "Health Care"),
    ("XLY", "Consumer Discretionary"),
    ("XLP", "Consumer Staples"),
    ("XLI", "Industrials"),
    ("XLB", "Materials"),
    ("XLRE", "Real Estate"),
    ("XLU", "Utilities"),
    ("XLC", "Communication Services"),
]


def _normalise_quote(raw: dict[str, Any], symbol: str, name: str = "") -> dict[str, Any] | None:
    """Map a Finnhub /quote response to the standard quote schema.

    Args:
        raw: Raw Finnhub quote payload.
        symbol: Ticker symbol.
        name: Optional display name.

    Returns:
        Normalised quote dict.
    """
    current = raw.get("c", 0.0)
    if not current:
        # Zero price is never valid — treat as a failed/missing quote.
        return None
    previous_close = raw.get("pc", 0.0)
    change_pct = (
        round((current - previous_close) / previous_close * 100, 4)
        if previous_close
        else None
    )

    return {
        "symbol": symbol,
        "name": name or symbol,
        "price": current,
        "change_pct": change_pct,
        "volume": raw.get("v"),
        "source": "finnhub",
    }


class FinnhubProvider(BaseProvider):
    """Provider that wraps the Finnhub REST API.

    All methods return None / empty list when no API key is configured
    or when upstream calls fail, so callers need no special handling.
    """

    BASE_URL = _BASE_URL
    SOURCE_NAME = "finnhub"

    def _has_key(self) -> bool:
        """Return True when a non-empty API key is configured."""
        return bool(settings.finnhub_api_key)

    def _auth_headers(self) -> dict[str, str]:
        """Build headers dict with the Finnhub API key in X-Finnhub-Token.

        Passing the key as a header rather than a query param keeps it out
        of server access logs and proxy URLs.

        Returns:
            Headers dict with ``X-Finnhub-Token`` set.
        """
        return {"X-Finnhub-Token": settings.finnhub_api_key}

    async def fetch_quote(self, symbol: str, name: str = "") -> dict[str, Any] | None:
        """Fetch a single stock quote from Finnhub.

        Args:
            symbol: Ticker symbol (e.g. "AAPL").
            name: Optional human-readable name.

        Returns:
            Normalised quote dict, or None on failure / missing key.
        """
        if not self._has_key():
            logger.warning("[finnhub] No API key — skipping fetch_quote(%s)", symbol)
            return None

        data = await self._get(
            f"{_BASE_URL}/quote",
            params={"symbol": symbol},
            headers=self._auth_headers(),
        )
        if data is None or not isinstance(data, dict):
            return None
        return _normalise_quote(data, symbol, name)

    async def fetch_market_status(self) -> dict[str, Any] | None:
        """Fetch US market open/closed status.

        Returns:
            Dict with keys ``exchange``, ``holiday``, ``isOpen``, ``session``,
            and ``timezone``, or None on failure.
        """
        if not self._has_key():
            logger.warning("[finnhub] No API key — skipping fetch_market_status")
            return None

        data = await self._get(
            f"{_BASE_URL}/stock/market-status",
            params={"exchange": "US"},
            headers=self._auth_headers(),
        )
        if not isinstance(data, dict):
            return None

        return {
            "exchange": data.get("exchange"),
            "holiday": data.get("holiday"),
            "is_open": data.get("isOpen"),
            "session": data.get("session"),
            "timezone": data.get("timezone"),
            "source": "finnhub",
        }

    async def fetch_sector_performance(self) -> list[dict[str, Any]]:
        """Fetch sector performance via representative sector ETFs.

        Quotes each GICS-sector ETF individually and returns the full list
        of normalised results. Failures per-ETF are skipped silently.

        Returns:
            List of normalised quote dicts with a ``sector`` key added, or
            an empty list when no API key is configured.
        """
        if not self._has_key():
            logger.warning("[finnhub] No API key — skipping fetch_sector_performance")
            return []

        results: list[dict[str, Any]] = []
        for etf, sector in _SECTOR_ETFS:
            quote = await self.fetch_quote(etf, sector)
            if quote is not None:
                quote["sector"] = sector
                results.append(quote)

        return results
