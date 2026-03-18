"""CoinGecko data provider.

Fetches cryptocurrency market data, global metrics, and stablecoin peg
health from the CoinGecko public API. No API key required.
"""

import logging
from typing import Any

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.coingecko.com/api/v3"

_STABLECOIN_IDS = "tether,usd-coin,dai"

_STABLECOIN_SYMBOLS: dict[str, str] = {
    "tether": "USDT",
    "usd-coin": "USDC",
    "dai": "DAI",
}


def _normalise_coin(raw: dict[str, Any]) -> dict[str, Any]:
    """Map a CoinGecko /coins/markets item to the standard schema.

    Args:
        raw: Single item from the /coins/markets response array.

    Returns:
        Normalised coin dict.
    """
    return {
        "symbol": raw.get("symbol", "").upper(),
        "name": raw.get("name"),
        "price": raw.get("current_price"),
        "change_pct": raw.get("price_change_percentage_24h"),
        "market_cap": raw.get("market_cap"),
        "volume": raw.get("total_volume"),
        "source": "coingecko",
    }


class CoinGeckoProvider(BaseProvider):
    """Provider that wraps the CoinGecko public REST API.

    All methods return None or empty list on failure — callers require no
    special guard logic.
    """

    BASE_URL = _BASE_URL
    SOURCE_NAME = "coingecko"

    async def fetch_top_crypto(self) -> list[dict[str, Any]]:
        """Fetch the top 10 cryptocurrencies by market cap.

        Returns:
            List of normalised coin dicts ordered by market cap descending,
            or an empty list on failure.
        """
        data = await self._get(
            f"{_BASE_URL}/coins/markets",
            params={
                "vs_currency": "usd",
                "order": "market_cap_desc",
                "per_page": 10,
                "page": 1,
                "sparkline": "false",
            },
        )
        if not isinstance(data, list):
            return []
        return [_normalise_coin(item) for item in data]

    async def fetch_global_crypto(self) -> dict[str, Any] | None:
        """Fetch global crypto market metrics.

        Returns:
            Dict with total_market_cap_usd, total_volume_24h_usd, and
            btc_dominance_pct, or None on failure.
        """
        data = await self._get(f"{_BASE_URL}/global")
        if not isinstance(data, dict):
            return None

        inner: dict[str, Any] = data.get("data", {})
        total_mcap: dict[str, Any] = inner.get("total_market_cap", {})
        total_vol: dict[str, Any] = inner.get("total_volume", {})
        dominance: dict[str, Any] = inner.get("market_cap_percentage", {})

        return {
            "total_market_cap_usd": total_mcap.get("usd"),
            "total_volume_24h_usd": total_vol.get("usd"),
            "btc_dominance_pct": dominance.get("btc"),
            "active_cryptocurrencies": inner.get("active_cryptocurrencies"),
            "source": "coingecko",
        }

    async def fetch_stablecoins(self) -> list[dict[str, Any]]:
        """Fetch USDT, USDC, and DAI with peg-deviation from $1.00.

        Returns:
            List of normalised coin dicts extended with a ``peg_deviation``
            field (price − 1.00), or an empty list on failure.
        """
        data = await self._get(
            f"{_BASE_URL}/coins/markets",
            params={
                "vs_currency": "usd",
                "ids": _STABLECOIN_IDS,
                "order": "market_cap_desc",
                "per_page": 10,
                "page": 1,
                "sparkline": "false",
            },
        )
        if not isinstance(data, list):
            return []

        results: list[dict[str, Any]] = []
        for item in data:
            coin = _normalise_coin(item)
            price = coin.get("price")
            coin["peg_deviation"] = round(price - 1.0, 6) if price is not None else None
            # Override symbol with the canonical ticker where known
            coin_id: str = item.get("id", "")
            if coin_id in _STABLECOIN_SYMBOLS:
                coin["symbol"] = _STABLECOIN_SYMBOLS[coin_id]
            results.append(coin)

        return results
