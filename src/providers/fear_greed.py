"""Fear & Greed Index provider.

Fetches the CNN/alternative.me Fear & Greed Index — a 0-100 composite
sentiment gauge for crypto and equity markets. No API key required.
"""

import logging
from typing import Any

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.alternative.me/fng/"


class FearGreedProvider(BaseProvider):
    """Provider for the alternative.me Fear & Greed Index.

    Returns the current value plus up to 30 days of history.
    """

    BASE_URL = _BASE_URL
    SOURCE_NAME = "alternative.me"

    async def fetch_fear_greed(self) -> dict[str, Any] | None:
        """Fetch the current Fear & Greed Index and 30-day history.

        Returns:
            Dict with keys:
                - ``value`` (int 0-100): today's reading.
                - ``classification`` (str): e.g. "Extreme Fear", "Greed".
                - ``historical`` (list[dict]): last 30 days of readings,
                  each with ``value``, ``classification``, and ``timestamp``.
                - ``source`` (str): "alternative.me".
            Returns None on failure.
        """
        data = await self._get(_BASE_URL, params={"limit": 30, "format": "json"})
        if not isinstance(data, dict):
            return None

        data_list: list[dict[str, Any]] = data.get("data", [])
        if not data_list:
            logger.warning("[alternative.me] Empty data list in Fear & Greed response")
            return None

        latest = data_list[0]

        try:
            current_value: int | None = int(latest["value"])
        except (KeyError, ValueError, TypeError):
            current_value = None

        historical: list[dict[str, Any]] = []
        # Skip index 0 — it duplicates the `latest` entry already returned above.
        for entry in data_list[1:]:
            try:
                historical.append(
                    {
                        "value": int(entry["value"]),
                        "classification": entry.get("value_classification"),
                        "timestamp": entry.get("timestamp"),
                    }
                )
            except (KeyError, ValueError, TypeError):
                continue

        return {
            "value": current_value,
            "classification": latest.get("value_classification"),
            "historical": historical,
            "source": "alternative.me",
        }
