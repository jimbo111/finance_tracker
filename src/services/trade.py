"""Trade, energy, and prediction-market data service.

Aggregates EIA energy prices, WTO tariff data, and Polymarket prediction
markets. Persists results to ``energy_prices``, ``trade_metrics``, and
``prediction_markets`` tables.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select

logger = logging.getLogger(__name__)


class TradeService:
    """Service layer for trade, energy, and prediction-market data.

    Coordinates concurrent fetches from EIA, WTO, and Polymarket.  EIA
    is skipped when its API key is not configured.  Each public method is
    self-contained — callers manage no provider or session state.
    """

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def snapshot_trade(self) -> dict[str, Any]:
        """Fetch trade and energy data concurrently, persist to DB.

        Fetches in parallel:
        - EIA: energy commodity prices (skipped when API key is absent)
        - WTO: tariff overview metrics
        - Polymarket: finance/economy prediction markets

        Returns:
            Dict with keys ``energy``, ``tariffs``, ``prediction_markets``,
            and ``fetched_at`` (ISO-8601 UTC).
        """
        from src.config import settings

        include_eia = bool(settings.eia_api_key)

        tasks: list[Any] = [
            self._fetch_wto_tariffs(),
            self._fetch_polymarket(),
        ]
        if include_eia:
            tasks.insert(0, self._fetch_eia_energy())

        results = await asyncio.gather(*tasks, return_exceptions=True)

        def _safe(val: Any, fallback: Any) -> Any:
            return fallback if isinstance(val, Exception) else (val or fallback)

        if include_eia:
            energy: list[dict[str, Any]] = _safe(results[0], [])
            tariffs: list[dict[str, Any]] = _safe(results[1], [])
            markets: list[dict[str, Any]] = _safe(results[2], [])
            if isinstance(results[0], Exception):
                logger.warning("[trade] EIA fetch failed: %s", results[0])
        else:
            energy = []
            tariffs = _safe(results[0], [])
            markets = _safe(results[1], [])

        if isinstance(results[-2 if include_eia else 0], Exception):
            logger.warning("[trade] WTO fetch failed")
        if isinstance(results[-1], Exception):
            logger.warning("[trade] Polymarket fetch failed")

        await asyncio.gather(
            self._persist_energy(energy),
            self._persist_tariffs(tariffs),
            self._persist_prediction_markets(markets),
            return_exceptions=True,
        )

        fetched_at = datetime.now(timezone.utc).isoformat()

        return {
            "energy": energy,
            "tariffs": tariffs,
            "prediction_markets": markets,
            "fetched_at": fetched_at,
        }

    async def get_latest_trade(self) -> dict[str, Any]:
        """Return the most recent trade data from the DB without new fetches.

        Returns:
            Dict with ``energy``, ``tariffs``, ``prediction_markets``, and
            ``fetched_at``.
        """
        from src.db.engine import get_session
        from src.db.models import EnergyPrice, PredictionMarket, TradeMetric

        async with get_session() as session:
            energy_result = await session.execute(
                select(EnergyPrice).order_by(desc(EnergyPrice.captured_at)).limit(20)
            )
            tariff_result = await session.execute(
                select(TradeMetric).order_by(desc(TradeMetric.captured_at)).limit(50)
            )
            market_result = await session.execute(
                select(PredictionMarket)
                .order_by(desc(PredictionMarket.captured_at))
                .limit(50)
            )

            energy_rows: list[EnergyPrice] = list(energy_result.scalars().all())
            tariff_rows: list[TradeMetric] = list(tariff_result.scalars().all())
            market_rows: list[PredictionMarket] = list(market_result.scalars().all())

        # Deduplicate energy by commodity
        seen_energy: set[str] = set()
        energy: list[dict[str, Any]] = []
        for row in energy_rows:
            if row.commodity not in seen_energy:
                seen_energy.add(row.commodity)
                energy.append(self._energy_row_to_dict(row))

        # Deduplicate tariffs by (metric_type, reporter, partner)
        seen_tariff: set[tuple] = set()
        tariffs: list[dict[str, Any]] = []
        for row in tariff_rows:
            key = (row.metric_type, row.reporter, row.partner)
            if key not in seen_tariff:
                seen_tariff.add(key)
                tariffs.append(self._tariff_row_to_dict(row))

        # Deduplicate markets by market_id
        seen_market: set[str] = set()
        markets: list[dict[str, Any]] = []
        for row in market_rows:
            if row.market_id not in seen_market:
                seen_market.add(row.market_id)
                markets.append(self._market_row_to_dict(row))

        all_rows = energy_rows + tariff_rows + market_rows
        latest_ts = (
            max(r.captured_at for r in all_rows).isoformat() if all_rows else None
        )

        return {
            "energy": energy,
            "tariffs": tariffs,
            "prediction_markets": markets,
            "fetched_at": latest_ts,
        }

    # ------------------------------------------------------------------
    # Private helpers — provider delegation
    # ------------------------------------------------------------------

    async def _fetch_eia_energy(self) -> list[dict[str, Any]]:
        """Fetch energy prices from EIAProvider."""
        try:
            from src.providers.eia import EIAProvider

            return await EIAProvider().fetch_energy_prices() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[trade] EIA provider error: %s", exc)
            return []

    async def _fetch_wto_tariffs(self) -> list[dict[str, Any]]:
        """Fetch tariff overview from WTOProvider."""
        try:
            from src.providers.wto import WTOProvider

            return await WTOProvider().fetch_tariff_overview() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[trade] WTO provider error: %s", exc)
            return []

    async def _fetch_polymarket(self) -> list[dict[str, Any]]:
        """Fetch finance/economy prediction markets from PolymarketProvider."""
        try:
            from src.providers.polymarket import PolymarketProvider

            return await PolymarketProvider().fetch_finance_markets() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[trade] Polymarket provider error: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Private helpers — persistence
    # ------------------------------------------------------------------

    async def _persist_energy(self, items: list[dict[str, Any]]) -> None:
        """Persist energy price snapshots.

        Args:
            items: Normalised energy price dicts from EIAProvider.
        """
        if not items:
            return

        from src.db.engine import get_session
        from src.db.models import EnergyPrice

        rows: list[EnergyPrice] = []
        for item in items:
            if not item.get("commodity") or item.get("price") is None:
                continue
            rows.append(
                EnergyPrice(
                    commodity=item["commodity"],
                    price=float(item["price"]),
                    change_pct=float(item.get("change_pct", 0.0)),
                    unit=item.get("unit", "usd_per_barrel"),
                    source=item.get("source", "eia"),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[trade] DB persist energy failed: %s", exc)

    async def _persist_tariffs(self, items: list[dict[str, Any]]) -> None:
        """Persist WTO trade metric rows.

        Args:
            items: Normalised tariff/trade dicts from WTOProvider.
        """
        if not items:
            return

        from src.db.engine import get_session
        from src.db.models import TradeMetric

        rows: list[TradeMetric] = []
        for item in items:
            metric_type = item.get("metric_type") or item.get("indicator", "tariff_rate")
            if not metric_type or item.get("value") is None:
                continue
            rows.append(
                TradeMetric(
                    metric_type=metric_type,
                    reporter=item.get("reporter", "WLD"),
                    partner=item.get("partner"),
                    value=float(item["value"]),
                    period=item.get("period", str(datetime.now(timezone.utc).year)),
                    source=item.get("source", "wto"),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[trade] DB persist tariffs failed: %s", exc)

    async def _persist_prediction_markets(self, items: list[dict[str, Any]]) -> None:
        """Persist Polymarket prediction market snapshots.

        Args:
            items: Normalised market dicts from PolymarketProvider.
        """
        if not items:
            return

        from src.db.engine import get_session
        from src.db.models import PredictionMarket

        rows: list[PredictionMarket] = []
        for item in items:
            market_id = item.get("market_id") or item.get("id")
            if not market_id or item.get("probability") is None:
                continue
            raw_volume = item.get("volume") if item.get("volume") is not None else item.get("volume_24h")
            rows.append(
                PredictionMarket(
                    market_id=str(market_id),
                    question=item.get("question", ""),
                    probability=float(item["probability"]),
                    category=item.get("category", "finance"),
                    volume=float(raw_volume) if raw_volume is not None else None,
                    source=item.get("source", "polymarket"),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[trade] DB persist markets failed: %s", exc)

    # ------------------------------------------------------------------
    # Private helpers — serialisation
    # ------------------------------------------------------------------

    @staticmethod
    def _energy_row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "commodity": row.commodity,
            "price": row.price,
            "change_pct": row.change_pct,
            "unit": row.unit,
            "source": row.source,
            "captured_at": row.captured_at.isoformat(),
        }

    @staticmethod
    def _tariff_row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "metric_type": row.metric_type,
            "reporter": row.reporter,
            "partner": row.partner,
            "value": row.value,
            "period": row.period,
            "source": row.source,
            "captured_at": row.captured_at.isoformat(),
        }

    @staticmethod
    def _market_row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "market_id": row.market_id,
            "question": row.question,
            "probability": row.probability,
            "category": row.category,
            "volume": row.volume,
            "source": row.source,
            "captured_at": row.captured_at.isoformat(),
        }
