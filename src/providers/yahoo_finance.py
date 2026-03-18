"""Yahoo Finance data provider.

Fetches equity indices, commodities, forex, and single-symbol quotes via
the undocumented Yahoo Finance chart API. No API key required.

Rate-limit note: requests are staggered with a 150 ms delay between
symbols to avoid Yahoo's soft rate limits.
"""

import asyncio
import logging
from typing import Any

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

_INDICES: list[tuple[str, str]] = [
    ("^GSPC", "S&P 500"),
    ("^DJI", "Dow Jones"),
    ("^IXIC", "NASDAQ"),
    ("^RUT", "Russell 2000"),
]

_COMMODITIES: list[tuple[str, str]] = [
    ("GC=F", "Gold"),
    ("SI=F", "Silver"),
    ("CL=F", "WTI Crude"),
    ("BZ=F", "Brent Crude"),
    ("NG=F", "Natural Gas"),
    ("HG=F", "Copper"),
]

# VIX is a volatility index, not a commodity — kept separate for clarity.
_VIX_SYMBOL = "^VIX"
_VIX_NAME = "VIX"

_FOREX: list[tuple[str, str]] = [
    ("DX-Y.NYB", "US Dollar Index"),
    ("EURUSD=X", "EUR/USD"),
    ("GBPUSD=X", "GBP/USD"),
    ("JPY=X", "USD/JPY"),
    ("CNY=X", "USD/CNY"),
]

_STAGGER_DELAY = 0.15  # seconds


def _parse_quote(data: dict[str, Any], symbol: str, name: str) -> dict[str, Any] | None:
    """Extract standardised quote fields from a Yahoo chart response.

    Args:
        data: Raw JSON body from the chart endpoint.
        symbol: Ticker symbol used in the request.
        name: Human-readable instrument name.

    Returns:
        Normalised quote dict, or None if the response is malformed.
    """
    try:
        result = data["chart"]["result"]
        if not result:
            return None
        meta: dict[str, Any] = result[0]["meta"]
        price = meta.get("regularMarketPrice")
        prev_close = meta.get("chartPreviousClose")
        change_pct = None
        if price is not None and prev_close:
            change_pct = round((price - prev_close) / prev_close * 100, 4)
        return {
            "symbol": symbol,
            "name": name or meta.get("shortName") or meta.get("longName") or symbol,
            "price": price,
            "change_pct": change_pct,
            "previous_close": prev_close,
            "volume": meta.get("regularMarketVolume"),
            "day_high": meta.get("regularMarketDayHigh"),
            "day_low": meta.get("regularMarketDayLow"),
            "fifty_two_week_high": meta.get("fiftyTwoWeekHigh"),
            "fifty_two_week_low": meta.get("fiftyTwoWeekLow"),
            "source": "yahoo",
        }
    except (KeyError, IndexError, TypeError) as exc:
        logger.warning("[yahoo] Failed to parse quote for %s: %s", symbol, exc)
        return None


class YahooFinanceProvider(BaseProvider):
    """Provider that wraps the Yahoo Finance chart API.

    All methods stagger requests by 150 ms between symbols to stay
    within Yahoo's soft rate limits. Each method returns an empty list
    (not None) so callers can safely iterate without a None guard.
    """

    BASE_URL = _BASE_URL
    SOURCE_NAME = "yahoo"

    async def fetch_quote(self, symbol: str, name: str = "") -> dict[str, Any] | None:
        """Fetch a single symbol quote.

        Args:
            symbol: Yahoo Finance ticker symbol.
            name: Optional human-readable name to include in the result.

        Returns:
            Normalised quote dict, or None on failure.
        """
        url = _BASE_URL.format(symbol=symbol)
        data = await self._get(url, params={"interval": "1d", "range": "5d"})
        if data is None or not isinstance(data, dict):
            return None
        return _parse_quote(data, symbol, name or symbol)

    async def _fetch_batch(
        self, symbols: list[tuple[str, str]]
    ) -> list[dict[str, Any]]:
        """Fetch a list of (symbol, name) pairs with inter-request staggering.

        Args:
            symbols: Ordered list of (ticker, display_name) tuples.

        Returns:
            List of successful quote dicts (failures are silently dropped).
        """
        results: list[dict[str, Any]] = []
        for i, (symbol, name) in enumerate(symbols):
            if i > 0:
                await asyncio.sleep(_STAGGER_DELAY)
            quote = await self.fetch_quote(symbol, name)
            if quote is not None:
                results.append(quote)
        return results

    async def fetch_indices(self) -> list[dict[str, Any]]:
        """Fetch major US equity index quotes.

        Returns:
            List of quote dicts for S&P 500, Dow Jones, NASDAQ, Russell 2000.
        """
        return await self._fetch_batch(_INDICES)

    async def fetch_commodities(self) -> list[dict[str, Any]]:
        """Fetch commodity quotes.

        Returns:
            List of quote dicts for Gold, Silver, WTI, Brent, Natural Gas,
            and Copper.
        """
        return await self._fetch_batch(_COMMODITIES)

    async def fetch_vix(self) -> dict[str, Any] | None:
        """Fetch the CBOE Volatility Index (VIX).

        VIX is a market sentiment / volatility gauge, not a commodity.
        Exposed as a dedicated method so callers can place it in the
        appropriate data bucket (e.g. alongside indices or risk metrics).

        Returns:
            Normalised quote dict for VIX, or None on failure.
        """
        return await self.fetch_quote(_VIX_SYMBOL, _VIX_NAME)

    async def fetch_forex(self) -> list[dict[str, Any]]:
        """Fetch major forex pair and dollar index quotes.

        Returns:
            List of quote dicts for DXY, EUR/USD, GBP/USD, USD/JPY, USD/CNY.
        """
        return await self._fetch_batch(_FOREX)
