"""Market data service.

Aggregates equity indices, commodities, forex, crypto, and sector
performance from Yahoo Finance, Finnhub, and CoinGecko. Persists every
data point as a :class:`~src.db.models.MarketSnapshot` row and returns a
structured summary dict.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select

logger = logging.getLogger(__name__)


class MarketService:
    """Service layer for market data aggregation and persistence.

    Coordinates concurrent fetches across Yahoo Finance, Finnhub, and
    CoinGecko. Each public method is self-contained — callers do not need
    to manage provider instances or database sessions.
    """

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def snapshot_markets(self) -> dict[str, Any]:
        """Fetch all market data concurrently, persist to DB, return summary.

        Fetches in parallel:
        - Yahoo Finance: indices, commodities, forex
        - Finnhub: sector performance (skipped when API key is absent)
        - CoinGecko: top crypto, global crypto stats, stablecoins

        Each successful data point is persisted as a
        :class:`~src.db.models.MarketSnapshot` row.

        Returns:
            Structured dict with keys ``indices``, ``commodities``,
            ``forex``, ``crypto``, ``stablecoins``, ``sectors``,
            ``global_crypto``, and ``fetched_at`` (ISO-8601 UTC).
        """
        from src.config import settings
        from src.providers.yahoo_finance import YahooFinanceProvider

        yahoo = YahooFinanceProvider()

        # Build concurrent task list — Finnhub is conditional on key presence
        tasks: list[Any] = [
            yahoo.fetch_indices(),
            yahoo.fetch_commodities(),
            yahoo.fetch_forex(),
            self._fetch_top_crypto(),
            self._fetch_global_crypto(),
            self._fetch_stablecoins(),
        ]

        include_finnhub = bool(settings.finnhub_api_key)
        if include_finnhub:
            tasks.append(self._fetch_sector_performance())

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Unpack results — gather preserves order even on exception
        def _safe(val: Any, fallback: Any) -> Any:
            return fallback if isinstance(val, Exception) else (val or fallback)

        indices: list[dict] = _safe(results[0], [])
        commodities: list[dict] = _safe(results[1], [])
        forex: list[dict] = _safe(results[2], [])
        top_crypto: list[dict] = _safe(results[3], [])
        global_crypto: dict = _safe(results[4], {})
        stablecoins: list[dict] = _safe(results[5], [])
        sectors: list[dict] = _safe(results[6], []) if include_finnhub else []

        # Persist everything
        await self._persist_snapshots(indices, "equity_index", "yahoo")
        await self._persist_snapshots(commodities, "commodity", "yahoo")
        await self._persist_snapshots(forex, "forex", "yahoo")
        await self._persist_snapshots(top_crypto, "crypto", "coingecko")
        await self._persist_snapshots(stablecoins, "crypto", "coingecko")
        if sectors:
            await self._persist_snapshots(sectors, "sector", "finnhub")

        fetched_at = datetime.now(timezone.utc).isoformat()

        return {
            "indices": indices,
            "commodities": commodities,
            "forex": forex,
            "crypto": top_crypto,
            "stablecoins": stablecoins,
            "sectors": sectors,
            "global_crypto": global_crypto,
            "fetched_at": fetched_at,
        }

    async def get_latest_markets(self) -> dict[str, Any]:
        """Return the most recent market snapshot for each symbol from the DB.

        No live fetches are performed. Returns an empty structure when the
        database contains no rows.

        Returns:
            Dict keyed by ``asset_class`` with lists of the latest snapshots
            per symbol, plus ``fetched_at`` reflecting the most recent row.
        """
        from src.db.engine import get_session
        from src.db.models import MarketSnapshot

        async with get_session() as session:
            # Subquery: latest captured_at per symbol
            rows_result = await session.execute(
                select(MarketSnapshot)
                .order_by(desc(MarketSnapshot.captured_at))
                .limit(500)
            )
            rows: list[MarketSnapshot] = list(rows_result.scalars().all())

        # Deduplicate: keep only the newest row per symbol
        seen: set[str] = set()
        unique: list[MarketSnapshot] = []
        for row in rows:
            if row.symbol not in seen:
                seen.add(row.symbol)
                unique.append(row)

        def _to_dict(row: MarketSnapshot) -> dict[str, Any]:
            return {
                "symbol": row.symbol,
                "name": row.name,
                "asset_class": row.asset_class,
                "price": row.price,
                "change_pct": row.change_pct,
                "volume": row.volume,
                "market_cap": row.market_cap,
                "source": row.source,
                "captured_at": row.captured_at.isoformat(),
            }

        buckets: dict[str, list[dict]] = {}
        for row in unique:
            buckets.setdefault(row.asset_class, []).append(_to_dict(row))

        latest_ts = rows[0].captured_at.isoformat() if rows else None

        return {
            **buckets,
            "fetched_at": latest_ts,
        }

    async def get_market_history(self, symbol: str, days: int = 7) -> list[dict[str, Any]]:
        """Return historical snapshots for a single symbol.

        Args:
            symbol: Ticker symbol to query (e.g. ``"^GSPC"``).
            days: How many calendar days back to include. Defaults to 7.

        Returns:
            List of snapshot dicts ordered oldest → newest, empty if none found.
        """
        from datetime import timedelta

        from sqlalchemy import and_

        from src.db.engine import get_session
        from src.db.models import MarketSnapshot

        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        async with get_session() as session:
            result = await session.execute(
                select(MarketSnapshot)
                .where(
                    and_(
                        MarketSnapshot.symbol == symbol,
                        MarketSnapshot.captured_at >= cutoff,
                    )
                )
                .order_by(MarketSnapshot.captured_at)
            )
            rows: list[MarketSnapshot] = list(result.scalars().all())

        return [
            {
                "symbol": row.symbol,
                "name": row.name,
                "price": row.price,
                "change_pct": row.change_pct,
                "volume": row.volume,
                "source": row.source,
                "captured_at": row.captured_at.isoformat(),
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Private helpers — provider delegation
    # ------------------------------------------------------------------

    async def _fetch_top_crypto(self) -> list[dict[str, Any]]:
        """Fetch top cryptocurrencies from CoinGecko."""
        try:
            from src.providers.coingecko import CoinGeckoProvider

            return await CoinGeckoProvider().fetch_top_crypto() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[markets] CoinGecko top_crypto failed: %s", exc)
            return []

    async def _fetch_global_crypto(self) -> dict[str, Any]:
        """Fetch global crypto market stats from CoinGecko."""
        try:
            from src.providers.coingecko import CoinGeckoProvider

            return await CoinGeckoProvider().fetch_global_crypto() or {}
        except Exception as exc:  # noqa: BLE001
            logger.warning("[markets] CoinGecko global_crypto failed: %s", exc)
            return {}

    async def _fetch_stablecoins(self) -> list[dict[str, Any]]:
        """Fetch stablecoin data from CoinGecko."""
        try:
            from src.providers.coingecko import CoinGeckoProvider

            return await CoinGeckoProvider().fetch_stablecoins() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[markets] CoinGecko stablecoins failed: %s", exc)
            return []

    async def _fetch_sector_performance(self) -> list[dict[str, Any]]:
        """Fetch sector performance from Finnhub."""
        try:
            from src.providers.finnhub import FinnhubProvider

            return await FinnhubProvider().fetch_sector_performance() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[markets] Finnhub sector_performance failed: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Private helpers — persistence
    # ------------------------------------------------------------------

    async def _persist_snapshots(
        self,
        items: list[dict[str, Any]],
        asset_class: str,
        source: str,
    ) -> None:
        """Bulk-insert market snapshots into the DB.

        Silently skips rows that are missing required fields (``symbol``,
        ``price``, ``change_pct``). Logs a warning but does not raise if
        the session commit fails.

        Args:
            items: List of normalised quote dicts from a provider.
            asset_class: ORM asset_class label to assign to every row.
            source: Source label (``"yahoo"``, ``"coingecko"``, etc.).
        """
        if not items:
            return

        from src.db.engine import get_session
        from src.db.models import MarketSnapshot

        rows: list[MarketSnapshot] = []
        for item in items:
            price = item.get("price")
            change_pct = item.get("change_pct") or item.get("change_pct_24h")
            if change_pct is None:
                change_pct = 0.0
            symbol = item.get("symbol")
            if price is None or not symbol:
                continue

            extra: dict[str, Any] = {
                k: v
                for k, v in item.items()
                if k not in {"symbol", "name", "price", "change_pct", "change_pct_24h", "volume", "market_cap", "source"}
            }

            rows.append(
                MarketSnapshot(
                    symbol=symbol,
                    name=item.get("name", symbol),
                    asset_class=item.get("asset_class", asset_class),
                    price=float(price),
                    change_pct=float(change_pct),
                    volume=item.get("volume"),
                    market_cap=item.get("market_cap"),
                    extra_json=json.dumps(extra) if extra else None,
                    source=item.get("source", source),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[markets] DB persist failed: %s", exc)
