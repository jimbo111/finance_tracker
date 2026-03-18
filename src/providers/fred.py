"""FRED (Federal Reserve Economic Data) provider.

Fetches macroeconomic time series from the St. Louis Fed FRED API.
Requires a FRED_API_KEY; degrades gracefully when absent.
"""

import logging
from typing import Any

from src.config import settings

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

# Ordered list of (series_id, display_name, category, unit)
_KEY_INDICATORS: list[tuple[str, str, str, str]] = [
    ("DGS10", "10-Year Treasury Yield", "rates", "%"),
    ("DGS2", "2-Year Treasury Yield", "rates", "%"),
    ("T10Y2Y", "10Y-2Y Yield Spread", "rates", "%"),
    ("FEDFUNDS", "Fed Funds Rate", "rates", "%"),
    ("UNRATE", "Unemployment Rate", "labor", "%"),
    ("CPIAUCSL", "CPI (Inflation)", "inflation", "index"),
    ("GDP", "GDP", "output", "billions USD"),
    ("M2SL", "M2 Money Supply", "money", "billions USD"),
    ("VIXCLS", "VIX (CBOE)", "volatility", "index"),
    ("WALCL", "Fed Balance Sheet", "money", "millions USD"),
]


class FREDProvider(BaseProvider):
    """Provider that wraps the St. Louis Fed FRED observations endpoint.

    Returns None / empty list when no API key is configured or when
    upstream calls fail.
    """

    BASE_URL = _BASE_URL
    SOURCE_NAME = "fred"

    def _has_key(self) -> bool:
        """Return True when a non-empty FRED API key is configured."""
        return bool(settings.fred_api_key)

    def _base_params(self, series_id: str) -> dict[str, Any]:
        """Build the common query params for an observations request.

        Args:
            series_id: FRED series identifier (e.g. "DGS10").

        Returns:
            Params dict ready for _get().
        """
        return {
            "series_id": series_id,
            "api_key": settings.fred_api_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 2,
        }

    def _parse_observation(self, raw: dict[str, Any]) -> float | None:
        """Extract a numeric value from a FRED observation object.

        FRED uses "." as a sentinel for missing data.

        Args:
            raw: Single observation dict from the FRED response.

        Returns:
            Float value, or None for missing/non-numeric entries.
        """
        val = raw.get("value", ".")
        if val == ".":
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    async def fetch_series(self, series_id: str) -> dict[str, Any] | None:
        """Fetch the two most recent observations for a single FRED series.

        Args:
            series_id: FRED series identifier.

        Returns:
            Dict with keys ``series_id``, ``value``, ``previous_value``,
            ``date``, and ``source``, or None on failure.
        """
        if not self._has_key():
            logger.warning("[fred] No API key — skipping fetch_series(%s)", series_id)
            return None

        data = await self._get(_BASE_URL, params=self._base_params(series_id))
        if not isinstance(data, dict):
            return None

        observations: list[dict[str, Any]] = data.get("observations", [])
        if not observations:
            logger.warning("[fred] No observations returned for series %s", series_id)
            return None

        latest = observations[0]
        previous = observations[1] if len(observations) > 1 else {}

        return {
            "series_id": series_id,
            "value": self._parse_observation(latest),
            "previous_value": self._parse_observation(previous) if previous else None,
            "date": latest.get("date"),
            "source": "fred",
        }

    async def fetch_key_indicators(self) -> list[dict[str, Any]]:
        """Batch-fetch all configured macroeconomic key indicators.

        Fetches DGS10, DGS2, T10Y2Y, FEDFUNDS, UNRATE, CPIAUCSL, GDP,
        M2SL, VIXCLS, and WALCL. Individual failures are skipped.

        Returns:
            List of indicator dicts (possibly shorter than 10 on partial
            failure), or an empty list when no API key is configured.
        """
        if not self._has_key():
            logger.warning("[fred] No API key — skipping fetch_key_indicators")
            return []

        results: list[dict[str, Any]] = []

        for series_id, name, category, unit in _KEY_INDICATORS:
            raw = await self.fetch_series(series_id)
            if raw is None:
                continue
            results.append(
                {
                    "indicator_id": series_id,
                    "name": name,
                    "value": raw["value"],
                    "previous_value": raw["previous_value"],
                    "date": raw["date"],
                    "category": category,
                    "unit": unit,
                    "source": "fred",
                }
            )

        return results
