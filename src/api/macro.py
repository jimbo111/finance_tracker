"""Macro / economic indicator endpoints.

All routes are mounted under the ``/api/v1`` prefix by the central router.

Category constants correspond to the ``category`` column values used in
:class:`~src.db.models.MacroIndicator` and ``source`` in
:class:`~src.db.models.CentralBankRate`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

log = logging.getLogger(__name__)

router = APIRouter(prefix="/macro", tags=["Macro"])

# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

_CAMEL_CONFIG = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class MacroIndicatorItem(BaseModel):
    """Single macroeconomic indicator observation."""

    model_config = _CAMEL_CONFIG

    indicator_id: str
    name: str
    category: str = Field(..., description="rates | labor | inflation | monetary | growth")
    value: float
    previous_value: float | None = None
    unit: str = Field(..., description="percent | index | billions | ratio")
    source: str
    captured_at: datetime


class CentralBankRateItem(BaseModel):
    """Policy rate snapshot for a single central bank."""

    model_config = _CAMEL_CONFIG

    country: str = Field(..., description="ISO country code")
    bank_name: str
    rate: float
    previous_rate: float | None = None
    effective_date: str | None = None
    source: str
    captured_at: datetime


class YieldCurvePoint(BaseModel):
    """Single maturity point on the yield curve."""

    model_config = _CAMEL_CONFIG

    maturity: str = Field(..., description="e.g. '3M', '2Y', '10Y'")
    yield_pct: float
    captured_at: datetime


class YieldCurveResponse(BaseModel):
    """Yield curve status including inversion flag and spread."""

    model_config = _CAMEL_CONFIG

    inverted: bool
    spread_2y10y: float | None = Field(None, description="10Y minus 2Y spread in basis points")
    points: list[YieldCurvePoint]
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MacroResponse(BaseModel):
    """Full macro snapshot envelope."""

    model_config = _CAMEL_CONFIG

    indicators: list[MacroIndicatorItem]
    central_banks: list[CentralBankRateItem]
    yield_curve: YieldCurveResponse | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MacroIndicatorsResponse(BaseModel):
    """FRED indicators only."""

    model_config = _CAMEL_CONFIG

    data: list[MacroIndicatorItem]
    count: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CentralBanksResponse(BaseModel):
    """Central bank rates only."""

    model_config = _CAMEL_CONFIG

    data: list[CentralBankRateItem]
    count: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "",
    summary="Latest macro indicators",
    response_model=MacroResponse,
    responses={
        503: {"description": "Macro service unavailable"},
    },
)
async def get_latest_macro() -> MacroResponse:
    """Return the most recent macro data from the database.

    Includes FRED time-series indicators, central bank policy rates, and
    yield curve status.  Reads cached DB data — does **not** trigger a
    fresh provider fetch.

    Example response (truncated)::

        {
          "indicators": [
            {
              "indicatorId": "DGS10",
              "name": "10-Year Treasury Yield",
              "category": "rates",
              "value": 4.32,
              "unit": "percent",
              "source": "fred",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "centralBanks": [...],
          "yieldCurve": {"inverted": false, "spread2y10y": 28.0, "points": [...]},
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MacroService  # noqa: PLC0415

        svc = MacroService()
        raw: dict[str, Any] = await svc.get_latest_macro()
    except Exception as exc:
        log.exception("macro: get_latest_macro failed")
        raise HTTPException(status_code=503, detail=f"Macro service unavailable: {exc}") from exc

    return _build_macro_response(raw)


@router.get(
    "/snapshot",
    summary="Fresh macro snapshot",
    response_model=MacroResponse,
    responses={
        503: {"description": "One or more macro providers failed"},
    },
)
async def snapshot_macro() -> MacroResponse:
    """Trigger a fresh fetch from all macro data providers and persist results.

    Calls FRED and BIS APIs.  Expect 3–8 s response times.

    Example response (truncated)::

        {
          "indicators": [...],
          "centralBanks": [...],
          "fetchedAt": "2026-03-17T10:05:00Z"
        }
    """
    try:
        from src.services import MacroService  # noqa: PLC0415

        svc = MacroService()
        raw: dict[str, Any] = await svc.snapshot_macro()
    except Exception as exc:
        log.exception("macro: snapshot_macro failed")
        raise HTTPException(status_code=503, detail=f"Macro snapshot failed: {exc}") from exc

    return _build_macro_response(raw)


@router.get(
    "/indicators",
    summary="FRED indicators only",
    response_model=MacroIndicatorsResponse,
    responses={
        503: {"description": "Macro service unavailable"},
    },
)
async def get_indicators() -> MacroIndicatorsResponse:
    """Return FRED macroeconomic time-series indicators only.

    Covers unemployment, inflation (CPI/PCE), Fed Funds Rate, GDP, M2, and more.

    Example response (truncated)::

        {
          "data": [
            {
              "indicatorId": "UNRATE",
              "name": "Unemployment Rate",
              "category": "labor",
              "value": 4.1,
              "unit": "percent",
              "source": "fred",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "count": 12,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MacroService  # noqa: PLC0415

        svc = MacroService()
        raw: dict[str, Any] = await svc.get_latest_macro()
    except Exception as exc:
        log.exception("macro: get_indicators failed")
        raise HTTPException(status_code=503, detail=f"Macro service unavailable: {exc}") from exc

    indicators = _extract_indicators(raw)
    return MacroIndicatorsResponse(data=indicators, count=len(indicators))


@router.get(
    "/central-banks",
    summary="Central bank policy rates",
    response_model=CentralBanksResponse,
    responses={
        503: {"description": "Macro service unavailable"},
    },
)
async def get_central_banks() -> CentralBanksResponse:
    """Return the latest policy rate for each tracked central bank.

    Sourced from BIS.  Covers Federal Reserve, ECB, Bank of England,
    Bank of Japan, and others.

    Example response (truncated)::

        {
          "data": [
            {
              "country": "US",
              "bankName": "Federal Reserve",
              "rate": 4.50,
              "previousRate": 4.75,
              "effectiveDate": "2025-09-18",
              "source": "bis",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "count": 6,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MacroService  # noqa: PLC0415

        svc = MacroService()
        raw: dict[str, Any] = await svc.get_latest_macro()
    except Exception as exc:
        log.exception("macro: get_central_banks failed")
        raise HTTPException(status_code=503, detail=f"Macro service unavailable: {exc}") from exc

    banks = _extract_central_banks(raw)
    return CentralBanksResponse(data=banks, count=len(banks))


@router.get(
    "/yield-curve",
    summary="Yield curve status",
    response_model=YieldCurveResponse,
    responses={
        404: {"description": "Yield curve data not available"},
        503: {"description": "Macro service unavailable"},
    },
)
async def get_yield_curve() -> YieldCurveResponse:
    """Return current yield curve shape, inversion status, and 2Y/10Y spread.

    Example response::

        {
          "inverted": false,
          "spread2y10y": 28.0,
          "points": [
            {"maturity": "3M", "yieldPct": 4.15, "capturedAt": "2026-03-17T06:30:00Z"},
            {"maturity": "2Y",  "yieldPct": 4.08, "capturedAt": "2026-03-17T06:30:00Z"},
            {"maturity": "10Y", "yieldPct": 4.36, "capturedAt": "2026-03-17T06:30:00Z"}
          ],
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MacroService  # noqa: PLC0415

        svc = MacroService()
        raw: dict[str, Any] = await svc.get_latest_macro()
    except Exception as exc:
        log.exception("macro: get_yield_curve failed")
        raise HTTPException(status_code=503, detail=f"Macro service unavailable: {exc}") from exc

    yc = _extract_yield_curve(raw)
    if yc is None:
        raise HTTPException(status_code=404, detail="Yield curve data not available")
    return yc


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_macro_response(raw: dict[str, Any]) -> MacroResponse:
    return MacroResponse(
        indicators=_extract_indicators(raw),
        central_banks=_extract_central_banks(raw),
        yield_curve=_extract_yield_curve(raw),
    )


def _extract_indicators(raw: dict[str, Any]) -> list[MacroIndicatorItem]:
    rows: list[Any] = raw.get("indicators", [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    items: list[MacroIndicatorItem] = []
    for row in rows:
        try:
            items.append(MacroIndicatorItem.model_validate(row))
        except Exception:
            log.debug("macro: skipping malformed indicator row: %s", row)
    return items


def _extract_central_banks(raw: dict[str, Any]) -> list[CentralBankRateItem]:
    rows: list[Any] = raw.get("central_banks", [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    items: list[CentralBankRateItem] = []
    for row in rows:
        try:
            items.append(CentralBankRateItem.model_validate(row))
        except Exception:
            log.debug("macro: skipping malformed central bank row: %s", row)
    return items


def _extract_yield_curve(raw: dict[str, Any]) -> YieldCurveResponse | None:
    yc_raw = raw.get("yield_curve")
    if not yc_raw or not isinstance(yc_raw, dict):
        return None
    try:
        return YieldCurveResponse.model_validate(yc_raw)
    except Exception:
        log.debug("macro: could not parse yield curve data: %s", yc_raw)
        return None
