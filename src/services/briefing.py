"""Daily briefing service — the primary consumer-facing output.

Orchestrates all sub-services, synthesises a Bloomberg-style executive
summary, and persists one :class:`~src.db.models.DailyBriefing` row per
trading day.
"""

import json
import logging
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import desc, select

logger = logging.getLogger(__name__)

_ET = ZoneInfo("America/New_York")


class BriefingService:
    """Top-level service that produces the daily finance briefing.

    Calls :class:`~src.services.markets.MarketService`,
    :class:`~src.services.macro.MacroService`,
    :class:`~src.services.risk.RiskService`, and
    :class:`~src.services.trade.TradeService` concurrently, merges the
    results, computes an executive summary, and persists the briefing.
    """

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def generate_daily_briefing(self) -> dict[str, Any]:
        """Generate a comprehensive morning briefing.

        Fetches fresh data from all sub-services concurrently, builds a
        3-5 sentence Bloomberg-style executive summary, and persists the
        result as a :class:`~src.db.models.DailyBriefing` row
        (upsert-by-date: overwrites the existing row for today if called
        more than once on the same trading day).

        Returns:
            Full briefing dict with keys: ``date``, ``time``, ``verdict``,
            ``executive_summary``, ``markets``, ``macro``, ``risk``,
            ``trade``, and ``fetched_at``.
        """
        import asyncio

        from src.services.macro import MacroService
        from src.services.markets import MarketService
        from src.services.risk import RiskService
        from src.services.trade import TradeService

        markets, macro, risk, trade = await asyncio.gather(
            MarketService().snapshot_markets(),
            MacroService().snapshot_macro(),
            RiskService().compute_risk_dashboard(),
            TradeService().snapshot_trade(),
            return_exceptions=True,
        )

        # Degrade gracefully when a sub-service fails
        def _safe(val: Any, fallback: Any) -> Any:
            if isinstance(val, Exception):
                logger.warning("[briefing] Sub-service error: %s", val)
                return fallback
            return val or fallback

        markets = _safe(markets, {})
        macro = _safe(macro, {})
        risk = _safe(risk, {})
        trade = _safe(trade, {})

        verdict: str = risk.get("verdict", "NEUTRAL")
        now_et = datetime.now(_ET)
        briefing_date = now_et.date()
        briefing_time = now_et.strftime("%H:%M ET")
        fetched_at = datetime.now(timezone.utc).isoformat()

        summary = self._build_executive_summary(markets, macro, risk, trade)

        briefing: dict[str, Any] = {
            "date": briefing_date.isoformat(),
            "time": briefing_time,
            "verdict": verdict,
            "executive_summary": summary,
            "markets": markets,
            "macro": macro,
            "risk": risk,
            "trade": trade,
            "fetched_at": fetched_at,
        }

        await self._persist_briefing(briefing_date, verdict, summary, markets, macro, risk)

        return briefing

    async def get_briefing_history(self, days: int = 7) -> list[dict[str, Any]]:
        """Return the last *days* briefings from the DB.

        Args:
            days: Number of past briefings to return.  Defaults to 7.

        Returns:
            List of briefing dicts ordered newest → oldest.
        """
        from src.db.engine import get_session
        from src.db.models import DailyBriefing

        async with get_session() as session:
            result = await session.execute(
                select(DailyBriefing).order_by(desc(DailyBriefing.date)).limit(days)
            )
            rows: list[DailyBriefing] = list(result.scalars().all())

        return [self._briefing_row_to_dict(row) for row in rows]

    async def get_today_briefing(self) -> dict[str, Any] | None:
        """Return today's briefing from the DB, or None if not yet generated.

        Returns:
            Briefing dict if a row exists for today (ET), otherwise None.
        """
        from sqlalchemy import and_

        from src.db.engine import get_session
        from src.db.models import DailyBriefing

        today = datetime.now(_ET).date()

        async with get_session() as session:
            result = await session.execute(
                select(DailyBriefing).where(
                    and_(DailyBriefing.date == today)
                )
            )
            row: DailyBriefing | None = result.scalars().first()

        return self._briefing_row_to_dict(row) if row else None

    # ------------------------------------------------------------------
    # Executive summary builder
    # ------------------------------------------------------------------

    def _build_executive_summary(
        self,
        markets: dict[str, Any],
        macro: dict[str, Any],
        risk: dict[str, Any],
        trade: dict[str, Any],
    ) -> str:
        """Build a 3-5 sentence Bloomberg-style executive summary.

        Each sentence covers one data domain: equities, rates/yields, VIX /
        sentiment, crypto, and overall verdict.  Missing data is handled
        gracefully — sentences for unavailable data are omitted.

        Args:
            markets: Output from :meth:`~src.services.markets.MarketService.snapshot_markets`.
            macro: Output from :meth:`~src.services.macro.MacroService.snapshot_macro`.
            risk: Output from :meth:`~src.services.risk.RiskService.compute_risk_dashboard`.
            trade: Output from :meth:`~src.services.trade.TradeService.snapshot_trade`.

        Returns:
            Concatenated sentences as a single string.
        """
        sentences: list[str] = []

        # 1. Equities headline
        equity_sentence = self._equities_sentence(markets.get("indices", []))
        if equity_sentence:
            sentences.append(equity_sentence)

        # 2. Rates / yield-curve sentence
        rates_sentence = self._rates_sentence(
            macro.get("indicators", []),
            macro.get("yield_curve", {}),
        )
        if rates_sentence:
            sentences.append(rates_sentence)

        # 3. Risk / volatility sentence (VIX + Fear & Greed)
        risk_sentence = self._risk_sentence(risk.get("signals", []))
        if risk_sentence:
            sentences.append(risk_sentence)

        # 4. Crypto headline
        crypto_sentence = self._crypto_sentence(markets.get("crypto", []))
        if crypto_sentence:
            sentences.append(crypto_sentence)

        # 5. Trade / energy addendum (brief, only when notable)
        trade_sentence = self._trade_sentence(
            trade.get("energy", []),
            trade.get("prediction_markets", []),
        )
        if trade_sentence:
            sentences.append(trade_sentence)

        # 6. Verdict closer
        verdict = risk.get("verdict", "NEUTRAL")
        overall_sev = risk.get("overall_severity", "low")
        verdict_label = {"RISK_ON": "RISK-ON", "RISK_OFF": "RISK-OFF", "NEUTRAL": "NEUTRAL"}.get(
            verdict, verdict
        )
        sentences.append(f"Overall market verdict: {verdict_label} (severity: {overall_sev}).")

        return "  ".join(sentences)

    # ------------------------------------------------------------------
    # Summary sentence helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _equities_sentence(indices: list[dict[str, Any]]) -> str:
        """Summarise US equity index moves.

        Args:
            indices: List of equity index quote dicts.

        Returns:
            One sentence string, or empty string if no data.
        """
        if not indices:
            return ""

        parts: list[str] = []
        for idx in indices:
            name = idx.get("name", idx.get("symbol", ""))
            chg = idx.get("change_pct")
            price = idx.get("price")
            if chg is None or price is None:
                continue
            direction = "up" if chg >= 0 else "down"
            parts.append(f"{name} {direction} {abs(chg):.1f}% at {price:,.0f}")

        if not parts:
            return ""

        return "US equities: " + ", ".join(parts) + "."

    @staticmethod
    def _rates_sentence(
        indicators: list[dict[str, Any]],
        yield_curve: dict[str, Any],
    ) -> str:
        """Summarise Treasury yield environment.

        Args:
            indicators: List of macro indicator dicts.
            yield_curve: Yield curve dict with ``spread`` and ``status``.

        Returns:
            One sentence string, or empty string if no data.
        """
        value_by_id: dict[str, float] = {
            item["indicator_id"]: item["value"]
            for item in indicators
            if "indicator_id" in item and "value" in item
        }

        y10 = value_by_id.get("DGS10")
        y2 = value_by_id.get("DGS2")
        fed = value_by_id.get("FEDFUNDS")

        parts: list[str] = []
        if y10 is not None:
            parts.append(f"10Y Treasury at {y10:.2f}%")
        if y2 is not None:
            parts.append(f"2Y at {y2:.2f}%")
        if fed is not None:
            parts.append(f"Fed Funds {fed:.2f}%")

        spread = yield_curve.get("spread")
        status = yield_curve.get("status", "")
        if spread is not None and status:
            sign = "+" if spread >= 0 else ""
            parts.append(f"curve {sign}{spread:.2f}pp ({status})")

        if not parts:
            return ""

        return "Rates — " + "; ".join(parts) + "."

    @staticmethod
    def _risk_sentence(signals: list[dict[str, Any]]) -> str:
        """Summarise key risk gauges (VIX and Fear & Greed).

        Args:
            signals: List of risk signal dicts.

        Returns:
            One sentence string, or empty string if no data.
        """
        by_name: dict[str, dict] = {s["signal_name"]: s for s in signals if "signal_name" in s}

        parts: list[str] = []
        if vix := by_name.get("vix"):
            if vix.get("value") is not None:
                parts.append(f"VIX {vix['value']:.1f} ({vix['severity']} volatility)")
        if fg := by_name.get("fear_greed"):
            if fg.get("value") is not None:
                parts.append(f"Fear & Greed {fg['value']:.0f}/100 ({fg['severity']})")
        if yc := by_name.get("yield_curve"):
            sign = "+" if yc["value"] >= 0 else ""
            parts.append(f"yield spread {sign}{yc['value']:.2f}pp ({yc['severity']})")

        if not parts:
            return ""

        return "Risk gauges — " + "; ".join(parts) + "."

    @staticmethod
    def _crypto_sentence(crypto: list[dict[str, Any]]) -> str:
        """Summarise top crypto moves.

        Args:
            crypto: List of crypto quote dicts.

        Returns:
            One sentence string, or empty string if no data.
        """
        if not crypto:
            return ""

        parts: list[str] = []
        for coin in crypto[:3]:  # top 3 only
            name = coin.get("name") or coin.get("symbol", "")
            price = coin.get("price") or coin.get("current_price")
            chg = coin.get("change_pct") or coin.get("change_pct_24h") or coin.get("price_change_percentage_24h")
            if price is None or chg is None:
                continue
            direction = "+" if chg >= 0 else ""
            price_fmt = f"${price:,.0f}" if price >= 1 else f"${price:.4f}"
            parts.append(f"{name} {price_fmt} ({direction}{chg:.1f}%)")

        if not parts:
            return ""

        return "Crypto — " + ", ".join(parts) + "."

    @staticmethod
    def _trade_sentence(
        energy: list[dict[str, Any]],
        markets: list[dict[str, Any]],
    ) -> str:
        """Summarise energy prices and top prediction market probability.

        Only included when notable data is present.

        Args:
            energy: List of energy price dicts.
            markets: List of prediction market dicts.

        Returns:
            One sentence string, or empty string if nothing notable.
        """
        parts: list[str] = []

        # Pick WTI crude if available
        for e in energy:
            if "wti" in e.get("commodity", "").lower() or "crude" in e.get("commodity", "").lower():
                parts.append(f"WTI crude ${e['price']:.2f}/bbl ({e.get('change_pct', 0):+.1f}%)")
                break

        # Top prediction market by volume
        if markets:
            top = max(markets, key=lambda m: m.get("volume") or 0)
            q = (top.get("question") or "")[:60]
            prob = top.get("probability", 0) * 100
            if q:
                parts.append(f"top prediction market: '{q}' at {prob:.0f}%")

        if not parts:
            return ""

        return "Trade/macro — " + "; ".join(parts) + "."

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    async def _persist_briefing(
        self,
        briefing_date: date,
        verdict: str,
        summary: str,
        markets: dict[str, Any],
        macro: dict[str, Any],
        risk: dict[str, Any],
    ) -> None:
        """Upsert the daily briefing row for *briefing_date*.

        If a row for the date already exists it is deleted and replaced so
        that re-runs during the same trading day always reflect the latest
        data.  Logs on failure without raising.

        Args:
            briefing_date: Calendar date of the briefing (ET).
            verdict: Risk verdict string.
            summary: Executive summary text.
            markets: Markets snapshot dict.
            macro: Macro snapshot dict.
            risk: Risk dashboard dict.
        """
        from sqlalchemy import and_

        from src.db.engine import get_session
        from src.db.models import DailyBriefing

        try:
            async with get_session() as session:
                # Delete existing row for today if present (UniqueConstraint
                # on date would otherwise raise an IntegrityError on re-runs)
                existing_result = await session.execute(
                    select(DailyBriefing).where(
                        and_(DailyBriefing.date == briefing_date)
                    )
                )
                existing = existing_result.scalars().first()
                if existing:
                    await session.delete(existing)
                    await session.flush()

                row = DailyBriefing(
                    date=briefing_date,
                    verdict=verdict,
                    summary_json=json.dumps({"executive_summary": summary}),
                    markets_json=json.dumps(markets, default=str),
                    macro_json=json.dumps(macro, default=str),
                    risk_json=json.dumps(risk, default=str),
                )
                session.add(row)
        except Exception as exc:  # noqa: BLE001
            logger.error("[briefing] DB persist failed: %s", exc)

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    @staticmethod
    def _briefing_row_to_dict(row: Any) -> dict[str, Any]:
        """Convert a DailyBriefing ORM row to a plain dict.

        Args:
            row: :class:`~src.db.models.DailyBriefing` instance.

        Returns:
            Dict suitable for JSON serialisation.
        """
        def _load(text: str) -> Any:
            try:
                return json.loads(text)
            except (json.JSONDecodeError, TypeError):
                return {}

        summary_data = _load(row.summary_json)
        return {
            "date": row.date.isoformat(),
            "verdict": row.verdict,
            "executive_summary": summary_data.get("executive_summary", ""),
            "markets": _load(row.markets_json),
            "macro": _load(row.macro_json),
            "risk": _load(row.risk_json),
            "captured_at": row.captured_at.isoformat(),
        }
