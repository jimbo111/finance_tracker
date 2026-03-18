"""BIS (Bank for International Settlements) data provider.

Fetches central bank policy rates via the BIS SDMX REST API (CSV format).
No API key required. Degrades gracefully — returns an empty list on any
parse or network failure.
"""

import csv
import io
import logging
from typing import Any

from .base import BaseProvider

logger = logging.getLogger(__name__)

_CSV_URL = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0"

# Map ISO-3166 alpha-2/numeric codes that appear in BIS data to display names
_COUNTRY_NAMES: dict[str, str] = {
    "US": "United States",
    "XM": "Euro Area",
    "JP": "Japan",
    "GB": "United Kingdom",
    "CH": "Switzerland",
    "CN": "China",
    "IN": "India",
    "AU": "Australia",
    "CA": "Canada",
    "KR": "South Korea",
    "BR": "Brazil",
}

_BANK_NAMES: dict[str, str] = {
    "US": "Federal Reserve",
    "XM": "European Central Bank",
    "JP": "Bank of Japan",
    "GB": "Bank of England",
    "CH": "Swiss National Bank",
    "CN": "People's Bank of China",
    "IN": "Reserve Bank of India",
    "AU": "Reserve Bank of Australia",
    "CA": "Bank of Canada",
    "KR": "Bank of Korea",
    "BR": "Banco Central do Brasil",
}

# REF_AREA values that represent the target central banks
_TARGET_AREAS = set(_COUNTRY_NAMES.keys())


class BISProvider(BaseProvider):
    """Provider for BIS central bank policy rate data.

    Uses the BIS SDMX v2 CSV endpoint. The response is a wide CSV where
    each row holds a time series; we take the most-recent non-empty
    observation per reference area.
    """

    BASE_URL = _CSV_URL
    SOURCE_NAME = "bis"

    async def fetch_policy_rates(self) -> list[dict[str, Any]]:
        """Fetch central bank policy rates for major economies.

        Targets the US, Euro Area, Japan, UK, Switzerland, China, India,
        Australia, Canada, South Korea, and Brazil.

        Returns:
            List of policy-rate dicts, or an empty list on failure.
        """
        text = await self._get_text(_CSV_URL, params={"format": "csv"})
        if text is None:
            return []

        try:
            return self._parse_csv(text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[bis] CSV parse error: %s", exc)
            return []

    def _parse_csv(self, raw: str) -> list[dict[str, Any]]:
        """Parse BIS SDMX long-format CSV into normalised policy-rate records.

        Each row is a single observation with TIME_PERIOD and OBS_VALUE columns.
        We collect all observations per REF_AREA, sort by TIME_PERIOD descending,
        and take the two most recent to get current and previous rate.

        Args:
            raw: Raw CSV text from the BIS endpoint.

        Returns:
            Deduplicated list of policy-rate dicts, one per country.
        """
        reader = csv.DictReader(io.StringIO(raw))

        # Collect observations per country: {ref_area: [(time_period, value), ...]}
        area_obs: dict[str, list[tuple[str, float]]] = {}

        for row in reader:
            ref_area = row.get("REF_AREA", "").strip()
            if ref_area not in _TARGET_AREAS:
                continue

            time_period = row.get("TIME_PERIOD", "").strip()
            obs_value = row.get("OBS_VALUE", "").strip()
            if not time_period or not obs_value:
                continue

            try:
                value = float(obs_value)
            except ValueError:
                continue

            area_obs.setdefault(ref_area, []).append((time_period, value))

        results: list[dict[str, Any]] = []
        for ref_area, observations in area_obs.items():
            # Sort by time period descending to get most recent first
            observations.sort(key=lambda x: x[0], reverse=True)

            latest_date, latest_rate = observations[0]
            previous_rate = observations[1][1] if len(observations) > 1 else None

            results.append(
                {
                    "country": _COUNTRY_NAMES.get(ref_area, ref_area),
                    "country_code": ref_area,
                    "bank_name": _BANK_NAMES.get(ref_area, ""),
                    "rate": latest_rate,
                    "previous_rate": previous_rate,
                    "effective_date": latest_date,
                    "source": "bis",
                }
            )

        return results
