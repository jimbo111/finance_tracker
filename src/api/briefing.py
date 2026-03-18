"""Daily briefing endpoints.

All routes are mounted under the ``/api/v1`` prefix by the central router.

Briefings are stored one-per-trading-day in :class:`~src.db.models.DailyBriefing`.
The ``summary_json``, ``markets_json``, ``macro_json``, and ``risk_json``
columns are deserialized here so the API surfaces structured data rather than
raw JSON strings.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

log = logging.getLogger(__name__)

router = APIRouter(prefix="/briefing", tags=["Briefing"])

# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

_CAMEL_CONFIG = ConfigDict(alias_generator=to_camel, populate_by_name=True)

Verdict = Literal["RISK_ON", "RISK_OFF", "NEUTRAL"]


class BriefingSummary(BaseModel):
    """Executive summary section of a daily briefing."""

    model_config = _CAMEL_CONFIG

    headline: str | None = None
    bullets: list[str] = Field(default_factory=list)
    sentiment: str | None = None


class BriefingResponse(BaseModel):
    """Full daily briefing envelope."""

    model_config = _CAMEL_CONFIG

    date: str = Field(..., description="ISO date string, e.g. '2026-03-17'")
    verdict: Verdict
    summary: BriefingSummary | dict[str, Any]
    markets: dict[str, Any] = Field(default_factory=dict)
    macro: dict[str, Any] = Field(default_factory=dict)
    risk: dict[str, Any] = Field(default_factory=dict)
    captured_at: datetime
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BriefingSummaryResponse(BaseModel):
    """Lightweight summary-only response for bandwidth-constrained clients."""

    model_config = _CAMEL_CONFIG

    date: str
    verdict: Verdict
    summary: BriefingSummary | dict[str, Any]
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BriefingHistoryResponse(BaseModel):
    """Ordered list of briefings for the requested window."""

    model_config = _CAMEL_CONFIG

    data: list[BriefingResponse]
    count: int
    days: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "",
    summary="Today's daily briefing",
    response_model=BriefingResponse,
    responses={
        503: {"description": "Briefing service unavailable"},
    },
)
async def get_today_briefing() -> BriefingResponse:
    """Return today's daily briefing.

    If no briefing has been generated yet today the service will generate
    one on-demand before returning (this may take 5–15 s on first call).

    Example response (truncated)::

        {
          "date": "2026-03-17",
          "verdict": "NEUTRAL",
          "summary": {
            "headline": "Markets consolidate ahead of Fed meeting",
            "bullets": ["S&P 500 flat", "Oil down 0.4%"],
            "sentiment": "cautious"
          },
          "markets": {...},
          "macro": {...},
          "risk": {...},
          "capturedAt": "2026-03-17T06:30:00Z",
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import BriefingService  # noqa: PLC0415

        svc = BriefingService()
        raw: dict[str, Any] = await svc.get_today_briefing()
    except Exception as exc:
        log.exception("briefing: get_today_briefing failed")
        raise HTTPException(
            status_code=503, detail=f"Briefing service unavailable: {exc}"
        ) from exc

    return _build_briefing_response(raw)


@router.post(
    "/generate",
    summary="Force-generate a new briefing",
    response_model=BriefingResponse,
    status_code=201,
    responses={
        503: {"description": "Briefing generation failed"},
    },
)
async def generate_briefing() -> BriefingResponse:
    """Force-generate a fresh daily briefing and overwrite today's record.

    Triggers a full pipeline: market snapshot, macro update, risk
    computation, and narrative synthesis.  Expect 10–30 s response times.

    Example response (truncated)::

        {
          "date": "2026-03-17",
          "verdict": "RISK_OFF",
          "summary": {
            "headline": "Risk-off: VIX spikes, yields invert",
            "bullets": ["VIX at 28.3", "2Y/10Y spread -12 bps"],
            "sentiment": "bearish"
          },
          "capturedAt": "2026-03-17T10:05:00Z",
          "fetchedAt": "2026-03-17T10:05:00Z"
        }
    """
    try:
        from src.services import BriefingService  # noqa: PLC0415

        svc = BriefingService()
        raw: dict[str, Any] = await svc.generate_daily_briefing()
    except Exception as exc:
        log.exception("briefing: generate_daily_briefing failed")
        raise HTTPException(
            status_code=503, detail=f"Briefing generation failed: {exc}"
        ) from exc

    return _build_briefing_response(raw)


@router.get(
    "/history",
    summary="Briefing history",
    response_model=BriefingHistoryResponse,
    responses={
        503: {"description": "Briefing service unavailable"},
    },
)
async def get_briefing_history(
    days: int = Query(
        default=7, ge=1, le=90, description="Number of calendar days to look back"
    ),
) -> BriefingHistoryResponse:
    """Return the last *days* daily briefings, newest first.

    Example request::

        GET /api/v1/briefing/history?days=14

    Example response (truncated)::

        {
          "data": [
            {"date": "2026-03-17", "verdict": "NEUTRAL", ...},
            {"date": "2026-03-16", "verdict": "RISK_ON", ...}
          ],
          "count": 14,
          "days": 14,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import BriefingService  # noqa: PLC0415

        svc = BriefingService()
        raw_list: list[dict[str, Any]] = await svc.get_briefing_history(days)
    except Exception as exc:
        log.exception("briefing: get_briefing_history failed")
        raise HTTPException(
            status_code=503, detail=f"Briefing service unavailable: {exc}"
        ) from exc

    briefings = [_build_briefing_response(item) for item in raw_list]
    return BriefingHistoryResponse(data=briefings, count=len(briefings), days=days)


@router.get(
    "/summary",
    summary="Executive summary and verdict only",
    response_model=BriefingSummaryResponse,
    responses={
        404: {"description": "No briefing available for today"},
        503: {"description": "Briefing service unavailable"},
    },
)
async def get_briefing_summary() -> BriefingSummaryResponse:
    """Return only today's executive summary and verdict.

    Lightweight endpoint — no markets, macro, or risk sub-trees.  Useful
    for notification payloads, widgets, and mobile lock-screens.

    Example response::

        {
          "date": "2026-03-17",
          "verdict": "NEUTRAL",
          "summary": {
            "headline": "Markets consolidate ahead of Fed meeting",
            "bullets": ["S&P 500 flat", "Oil down 0.4%"],
            "sentiment": "cautious"
          },
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import BriefingService  # noqa: PLC0415

        svc = BriefingService()
        raw: dict[str, Any] = await svc.get_today_briefing()
    except Exception as exc:
        log.exception("briefing: get_briefing_summary failed")
        raise HTTPException(
            status_code=503, detail=f"Briefing service unavailable: {exc}"
        ) from exc

    if not raw:
        raise HTTPException(status_code=404, detail="No briefing available for today")

    date_val = _extract_date(raw)
    verdict = raw.get("verdict", "NEUTRAL")
    summary_raw = raw.get("summary") or raw.get("summary_json") or {}
    if not summary_raw or (isinstance(summary_raw, dict) and not summary_raw.get("headline")):
        exec_summary = raw.get("executive_summary") or raw.get("executiveSummary")
        if exec_summary and isinstance(exec_summary, str):
            summary_raw = {"headline": exec_summary, "bullets": [], "sentiment": None}
    summary = _coerce_summary(summary_raw)

    return BriefingSummaryResponse(date=date_val, verdict=verdict, summary=summary)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_briefing_response(raw: dict[str, Any]) -> BriefingResponse:
    """Convert a raw service dict into a :class:`BriefingResponse`.

    Services may return ``summary_json`` as a JSON string (from ORM) or a
    pre-decoded dict.  This helper normalises both shapes.

    Args:
        raw: Raw return value from :class:`~src.services.BriefingService`.

    Returns:
        Validated :class:`BriefingResponse` instance.
    """
    import json  # noqa: PLC0415

    def _maybe_decode(value: Any) -> Any:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (ValueError, TypeError):
                return {}
        return value or {}

    date_val = _extract_date(raw)
    verdict = raw.get("verdict", "NEUTRAL")
    summary_raw = _maybe_decode(
        raw.get("summary") or raw.get("summary_json")
    )
    # The service returns executive_summary as a plain string — map it to headline
    if not summary_raw or (isinstance(summary_raw, dict) and not summary_raw.get("headline")):
        exec_summary = raw.get("executive_summary") or raw.get("executiveSummary")
        if exec_summary and isinstance(exec_summary, str):
            summary_raw = {"headline": exec_summary, "bullets": [], "sentiment": None}
    markets = _maybe_decode(raw.get("markets") or raw.get("markets_json"))
    macro = _maybe_decode(raw.get("macro") or raw.get("macro_json"))
    risk = _maybe_decode(raw.get("risk") or raw.get("risk_json"))
    captured_at = raw.get("captured_at") or datetime.now(timezone.utc)
    if isinstance(captured_at, str):
        try:
            captured_at = datetime.fromisoformat(captured_at)
        except ValueError:
            captured_at = datetime.now(timezone.utc)

    summary = _coerce_summary(summary_raw)

    return BriefingResponse(
        date=date_val,
        verdict=verdict,
        summary=summary,
        markets=markets,
        macro=macro,
        risk=risk,
        captured_at=captured_at,
    )


def _extract_date(raw: dict[str, Any]) -> str:
    """Return an ISO date string from the raw service response.

    Handles ``date`` as a ``datetime.date``, ``datetime.datetime``, or
    plain string.

    Args:
        raw: Raw service response dict.

    Returns:
        ISO date string, e.g. ``"2026-03-17"``.
    """
    from datetime import date  # noqa: PLC0415

    date_val = raw.get("date")
    if isinstance(date_val, datetime):
        return date_val.date().isoformat()
    if isinstance(date_val, date):
        return date_val.isoformat()
    if isinstance(date_val, str):
        return date_val
    return datetime.now(timezone.utc).date().isoformat()


def _coerce_summary(summary_raw: Any) -> BriefingSummary | dict[str, Any]:
    """Parse the summary payload into a :class:`BriefingSummary` if possible.

    Falls back to returning the raw dict so no data is silently dropped.

    Args:
        summary_raw: Decoded summary payload (dict or other).

    Returns:
        :class:`BriefingSummary` if validation succeeds, otherwise the raw
        dict.
    """
    if isinstance(summary_raw, dict):
        try:
            return BriefingSummary.model_validate(summary_raw)
        except Exception:
            return summary_raw
    return {}
