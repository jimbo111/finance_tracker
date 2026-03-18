"""WTO (World Trade Organization) tariff data provider.

Fetches average MFN applied tariff rates for major economies via the
WTO Timeseries API. No API key required.

Note: The WTO API can be slow and occasionally returns non-standard
responses. All failures degrade gracefully to an empty list.
"""

import logging
from datetime import datetime, timezone
from typing import Any

from .base import BaseProvider

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.wto.org/timeseries/v1"

# WTO reporter codes for major economies: US, CN, DE, JP, UK
_REPORTER_CODES = "840,156,276,392,826"

_REPORTER_NAMES: dict[str, str] = {
    "840": "United States",
    "156": "China",
    "276": "Germany",
    "392": "Japan",
    "826": "United Kingdom",
}

# MFN applied tariff indicator
_INDICATOR = "HS_M_0010"


def _build_periods() -> str:
    """Compute the year range dynamically: current year minus 4 through minus 1.

    For example, in 2026 this returns "2022,2023,2024,2025".

    Returns:
        Comma-separated year string suitable for the WTO API ``ps`` parameter.
    """
    current_year = datetime.now(timezone.utc).year
    return ",".join(str(y) for y in range(current_year - 4, current_year))


class WTOProvider(BaseProvider):
    """Provider for WTO average applied tariff rate data.

    Uses the WTO Timeseries v1 /data endpoint with indicator HS_M_0010
    (MFN applied simple average tariff). Returns an empty list on any
    API or parse failure.
    """

    BASE_URL = _BASE_URL
    SOURCE_NAME = "wto"

    async def fetch_tariff_overview(self) -> list[dict[str, Any]]:
        """Fetch average MFN applied tariff rates for major economies.

        Reporters: United States (840), China (156), Germany (276),
        Japan (392), United Kingdom (826).

        Returns:
            List of tariff records — one per (reporter, period) combination —
            or an empty list on failure.
        """
        data = await self._get(
            f"{_BASE_URL}/data",
            params={
                "i": _INDICATOR,
                "r": _REPORTER_CODES,
                "ps": _build_periods(),
                "fmt": "json",
            },
        )

        if not isinstance(data, dict):
            logger.warning("[wto] Unexpected response type; returning empty list")
            return []

        try:
            return self._parse_response(data)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[wto] Parse error: %s", exc)
            return []

    def _parse_response(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract normalised tariff records from the WTO JSON response.

        The WTO API wraps observations under a ``Dataset`` key as a list
        of objects with ``ReporterCode``, ``Period``, and ``Value`` fields.

        Args:
            data: Parsed JSON body from the WTO /data endpoint.

        Returns:
            List of normalised tariff dicts.
        """
        # The WTO response shape varies; try two known shapes.
        dataset: list[dict[str, Any]] = (
            data.get("Dataset")
            or data.get("data")
            or []
        )

        if not dataset:
            logger.warning("[wto] No dataset found in response keys: %s", list(data.keys()))
            return []

        results: list[dict[str, Any]] = []
        for item in dataset:
            reporter_code = str(item.get("ReporterCode") or item.get("reporter_code", ""))
            if not reporter_code:
                # Skip rows with no reporter — they cannot be attributed to an economy.
                continue

            period = str(item.get("Period") or item.get("period", ""))
            raw_value = item.get("Value") or item.get("value")

            try:
                value = float(raw_value) if raw_value is not None else None
            except (ValueError, TypeError):
                value = None

            results.append(
                {
                    "reporter": _REPORTER_NAMES.get(reporter_code, reporter_code),
                    "reporter_code": reporter_code,
                    "indicator": _INDICATOR,
                    "value": value,
                    "period": period,
                    "source": "wto",
                }
            )

        return results
