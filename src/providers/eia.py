"""EIA (U.S. Energy Information Administration) data provider.

Fetches energy commodity prices via the EIA v2 REST API.
Requires an EIA_API_KEY; degrades gracefully when absent.
"""

import logging
from typing import Any

from src.config import settings

from .base import BaseProvider

logger = logging.getLogger(__name__)

# EIA v2 endpoint for petroleum spot prices (WTI, Brent)
_PETROLEUM_URL = "https://api.eia.gov/v2/petroleum/pri/spt/data/"

# (series_id, display_name, unit, endpoint_url)
# WTI and Brent use the petroleum spot price endpoint.
# Natural gas and gasoline use complex multi-category endpoints that vary by
# geography; Yahoo Finance already covers those reliably, so only the two
# crude benchmarks are fetched here via EIA.
_ENERGY_SERIES: list[tuple[str, str, str, str]] = [
    ("RWTC", "WTI Crude Oil", "USD/bbl", _PETROLEUM_URL),
    ("RBRTE", "Brent Crude Oil", "USD/bbl", _PETROLEUM_URL),
]


class EIAProvider(BaseProvider):
    """Provider for EIA energy price data.

    Uses the EIA v2 series data endpoint. Returns an empty list when no
    API key is configured or when all series fail.
    """

    BASE_URL = _PETROLEUM_URL
    SOURCE_NAME = "eia"

    def _has_key(self) -> bool:
        """Return True when a non-empty EIA API key is configured."""
        return bool(settings.eia_api_key)

    async def _fetch_series(
        self, series_id: str, name: str, unit: str, endpoint_url: str
    ) -> dict[str, Any] | None:
        """Fetch the two most-recent data points for a single EIA v2 series.

        Uses the EIA v2 facet-based query pattern:
        ``GET /v2/<category>/data/?api_key=...&frequency=weekly&data[]=value
          &facets[series][]={series_id}&sort[0][column]=period
          &sort[0][direction]=desc&length=2``

        Args:
            series_id: EIA series identifier (e.g. "RWTC").
            name: Human-readable commodity name.
            unit: Price unit string (e.g. "USD/bbl").
            endpoint_url: EIA v2 data endpoint URL for this series.

        Returns:
            Normalised energy price dict, or None on failure.
        """
        data = await self._get(
            endpoint_url,
            params={
                "api_key": settings.eia_api_key,
                "frequency": "weekly",
                "data[]": "value",
                "facets[series][]": series_id,
                "sort[0][column]": "period",
                "sort[0][direction]": "desc",
                "length": 2,
            },
        )
        if not isinstance(data, dict):
            return None

        # EIA v2 response shape:
        # {"response": {"data": [{"period": "2024-03-01", "value": 78.5, ...}, ...]}}
        response_block = data.get("response", {})
        series_data: list[Any] = response_block.get("data", [])

        if not series_data:
            logger.warning("[eia] No data returned for series %s", series_id)
            return None

        latest = series_data[0]
        previous = series_data[1] if len(series_data) > 1 else None

        try:
            current_price = (
                float(latest["value"]) if latest.get("value") is not None else None
            )
            prev_price = (
                float(previous["value"])
                if (previous and previous.get("value") is not None)
                else None
            )
        except (KeyError, ValueError, TypeError) as exc:
            logger.warning("[eia] Parse error for %s: %s", series_id, exc)
            return None

        change_pct: float | None = None
        if current_price is not None and prev_price and prev_price != 0:
            change_pct = round((current_price - prev_price) / prev_price * 100, 4)

        return {
            "commodity": name,
            "series_id": series_id,
            "price": current_price,
            "previous_price": prev_price,
            "change_pct": change_pct,
            "unit": unit,
            "date": latest.get("period") if latest else None,
            "source": "eia",
        }

    async def fetch_energy_prices(self) -> list[dict[str, Any]]:
        """Fetch WTI crude and Brent crude prices from EIA v2.

        Natural gas and gasoline are omitted here — Yahoo Finance covers
        those instruments reliably without requiring an API key.

        Returns:
            List of normalised energy price dicts, or an empty list when
            no API key is configured or all fetches fail.
        """
        if not self._has_key():
            logger.warning("[eia] No API key — skipping fetch_energy_prices")
            return []

        results: list[dict[str, Any]] = []
        for series_id, name, unit, endpoint_url in _ENERGY_SERIES:
            record = await self._fetch_series(series_id, name, unit, endpoint_url)
            if record is not None:
                results.append(record)

        return results
