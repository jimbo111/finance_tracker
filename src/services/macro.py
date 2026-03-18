"""Macro-economic data service.

Aggregates FRED time-series indicators and BIS central bank policy rates,
persists them to the database, and computes derived signals such as the
yield curve status.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select

logger = logging.getLogger(__name__)

# FRED series IDs that map to yield curve legs used for spread computation
_YIELD_10Y_ID = "DGS10"
_YIELD_2Y_ID = "DGS2"

# Yield-curve classification thresholds (spread = 10Y − 2Y, in percentage points)
_CURVE_NORMAL_THRESHOLD = 0.5  # spread > 0.5  → normal
_CURVE_INVERTED_THRESHOLD = -0.25  # spread < -0.25 → inverted


class MacroService:
    """Service layer for macro-economic indicator aggregation and persistence.

    Fetches FRED key indicators and BIS policy rates concurrently, persists
    results to ``macro_indicators`` and ``central_bank_rates`` tables, and
    exposes a derived yield-curve computation.
    """

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def snapshot_macro(self) -> dict[str, Any]:
        """Fetch all macro indicators, persist to DB, and return a summary.

        Fetches in parallel:
        - FRED: key indicators (yields, Fed Funds, CPI, GDP, unemployment …)
        - BIS: central bank policy rates for major economies

        Returns:
            Dict with keys ``indicators``, ``central_bank_rates``,
            ``yield_curve`` (spread + status), and ``fetched_at``
            (ISO-8601 UTC).
        """
        indicators_raw, cb_rates_raw = await asyncio.gather(
            self._fetch_fred_indicators(),
            self._fetch_bis_rates(),
            return_exceptions=True,
        )

        indicators: list[dict[str, Any]] = (
            [] if isinstance(indicators_raw, Exception) else (indicators_raw or [])
        )
        cb_rates: list[dict[str, Any]] = (
            [] if isinstance(cb_rates_raw, Exception) else (cb_rates_raw or [])
        )

        if isinstance(indicators_raw, Exception):
            logger.warning("[macro] FRED fetch failed: %s", indicators_raw)
        if isinstance(cb_rates_raw, Exception):
            logger.warning("[macro] BIS fetch failed: %s", cb_rates_raw)

        await asyncio.gather(
            self._persist_indicators(indicators),
            self._persist_cb_rates(cb_rates),
            return_exceptions=True,
        )

        yield_curve = self.compute_yield_curve_status(indicators)
        fetched_at = datetime.now(timezone.utc).isoformat()

        return {
            "indicators": indicators,
            "central_bank_rates": cb_rates,
            "yield_curve": yield_curve,
            "fetched_at": fetched_at,
        }

    async def get_latest_macro(self) -> dict[str, Any]:
        """Return the most recent macro data from the DB without new fetches.

        Returns:
            Dict with ``indicators``, ``central_bank_rates``, ``yield_curve``,
            and ``fetched_at``, all sourced from stored rows.
        """
        from src.db.engine import get_session
        from src.db.models import CentralBankRate, MacroIndicator

        async with get_session() as session:
            ind_result = await session.execute(
                select(MacroIndicator)
                .order_by(desc(MacroIndicator.captured_at))
                .limit(200)
            )
            cb_result = await session.execute(
                select(CentralBankRate)
                .order_by(desc(CentralBankRate.captured_at))
                .limit(100)
            )
            ind_rows: list[MacroIndicator] = list(ind_result.scalars().all())
            cb_rows: list[CentralBankRate] = list(cb_result.scalars().all())

        # Deduplicate: keep newest row per indicator_id / country
        seen_ind: set[str] = set()
        indicators: list[dict[str, Any]] = []
        for row in ind_rows:
            if row.indicator_id not in seen_ind:
                seen_ind.add(row.indicator_id)
                indicators.append(self._indicator_to_dict(row))

        seen_cb: set[str] = set()
        cb_rates: list[dict[str, Any]] = []
        for row in cb_rows:
            if row.country not in seen_cb:
                seen_cb.add(row.country)
                cb_rates.append(self._cb_rate_to_dict(row))

        yield_curve = self.compute_yield_curve_status(indicators)
        latest_ts = ind_rows[0].captured_at.isoformat() if ind_rows else None

        return {
            "indicators": indicators,
            "central_bank_rates": cb_rates,
            "yield_curve": yield_curve,
            "fetched_at": latest_ts,
        }

    def compute_yield_curve_status(self, indicators: list[dict[str, Any]]) -> dict[str, Any]:
        """Derive yield-curve shape from the 10Y − 2Y Treasury spread.

        Classification rules:
        - spread > 0.5 pp  → ``"normal"``  (healthy term premium)
        - −0.25 ≤ spread ≤ 0.5 → ``"flat"``  (transition / warning)
        - spread < −0.25 pp → ``"inverted"`` (recession signal)

        When either yield leg is unavailable, status is ``"unknown"``.

        Args:
            indicators: List of indicator dicts, each containing at least
                ``indicator_id`` and ``value`` keys.

        Returns:
            Dict with keys ``spread`` (float or None) and ``status`` (str).
        """
        value_by_id: dict[str, float] = {
            item["indicator_id"]: item["value"]
            for item in indicators
            if "indicator_id" in item and "value" in item and item["value"] is not None
        }

        yield_10y = value_by_id.get(_YIELD_10Y_ID)
        yield_2y = value_by_id.get(_YIELD_2Y_ID)

        if yield_10y is None or yield_2y is None:
            return {"spread": None, "status": "unknown"}

        spread = round(yield_10y - yield_2y, 4)

        if spread > _CURVE_NORMAL_THRESHOLD:
            status = "normal"
        elif spread < _CURVE_INVERTED_THRESHOLD:
            status = "inverted"
        else:
            status = "flat"

        return {"spread": spread, "status": status}

    # ------------------------------------------------------------------
    # Private helpers — provider delegation
    # ------------------------------------------------------------------

    async def _fetch_fred_indicators(self) -> list[dict[str, Any]]:
        """Delegate to FREDProvider.fetch_key_indicators()."""
        try:
            from src.providers.fred import FREDProvider

            return await FREDProvider().fetch_key_indicators() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[macro] FRED provider error: %s", exc)
            return []

    async def _fetch_bis_rates(self) -> list[dict[str, Any]]:
        """Delegate to BISProvider.fetch_policy_rates()."""
        try:
            from src.providers.bis import BISProvider

            return await BISProvider().fetch_policy_rates() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[macro] BIS provider error: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Private helpers — persistence
    # ------------------------------------------------------------------

    async def _persist_indicators(self, indicators: list[dict[str, Any]]) -> None:
        """Persist a batch of macro indicators to the DB.

        Skips rows missing ``indicator_id`` or ``value``. Logs on failure
        without raising.

        Args:
            indicators: Normalised dicts from FREDProvider.
        """
        if not indicators:
            return

        from src.db.engine import get_session
        from src.db.models import MacroIndicator

        rows: list[MacroIndicator] = []
        for item in indicators:
            if not item.get("indicator_id") or item.get("value") is None:
                continue
            rows.append(
                MacroIndicator(
                    indicator_id=item["indicator_id"],
                    name=item.get("name", item["indicator_id"]),
                    category=item.get("category", "rates"),
                    value=float(item["value"]),
                    previous_value=(
                        float(item["previous_value"])
                        if item.get("previous_value") is not None
                        else None
                    ),
                    unit=item.get("unit", "percent"),
                    source=item.get("source", "fred"),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[macro] DB persist indicators failed: %s", exc)

    async def _persist_cb_rates(self, rates: list[dict[str, Any]]) -> None:
        """Persist central bank policy rates to the DB.

        Skips rows missing ``country`` or ``rate``. Logs on failure without
        raising.

        Args:
            rates: Normalised dicts from BISProvider.
        """
        if not rates:
            return

        from datetime import date

        from src.db.engine import get_session
        from src.db.models import CentralBankRate

        rows: list[CentralBankRate] = []
        for item in rates:
            if not item.get("country") or item.get("rate") is None:
                continue

            # Prefer country_code for consistency when the provider supplies it;
            # fall back to the full country name (column is wide enough for both).
            country = item.get("country_code") or item["country"]

            effective_date: date | None = None
            if raw_date := item.get("effective_date"):
                try:
                    effective_date = (
                        raw_date
                        if isinstance(raw_date, date)
                        else date.fromisoformat(str(raw_date))
                    )
                except (ValueError, TypeError):
                    pass

            rows.append(
                CentralBankRate(
                    country=country,
                    bank_name=item.get("bank_name", item["country"]),
                    rate=float(item["rate"]),
                    previous_rate=(
                        float(item["previous_rate"])
                        if item.get("previous_rate") is not None
                        else None
                    ),
                    effective_date=effective_date,
                    source=item.get("source", "bis"),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[macro] DB persist cb_rates failed: %s", exc)

    # ------------------------------------------------------------------
    # Private helpers — serialisation
    # ------------------------------------------------------------------

    @staticmethod
    def _indicator_to_dict(row: Any) -> dict[str, Any]:
        return {
            "indicator_id": row.indicator_id,
            "name": row.name,
            "category": row.category,
            "value": row.value,
            "previous_value": row.previous_value,
            "unit": row.unit,
            "source": row.source,
            "captured_at": row.captured_at.isoformat(),
        }

    @staticmethod
    def _cb_rate_to_dict(row: Any) -> dict[str, Any]:
        return {
            "country": row.country,
            "bank_name": row.bank_name,
            "rate": row.rate,
            "previous_rate": row.previous_rate,
            "effective_date": row.effective_date.isoformat() if row.effective_date else None,
            "source": row.source,
            "captured_at": row.captured_at.isoformat(),
        }
