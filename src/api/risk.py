"""Risk dashboard endpoints.

All routes are mounted under the ``/api/v1`` prefix by the central router.

Severity levels and verdict values correspond to the constants used in
:class:`~src.db.models.RiskSignal` and :class:`~src.db.models.DailyBriefing`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

log = logging.getLogger(__name__)

router = APIRouter(prefix="/risk", tags=["Risk"])

# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

_CAMEL_CONFIG = ConfigDict(alias_generator=to_camel, populate_by_name=True)

Verdict = Literal["RISK_ON", "RISK_OFF", "NEUTRAL"]
Severity = Literal["low", "medium", "high", "critical"]


class RiskSignalItem(BaseModel):
    """Single computed risk signal."""

    model_config = _CAMEL_CONFIG

    signal_name: str = Field(..., description="vix | fear_greed | yield_curve | stablecoin_peg")
    value: float
    threshold_low: float
    threshold_high: float
    severity: Severity
    description: str
    source: str
    captured_at: datetime


class OverallRisk(BaseModel):
    """Aggregated risk assessment across all signals."""

    model_config = _CAMEL_CONFIG

    verdict: Verdict
    severity: Severity
    score: float | None = Field(None, description="Composite score 0–100 if available")
    summary: str | None = None


class RiskDashboardResponse(BaseModel):
    """Full risk dashboard envelope."""

    model_config = _CAMEL_CONFIG

    overall: OverallRisk
    signals: list[RiskSignalItem]
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RiskSignalsResponse(BaseModel):
    """Individual risk signals only."""

    model_config = _CAMEL_CONFIG

    data: list[RiskSignalItem]
    count: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RiskVerdictResponse(BaseModel):
    """Lightweight verdict-only response."""

    model_config = _CAMEL_CONFIG

    verdict: Verdict
    severity: Severity
    score: float | None = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "",
    summary="Latest risk dashboard",
    response_model=RiskDashboardResponse,
    responses={
        503: {"description": "Risk service unavailable"},
    },
)
async def get_latest_risk() -> RiskDashboardResponse:
    """Return the most recent risk dashboard from the database.

    Reads cached DB data — does **not** trigger a fresh computation.
    Includes all individual signals and the aggregate verdict.

    Example response (truncated)::

        {
          "overall": {"verdict": "NEUTRAL", "severity": "medium", "score": 42.0},
          "signals": [
            {
              "signalName": "vix",
              "value": 18.4,
              "thresholdLow": 15.0,
              "thresholdHigh": 25.0,
              "severity": "low",
              "description": "VIX within normal range",
              "source": "yahoo",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import RiskService  # noqa: PLC0415

        svc = RiskService()
        raw: dict[str, Any] = await svc.get_latest_risk()
    except Exception as exc:
        log.exception("risk: get_latest_risk failed")
        raise HTTPException(status_code=503, detail=f"Risk service unavailable: {exc}") from exc

    return _build_risk_response(raw)


@router.get(
    "/snapshot",
    summary="Fresh risk computation",
    response_model=RiskDashboardResponse,
    responses={
        503: {"description": "Risk computation failed"},
    },
)
async def snapshot_risk() -> RiskDashboardResponse:
    """Trigger a fresh risk dashboard computation and persist results.

    Reads the latest market and macro data from the DB, applies signal
    thresholds, and produces a new verdict.  Expect 1–3 s response times.

    Example response (truncated)::

        {
          "overall": {"verdict": "RISK_OFF", "severity": "high", "score": 71.0},
          "signals": [...],
          "fetchedAt": "2026-03-17T10:05:00Z"
        }
    """
    try:
        from src.services import RiskService  # noqa: PLC0415

        svc = RiskService()
        raw: dict[str, Any] = await svc.compute_risk_dashboard()
    except Exception as exc:
        log.exception("risk: compute_risk_dashboard failed")
        raise HTTPException(status_code=503, detail=f"Risk computation failed: {exc}") from exc

    return _build_risk_response(raw)


@router.get(
    "/signals",
    summary="Individual risk signals",
    response_model=RiskSignalsResponse,
    responses={
        503: {"description": "Risk service unavailable"},
    },
)
async def get_risk_signals() -> RiskSignalsResponse:
    """Return individual risk signals without the aggregate verdict.

    Useful for displaying per-signal sparklines or drill-down views.

    Example response (truncated)::

        {
          "data": [
            {
              "signalName": "fear_greed",
              "value": 38.0,
              "severity": "medium",
              "description": "Fear territory",
              "source": "cnn",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "count": 5,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import RiskService  # noqa: PLC0415

        svc = RiskService()
        raw: dict[str, Any] = await svc.get_latest_risk()
    except Exception as exc:
        log.exception("risk: get_risk_signals failed")
        raise HTTPException(status_code=503, detail=f"Risk service unavailable: {exc}") from exc

    signals = _extract_signals(raw)
    return RiskSignalsResponse(data=signals, count=len(signals))


@router.get(
    "/verdict",
    summary="Risk verdict only",
    response_model=RiskVerdictResponse,
    responses={
        404: {"description": "No risk data available yet"},
        503: {"description": "Risk service unavailable"},
    },
)
async def get_risk_verdict() -> RiskVerdictResponse:
    """Return only the RISK_ON / RISK_OFF / NEUTRAL verdict and severity.

    Lightweight endpoint for dashboards that only need the top-level signal.

    Example response::

        {
          "verdict": "RISK_OFF",
          "severity": "high",
          "score": 71.0,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import RiskService  # noqa: PLC0415

        svc = RiskService()
        raw: dict[str, Any] = await svc.get_latest_risk()
    except Exception as exc:
        log.exception("risk: get_risk_verdict failed")
        raise HTTPException(status_code=503, detail=f"Risk service unavailable: {exc}") from exc

    overall = _extract_overall(raw)
    if overall is None:
        raise HTTPException(status_code=404, detail="No risk data available yet")

    return RiskVerdictResponse(
        verdict=overall.verdict,
        severity=overall.severity,
        score=overall.score,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_risk_response(raw: dict[str, Any]) -> RiskDashboardResponse:
    overall = _extract_overall(raw)
    if overall is None:
        # Provide a safe default so the endpoint never 500s on empty data
        overall = OverallRisk(verdict="NEUTRAL", severity="low", summary="No data")
    signals = _extract_signals(raw)
    return RiskDashboardResponse(overall=overall, signals=signals)


def _extract_overall(raw: dict[str, Any]) -> OverallRisk | None:
    overall_raw = raw.get("overall") or raw.get("overall_risk")
    if not overall_raw or not isinstance(overall_raw, dict):
        return None
    try:
        return OverallRisk.model_validate(overall_raw)
    except Exception:
        log.debug("risk: could not parse overall risk: %s", overall_raw)
        return None


def _extract_signals(raw: dict[str, Any]) -> list[RiskSignalItem]:
    rows: list[Any] = raw.get("signals", [])
    if isinstance(rows, dict):
        rows = list(rows.values())
    items: list[RiskSignalItem] = []
    for row in rows:
        try:
            items.append(RiskSignalItem.model_validate(row))
        except Exception:
            log.debug("risk: skipping malformed signal row: %s", row)
    return items
