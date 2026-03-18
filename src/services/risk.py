"""Risk dashboard service.

Computes a multi-signal risk dashboard from VIX, Fear & Greed index,
yield curve spread, and stablecoin peg deviations.  Produces an overall
RISK_ON / NEUTRAL / RISK_OFF verdict and persists every signal to the DB.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Threshold constants
# ---------------------------------------------------------------------------

_VIX_LOW = 15.0
_VIX_MEDIUM_HIGH = 25.0
_VIX_HIGH_CRITICAL = 35.0

_FG_CRITICAL_HIGH = 25.0    # extreme fear
_FG_HIGH_MEDIUM = 45.0
_FG_MEDIUM_LOW = 55.0

_CURVE_LOW = 0.5            # 10Y-2Y spread (pp)
_CURVE_HIGH = 0.0           # below 0 → high
_CURVE_CRITICAL = -0.5

_PEG_MEDIUM = 0.001         # 0.1 %
_PEG_HIGH = 0.005           # 0.5 %
_PEG_CRITICAL = 0.02        # 2.0 %

_SEVERITY_RANK: dict[str, int] = {
    "low": 0,
    "medium": 1,
    "high": 2,
    "critical": 3,
}


class RiskService:
    """Service layer for computing and persisting risk signals.

    Fetches live data from Yahoo Finance, FearGreed, FRED, and CoinGecko
    concurrently, derives a severity for each signal, aggregates them into
    an overall verdict, and persists the results to ``risk_signals``.
    """

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def compute_risk_dashboard(self) -> dict[str, Any]:
        """Compute all risk signals, persist to DB, and return the dashboard.

        Signals computed:
        - **VIX**: raw volatility level from Yahoo Finance
        - **Fear & Greed**: sentiment index from alternative.me
        - **Yield Curve**: 10Y − 2Y spread from FRED (T10Y2Y series)
        - **Stablecoin Peg**: max peg deviation across top stablecoins

        Verdict rules:
        - Any ``critical`` signal           → ``RISK_OFF``
        - Two or more ``high`` signals      → ``RISK_OFF``
        - One ``high`` signal               → ``NEUTRAL``
        - Two or more ``medium`` signals    → ``NEUTRAL``
        - Otherwise                         → ``RISK_ON``

        Returns:
            Dict with ``signals`` (list), ``verdict``, ``overall_severity``,
            and ``fetched_at`` (ISO-8601 UTC).
        """
        vix_raw, fg_raw, curve_raw, stablecoins_raw = await asyncio.gather(
            self._fetch_vix(),
            self._fetch_fear_greed(),
            self._fetch_yield_curve(),
            self._fetch_stablecoins(),
            return_exceptions=True,
        )

        signals: list[dict[str, Any]] = []

        # VIX signal
        vix_value: float | None = None if isinstance(vix_raw, Exception) else vix_raw
        if isinstance(vix_raw, Exception):
            logger.warning("[risk] VIX fetch failed: %s", vix_raw)
        if vix_value is not None:
            signals.append(self._build_vix_signal(vix_value))

        # Fear & Greed signal
        fg_value: float | None = None if isinstance(fg_raw, Exception) else fg_raw
        if isinstance(fg_raw, Exception):
            logger.warning("[risk] Fear & Greed fetch failed: %s", fg_raw)
        if fg_value is not None:
            signals.append(self._build_fear_greed_signal(fg_value))

        # Yield curve signal
        curve_value: float | None = None if isinstance(curve_raw, Exception) else curve_raw
        if isinstance(curve_raw, Exception):
            logger.warning("[risk] Yield curve fetch failed: %s", curve_raw)
        if curve_value is not None:
            signals.append(self._build_yield_curve_signal(curve_value))

        # Stablecoin peg signal
        stablecoins: list[dict] = (
            [] if isinstance(stablecoins_raw, Exception) else (stablecoins_raw or [])
        )
        if isinstance(stablecoins_raw, Exception):
            logger.warning("[risk] Stablecoin fetch failed: %s", stablecoins_raw)
        if stablecoins:
            signals.append(self._build_stablecoin_peg_signal(stablecoins))

        verdict, overall_severity = self._aggregate_verdict(signals)

        await self._persist_signals(signals)

        fetched_at = datetime.now(timezone.utc).isoformat()

        return {
            "signals": signals,
            "verdict": verdict,
            "overall_severity": overall_severity,
            "fetched_at": fetched_at,
        }

    async def get_latest_risk(self) -> dict[str, Any]:
        """Return the most recent risk signals from the DB without new fetches.

        Returns:
            Dict with ``signals``, ``verdict``, ``overall_severity``, and
            ``fetched_at``.
        """
        from src.db.engine import get_session
        from src.db.models import RiskSignal

        async with get_session() as session:
            result = await session.execute(
                select(RiskSignal)
                .order_by(desc(RiskSignal.captured_at))
                .limit(50)
            )
            rows: list[RiskSignal] = list(result.scalars().all())

        # Deduplicate: latest row per signal_name
        seen: set[str] = set()
        signals: list[dict[str, Any]] = []
        for row in rows:
            if row.signal_name not in seen:
                seen.add(row.signal_name)
                signals.append(self._signal_row_to_dict(row))

        verdict, overall_severity = self._aggregate_verdict(signals)
        latest_ts = rows[0].captured_at.isoformat() if rows else None

        return {
            "signals": signals,
            "verdict": verdict,
            "overall_severity": overall_severity,
            "fetched_at": latest_ts,
        }

    # ------------------------------------------------------------------
    # Signal builders
    # ------------------------------------------------------------------

    def _build_vix_signal(self, value: float) -> dict[str, Any]:
        """Classify VIX value into a risk severity.

        Args:
            value: Current VIX level.

        Returns:
            Normalised signal dict.
        """
        if value < _VIX_LOW:
            severity, description = "low", f"VIX {value:.1f} — low volatility, risk-on sentiment"
        elif value < _VIX_MEDIUM_HIGH:
            severity, description = "medium", f"VIX {value:.1f} — moderate volatility, cautious"
        elif value < _VIX_HIGH_CRITICAL:
            severity, description = "high", f"VIX {value:.1f} — elevated volatility, stress rising"
        else:
            severity, description = "critical", f"VIX {value:.1f} — extreme volatility, market panic"

        return {
            "signal_name": "vix",
            "value": value,
            "threshold_low": _VIX_LOW,
            "threshold_high": _VIX_HIGH_CRITICAL,
            "severity": severity,
            "description": description,
            "source": "yahoo",
        }

    def _build_fear_greed_signal(self, value: float) -> dict[str, Any]:
        """Classify Fear & Greed index value into a risk severity.

        Index runs 0 (extreme fear) to 100 (extreme greed). Low values
        signal distress; we treat extreme fear as a critical risk event.

        Args:
            value: Current Fear & Greed index (0–100).

        Returns:
            Normalised signal dict.
        """
        if value < _FG_CRITICAL_HIGH:
            severity = "critical"
            description = f"Fear & Greed {value:.0f} — extreme fear, capitulation risk"
        elif value < _FG_HIGH_MEDIUM:
            severity = "high"
            description = f"Fear & Greed {value:.0f} — fear dominating, risk-off pressure"
        elif value < _FG_MEDIUM_LOW:
            severity = "medium"
            description = f"Fear & Greed {value:.0f} — neutral sentiment, directionless"
        else:
            severity = "low"
            description = f"Fear & Greed {value:.0f} — greed/optimism, risk-on"

        return {
            "signal_name": "fear_greed",
            "value": value,
            "threshold_low": _FG_CRITICAL_HIGH,
            "threshold_high": _FG_MEDIUM_LOW,
            "severity": severity,
            "description": description,
            "source": "alternative.me",
        }

    def _build_yield_curve_signal(self, spread: float) -> dict[str, Any]:
        """Classify 10Y − 2Y yield spread into a risk severity.

        Args:
            spread: 10Y − 2Y Treasury spread in percentage points.

        Returns:
            Normalised signal dict.
        """
        if spread > _CURVE_LOW:
            severity = "low"
            description = f"Yield curve +{spread:.2f}pp — normal slope, growth expectations intact"
        elif spread > _CURVE_HIGH:
            severity = "medium"
            description = f"Yield curve +{spread:.2f}pp — flattening, growth concerns emerging"
        elif spread > _CURVE_CRITICAL:
            severity = "high"
            description = f"Yield curve {spread:.2f}pp — inverted, recession signal"
        else:
            severity = "critical"
            description = f"Yield curve {spread:.2f}pp — deeply inverted, strong recession warning"

        return {
            "signal_name": "yield_curve",
            "value": spread,
            "threshold_low": _CURVE_HIGH,
            "threshold_high": _CURVE_LOW,
            "severity": severity,
            "description": description,
            "source": "fred",
        }

    def _build_stablecoin_peg_signal(self, stablecoins: list[dict[str, Any]]) -> dict[str, Any]:
        """Derive a risk signal from the worst stablecoin peg deviation.

        Peg deviation is computed as ``|price − 1.0|``. The signal reflects
        the single worst-case deviation across all provided stablecoins.

        Args:
            stablecoins: List of stablecoin dicts, each with a ``price`` key.

        Returns:
            Normalised signal dict.
        """
        max_dev = 0.0
        for coin in stablecoins:
            price = coin.get("price") or coin.get("current_price")
            if price is not None:
                dev = abs(float(price) - 1.0)
                max_dev = max(max_dev, dev)

        if max_dev < _PEG_MEDIUM:
            severity = "low"
            description = f"Stablecoin peg deviation {max_dev:.4%} — all pegs healthy"
        elif max_dev < _PEG_HIGH:
            severity = "medium"
            description = f"Stablecoin peg deviation {max_dev:.4%} — minor peg stress"
        elif max_dev < _PEG_CRITICAL:
            severity = "high"
            description = f"Stablecoin peg deviation {max_dev:.4%} — significant peg stress"
        else:
            severity = "critical"
            description = f"Stablecoin peg deviation {max_dev:.4%} — peg BROKEN, systemic risk"

        return {
            "signal_name": "stablecoin_peg",
            "value": max_dev,
            "threshold_low": _PEG_MEDIUM,
            "threshold_high": _PEG_CRITICAL,
            "severity": severity,
            "description": description,
            "source": "coingecko",
        }

    # ------------------------------------------------------------------
    # Verdict aggregation
    # ------------------------------------------------------------------

    def _aggregate_verdict(
        self, signals: list[dict[str, Any]]
    ) -> tuple[str, str]:
        """Aggregate individual signal severities into an overall verdict.

        Args:
            signals: List of signal dicts, each containing a ``severity`` key.

        Returns:
            Tuple of ``(verdict, overall_severity)`` where verdict is one of
            ``RISK_ON``, ``NEUTRAL``, ``RISK_OFF`` and overall_severity is the
            worst individual severity seen.
        """
        if not signals:
            return "NEUTRAL", "low"

        severity_counts: dict[str, int] = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for sig in signals:
            sev = sig.get("severity", "low")
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        worst = max(
            (sig.get("severity", "low") for sig in signals),
            key=lambda s: _SEVERITY_RANK.get(s, 0),
        )

        if severity_counts.get("critical", 0) >= 1:
            verdict = "RISK_OFF"
        elif severity_counts.get("high", 0) >= 2:
            verdict = "RISK_OFF"
        elif severity_counts.get("high", 0) >= 1:
            verdict = "NEUTRAL"
        elif severity_counts.get("medium", 0) >= 2:
            verdict = "NEUTRAL"
        else:
            verdict = "RISK_ON"

        return verdict, worst

    # ------------------------------------------------------------------
    # Private helpers — provider delegation
    # ------------------------------------------------------------------

    async def _fetch_vix(self) -> float | None:
        """Fetch current VIX level from Yahoo Finance."""
        try:
            from src.providers.yahoo_finance import YahooFinanceProvider

            quote = await YahooFinanceProvider().fetch_quote("^VIX", "VIX")
            if quote and quote.get("price") is not None:
                return float(quote["price"])
        except Exception as exc:  # noqa: BLE001
            logger.warning("[risk] VIX provider error: %s", exc)
        return None

    async def _fetch_fear_greed(self) -> float | None:
        """Fetch Fear & Greed index from FearGreedProvider."""
        try:
            from src.providers.fear_greed import FearGreedProvider

            data = await FearGreedProvider().fetch_fear_greed()
            if data and data.get("value") is not None:
                return float(data["value"])
        except Exception as exc:  # noqa: BLE001
            logger.warning("[risk] FearGreed provider error: %s", exc)
        return None

    async def _fetch_yield_curve(self) -> float | None:
        """Fetch T10Y2Y (10Y-2Y spread) series from FRED."""
        try:
            from src.providers.fred import FREDProvider

            data = await FREDProvider().fetch_series("T10Y2Y")
            if data and data.get("value") is not None:
                return float(data["value"])
        except Exception as exc:  # noqa: BLE001
            logger.warning("[risk] FRED yield curve error: %s", exc)
        return None

    async def _fetch_stablecoins(self) -> list[dict[str, Any]]:
        """Fetch stablecoin price data from CoinGecko."""
        try:
            from src.providers.coingecko import CoinGeckoProvider

            return await CoinGeckoProvider().fetch_stablecoins() or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("[risk] CoinGecko stablecoins error: %s", exc)
        return []

    # ------------------------------------------------------------------
    # Private helpers — persistence
    # ------------------------------------------------------------------

    async def _persist_signals(self, signals: list[dict[str, Any]]) -> None:
        """Persist risk signals to the DB.

        Skips rows missing required fields. Logs on failure without raising.

        Args:
            signals: List of signal dicts built by the ``_build_*`` methods.
        """
        if not signals:
            return

        from src.db.engine import get_session
        from src.db.models import RiskSignal

        rows: list[RiskSignal] = []
        for sig in signals:
            if not sig.get("signal_name") or sig.get("value") is None:
                continue
            rows.append(
                RiskSignal(
                    signal_name=sig["signal_name"],
                    value=float(sig["value"]),
                    threshold_low=float(sig.get("threshold_low", 0)),
                    threshold_high=float(sig.get("threshold_high", 0)),
                    severity=sig.get("severity", "low"),
                    description=sig.get("description", ""),
                    source=sig.get("source", "computed"),
                )
            )

        if not rows:
            return

        try:
            async with get_session() as session:
                session.add_all(rows)
        except Exception as exc:  # noqa: BLE001
            logger.error("[risk] DB persist signals failed: %s", exc)

    @staticmethod
    def _signal_row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "signal_name": row.signal_name,
            "value": row.value,
            "threshold_low": row.threshold_low,
            "threshold_high": row.threshold_high,
            "severity": row.severity,
            "description": row.description,
            "source": row.source,
            "captured_at": row.captured_at.isoformat(),
        }
