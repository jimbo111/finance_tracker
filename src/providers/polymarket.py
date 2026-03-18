"""Polymarket / Gamma API data provider.

Fetches active prediction markets from the Polymarket Gamma API.
No API key required.
"""

import logging
from typing import Any

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://gamma-api.polymarket.com"

# Tags considered "finance / economy" for filtering
_FINANCE_TAGS = frozenset(
    {
        "finance",
        "economy",
        "economics",
        "trade",
        "fed",
        "federal reserve",
        "inflation",
        "interest rates",
        "stocks",
        "markets",
        "crypto",
        "gdp",
        "recession",
        "tariff",
        "tariffs",
    }
)


def _normalise_market(raw: dict[str, Any]) -> dict[str, Any]:
    """Map a Gamma API event object to the standard market schema.

    Args:
        raw: Single event dict from the Gamma API response.

    Returns:
        Normalised prediction-market dict.
    """
    # Gamma events may embed market outcomes; extract best probability
    markets: list[dict[str, Any]] = raw.get("markets", [])
    probability: float | None = None
    if markets:
        # Use first market's last price as probability proxy
        last_trade = markets[0].get("lastTradePrice")
        if last_trade is not None:
            try:
                probability = float(last_trade)
            except (ValueError, TypeError):
                probability = None

    # Tags may arrive as dicts with a "label" key or as plain strings.
    raw_tags: list[Any] = raw.get("tags", [])
    tags: list[str] = []
    for t in raw_tags:
        try:
            label = t.get("label", "") if isinstance(t, dict) else str(t)
            tags.append(label.lower())
        except Exception:  # noqa: BLE001
            continue

    raw_volume = raw.get("volume24hr")
    volume_24h: float | None = None
    if raw_volume is not None:
        try:
            volume_24h = float(raw_volume)
        except (ValueError, TypeError):
            volume_24h = None

    return {
        "market_id": raw.get("id"),
        "question": raw.get("title"),
        "probability": probability,
        "category": tags[0] if tags else None,
        "tags": tags,
        "volume_24h": volume_24h,
        "end_date": raw.get("endDate"),
        "source": "polymarket",
    }


def _is_finance_market(raw: dict[str, Any]) -> bool:
    """Return True when the event has at least one finance/economy tag.

    Args:
        raw: Single event dict from the Gamma API.

    Returns:
        True if any tag matches the finance keyword set.
    """
    raw_tags: list[Any] = raw.get("tags", [])
    tags: list[str] = []
    for t in raw_tags:
        try:
            label = t.get("label", "") if isinstance(t, dict) else str(t)
            tags.append(label.lower())
        except Exception:  # noqa: BLE001
            continue
    return bool(_FINANCE_TAGS.intersection(tags))


class PolymarketProvider(BaseProvider):
    """Provider for Polymarket prediction market data via the Gamma API."""

    BASE_URL = _BASE_URL
    SOURCE_NAME = "polymarket"

    async def fetch_top_markets(self, limit: int = 20) -> list[dict[str, Any]]:
        """Fetch the highest-volume active prediction markets.

        Args:
            limit: Maximum number of markets to return. Defaults to 20.

        Returns:
            List of normalised market dicts, or empty list on failure.
        """
        data = await self._get(
            f"{_BASE_URL}/events",
            params={
                "active": "true",
                "closed": "false",
                "limit": limit,
                "order": "volume24hr",
                "ascending": "false",
            },
        )
        if not isinstance(data, list):
            return []
        return [_normalise_market(item) for item in data]

    async def fetch_finance_markets(self) -> list[dict[str, Any]]:
        """Fetch active prediction markets tagged with finance/economy keywords.

        Fetches the top 100 markets by 24 h volume, then filters for any
        event whose tags overlap with the finance keyword set.

        Returns:
            List of normalised finance-related market dicts, or empty list.
        """
        data = await self._get(
            f"{_BASE_URL}/events",
            params={
                "active": "true",
                "closed": "false",
                "limit": 100,
                "order": "volume24hr",
                "ascending": "false",
            },
        )
        if not isinstance(data, list):
            return []

        return [_normalise_market(item) for item in data if _is_finance_market(item)]
