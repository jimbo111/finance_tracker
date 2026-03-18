"""Trade and energy endpoints.

All routes are mounted under the ``/api/v1`` prefix by the central router.

Models map directly to :class:`~src.db.models.EnergyPrice`,
:class:`~src.db.models.TradeMetric`, and
:class:`~src.db.models.PredictionMarket` ORM rows.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

log = logging.getLogger(__name__)

router = APIRouter(prefix="/trade", tags=["Trade"])

# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

_CAMEL_CONFIG = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class EnergyPriceItem(BaseModel):
    """Spot price snapshot for a single energy commodity."""

    model_config = _CAMEL_CONFIG

    commodity: str = Field(
        ..., description="wti_crude | brent_crude | natural_gas | gasoline"
    )
    price: float
    change_pct: float
    unit: str = Field(..., description="usd_per_barrel | usd_per_mmbtu | usd_per_gallon")
    source: str
    captured_at: datetime


class TradeMetricItem(BaseModel):
    """Single bilateral or unilateral trade metric."""

    model_config = _CAMEL_CONFIG

    metric_type: str = Field(
        ..., description="tariff_rate | trade_flow | barrier_count | customs_revenue"
    )
    reporter: str = Field(..., description="ISO country code")
    partner: str | None = Field(None, description="ISO country code or null for world aggregate")
    value: float
    period: str = Field(..., description="e.g. '2024' or '2024-Q1'")
    source: str
    captured_at: datetime


class PredictionMarketItem(BaseModel):
    """Real-money prediction market contract snapshot."""

    model_config = _CAMEL_CONFIG

    market_id: str
    question: str
    probability: float = Field(..., ge=0.0, le=1.0, description="0.0 – 1.0")
    category: str = Field(..., description="geopolitical | finance | tech")
    volume: float | None = None
    source: str
    captured_at: datetime


class TradeResponse(BaseModel):
    """Full trade data envelope."""

    model_config = _CAMEL_CONFIG

    energy: list[EnergyPriceItem]
    tariffs: list[TradeMetricItem]
    predictions: list[PredictionMarketItem]
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EnergyResponse(BaseModel):
    """Energy prices only."""

    model_config = _CAMEL_CONFIG

    data: list[EnergyPriceItem]
    count: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PredictionsResponse(BaseModel):
    """Prediction market contracts only."""

    model_config = _CAMEL_CONFIG

    data: list[PredictionMarketItem]
    count: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "",
    summary="Latest trade data",
    response_model=TradeResponse,
    responses={
        503: {"description": "Trade service unavailable"},
    },
)
async def get_latest_trade() -> TradeResponse:
    """Return the most recent trade data from the database.

    Includes energy spot prices, tariff metrics, and prediction market
    probabilities.  Reads cached DB data — does **not** trigger a fresh fetch.

    Example response (truncated)::

        {
          "energy": [
            {
              "commodity": "wti_crude",
              "price": 72.14,
              "changePct": -0.38,
              "unit": "usd_per_barrel",
              "source": "eia",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "tariffs": [...],
          "predictions": [...],
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import TradeService  # noqa: PLC0415

        svc = TradeService()
        raw: dict[str, Any] = await svc.get_latest_trade()
    except Exception as exc:
        log.exception("trade: get_latest_trade failed")
        raise HTTPException(status_code=503, detail=f"Trade service unavailable: {exc}") from exc

    return _build_trade_response(raw)


@router.get(
    "/snapshot",
    summary="Fresh trade snapshot",
    response_model=TradeResponse,
    responses={
        503: {"description": "One or more trade providers failed"},
    },
)
async def snapshot_trade() -> TradeResponse:
    """Trigger a fresh fetch from all trade data providers and persist results.

    Calls EIA, WTO, and Polymarket APIs.  Expect 3–8 s response times.

    Example response (truncated)::

        {
          "energy": [...],
          "tariffs": [...],
          "predictions": [...],
          "fetchedAt": "2026-03-17T10:05:00Z"
        }
    """
    try:
        from src.services import TradeService  # noqa: PLC0415

        svc = TradeService()
        raw: dict[str, Any] = await svc.snapshot_trade()
    except Exception as exc:
        log.exception("trade: snapshot_trade failed")
        raise HTTPException(status_code=503, detail=f"Trade snapshot failed: {exc}") from exc

    return _build_trade_response(raw)


@router.get(
    "/energy",
    summary="Energy prices only",
    response_model=EnergyResponse,
    responses={
        503: {"description": "Trade service unavailable"},
    },
)
async def get_energy() -> EnergyResponse:
    """Return the latest energy commodity spot prices.

    Covers WTI crude, Brent crude, natural gas, and RBOB gasoline.

    Example response::

        {
          "data": [
            {
              "commodity": "brent_crude",
              "price": 76.50,
              "changePct": 0.12,
              "unit": "usd_per_barrel",
              "source": "eia",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "count": 4,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import TradeService  # noqa: PLC0415

        svc = TradeService()
        raw: dict[str, Any] = await svc.get_latest_trade()
    except Exception as exc:
        log.exception("trade: get_energy failed")
        raise HTTPException(status_code=503, detail=f"Trade service unavailable: {exc}") from exc

    energy = _extract_energy(raw)
    return EnergyResponse(data=energy, count=len(energy))


@router.get(
    "/predictions",
    summary="Prediction market contracts",
    response_model=PredictionsResponse,
    responses={
        503: {"description": "Trade service unavailable"},
    },
)
async def get_predictions() -> PredictionsResponse:
    """Return the latest real-money prediction market contract probabilities.

    Sourced from Polymarket.  Covers geopolitical, finance, and tech events.

    Example response (truncated)::

        {
          "data": [
            {
              "marketId": "fed-rate-cut-may-2026",
              "question": "Will the Fed cut rates in May 2026?",
              "probability": 0.38,
              "category": "finance",
              "volume": 2400000.0,
              "source": "polymarket",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "count": 10,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import TradeService  # noqa: PLC0415

        svc = TradeService()
        raw: dict[str, Any] = await svc.get_latest_trade()
    except Exception as exc:
        log.exception("trade: get_predictions failed")
        raise HTTPException(status_code=503, detail=f"Trade service unavailable: {exc}") from exc

    predictions = _extract_predictions(raw)
    return PredictionsResponse(data=predictions, count=len(predictions))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_trade_response(raw: dict[str, Any]) -> TradeResponse:
    return TradeResponse(
        energy=_extract_energy(raw),
        tariffs=_extract_tariffs(raw),
        predictions=_extract_predictions(raw),
    )


def _extract_energy(raw: dict[str, Any]) -> list[EnergyPriceItem]:
    rows: list[Any] = raw.get("energy", [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    items: list[EnergyPriceItem] = []
    for row in rows:
        try:
            items.append(EnergyPriceItem.model_validate(row))
        except Exception:
            log.debug("trade: skipping malformed energy row: %s", row)
    return items


def _extract_tariffs(raw: dict[str, Any]) -> list[TradeMetricItem]:
    rows: list[Any] = raw.get("tariffs", [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    items: list[TradeMetricItem] = []
    for row in rows:
        try:
            items.append(TradeMetricItem.model_validate(row))
        except Exception:
            log.debug("trade: skipping malformed tariff row: %s", row)
    return items


def _extract_predictions(raw: dict[str, Any]) -> list[PredictionMarketItem]:
    rows: list[Any] = raw.get("predictions", [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    items: list[PredictionMarketItem] = []
    for row in rows:
        try:
            items.append(PredictionMarketItem.model_validate(row))
        except Exception:
            log.debug("trade: skipping malformed prediction row: %s", row)
    return items
