"""SQLAlchemy 2.0 ORM models for the finance tracker engine.

All timestamps are stored as UTC. ``captured_at`` defaults to the current UTC
time via ``func.now()`` (server-side default) and ``datetime.utcnow`` (Python-
side default) so records are populated correctly whether inserted through ORM
objects or raw SQL.
"""

from datetime import date, datetime, timezone

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Shared declarative base — all models inherit from this."""


# ---------------------------------------------------------------------------
# Market data
# ---------------------------------------------------------------------------


class MarketSnapshot(Base):
    """Point-in-time price snapshot for any tradable instrument."""

    __tablename__ = "market_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    asset_class: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # equity_index | stock | crypto | commodity | forex | etf
    price: Mapped[float] = mapped_column(Float, nullable=False)
    change_pct: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    market_cap: Mapped[float | None] = mapped_column(Float, nullable=True)
    extra_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # yahoo | finnhub | coingecko

    __table_args__ = (
        Index("ix_market_symbol_captured_at", "symbol", "captured_at"),
        Index("ix_market_asset_class_captured_at", "asset_class", "captured_at"),
    )

    def __repr__(self) -> str:
        return f"<MarketSnapshot {self.symbol} {self.price} @ {self.captured_at}>"


# ---------------------------------------------------------------------------
# Macro / economic indicators
# ---------------------------------------------------------------------------


class MacroIndicator(Base):
    """Single observation of a macroeconomic time-series (e.g. FRED series)."""

    __tablename__ = "macro_indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    indicator_id: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # e.g. "DGS10", "FEDFUNDS"
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # rates | labor | inflation | monetary | growth
    value: Mapped[float] = mapped_column(Float, nullable=False)
    previous_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # percent | index | billions | ratio
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)  # fred | bis

    __table_args__ = (
        Index("ix_macro_indicator_id_captured_at", "indicator_id", "captured_at"),
    )

    def __repr__(self) -> str:
        return f"<MacroIndicator {self.indicator_id}={self.value} @ {self.captured_at}>"


# ---------------------------------------------------------------------------
# Risk signals
# ---------------------------------------------------------------------------


class RiskSignal(Base):
    """Computed or sourced risk gauge (VIX, fear/greed index, yield curve, etc.)."""

    __tablename__ = "risk_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_name: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # vix | fear_greed | yield_curve | stablecoin_peg
    value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold_low: Mapped[float] = mapped_column(Float, nullable=False)
    threshold_high: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # low | medium | high | critical
    description: Mapped[str] = mapped_column(Text, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        Index("ix_risk_signal_name_captured_at", "signal_name", "captured_at"),
    )

    def __repr__(self) -> str:
        return f"<RiskSignal {self.signal_name}={self.value} severity={self.severity}>"


# ---------------------------------------------------------------------------
# Energy prices
# ---------------------------------------------------------------------------


class EnergyPrice(Base):
    """Spot price snapshot for an energy commodity."""

    __tablename__ = "energy_prices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    commodity: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # wti_crude | brent_crude | natural_gas | gasoline
    price: Mapped[float] = mapped_column(Float, nullable=False)
    change_pct: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # usd_per_barrel | usd_per_mmbtu | usd_per_gallon
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # eia | yahoo

    __table_args__ = (
        Index("ix_energy_commodity_captured_at", "commodity", "captured_at"),
    )

    def __repr__(self) -> str:
        return f"<EnergyPrice {self.commodity}={self.price} {self.unit}>"


# ---------------------------------------------------------------------------
# Trade metrics
# ---------------------------------------------------------------------------


class TradeMetric(Base):
    """Bilateral or unilateral trade statistic (tariff, flow, barrier, etc.)."""

    __tablename__ = "trade_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # tariff_rate | trade_flow | barrier_count | customs_revenue
    reporter: Mapped[str] = mapped_column(String(64), nullable=False)  # full country name
    partner: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )  # full country name or NULL for world aggregate
    value: Mapped[float] = mapped_column(Float, nullable=False)
    period: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # e.g. "2024", "2024-Q1"
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # wto | treasury

    __table_args__ = (
        Index("ix_trade_metric_type_captured_at", "metric_type", "captured_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<TradeMetric {self.metric_type} {self.reporter}->{self.partner or '*'}"
            f" {self.value} ({self.period})>"
        )


# ---------------------------------------------------------------------------
# Prediction markets
# ---------------------------------------------------------------------------


class PredictionMarket(Base):
    """Real-money prediction market contract probability snapshot."""

    __tablename__ = "prediction_markets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(String(128), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)  # 0.0 – 1.0
    category: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # geopolitical | finance | tech
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # polymarket

    __table_args__ = (
        Index("ix_prediction_market_captured_at", "captured_at"),
    )

    def __repr__(self) -> str:
        return f"<PredictionMarket {self.market_id} p={self.probability:.2f}>"


# ---------------------------------------------------------------------------
# Daily briefing
# ---------------------------------------------------------------------------


class DailyBriefing(Base):
    """Aggregated morning briefing record — one row per trading day."""

    __tablename__ = "daily_briefings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    verdict: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # RISK_ON | RISK_OFF | NEUTRAL
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    markets_json: Mapped[str] = mapped_column(Text, nullable=False)
    macro_json: Mapped[str] = mapped_column(Text, nullable=False)
    risk_json: Mapped[str] = mapped_column(Text, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    __table_args__ = (UniqueConstraint("date", name="uq_daily_briefing_date"),)

    def __repr__(self) -> str:
        return f"<DailyBriefing {self.date} verdict={self.verdict}>"


# ---------------------------------------------------------------------------
# Central bank rates
# ---------------------------------------------------------------------------


class CentralBankRate(Base):
    """Policy rate snapshot for a central bank."""

    __tablename__ = "central_bank_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    country: Mapped[str] = mapped_column(String(64), nullable=False)  # full country name
    bank_name: Mapped[str] = mapped_column(String(128), nullable=False)
    rate: Mapped[float] = mapped_column(Float, nullable=False)
    previous_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # bis

    __table_args__ = (
        Index("ix_central_bank_country_captured_at", "country", "captured_at"),
    )

    def __repr__(self) -> str:
        return f"<CentralBankRate {self.country} {self.bank_name} rate={self.rate}>"
