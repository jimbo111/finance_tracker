"""Market data endpoints.

All routes are mounted under the ``/api/v1`` prefix by the central router,
so paths here are relative (e.g. ``/markets`` → ``GET /api/v1/markets``).

Asset-class filter constants map to the ``asset_class`` column values used in
:class:`~src.db.models.MarketSnapshot`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

log = logging.getLogger(__name__)

router = APIRouter(prefix="/markets", tags=["Markets"])

# ---------------------------------------------------------------------------
# Shared response models
# ---------------------------------------------------------------------------

_CAMEL_CONFIG = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class MarketItem(BaseModel):
    """Single market instrument snapshot."""

    model_config = _CAMEL_CONFIG

    symbol: str
    name: str
    asset_class: str = "unknown"
    price: float
    change_pct: float = Field(default=0.0, description="Percentage change from previous close")
    volume: float | None = None
    market_cap: float | None = None
    source: str = "unknown"
    captured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MarketsResponse(BaseModel):
    """Envelope returned by the default market endpoints."""

    model_config = _CAMEL_CONFIG

    data: list[MarketItem]
    count: int
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MarketHistoryItem(BaseModel):
    """Single historical price point."""

    model_config = _CAMEL_CONFIG

    captured_at: datetime
    price: float
    change_pct: float


class MarketHistoryResponse(BaseModel):
    """Historical price series for a single symbol."""

    model_config = _CAMEL_CONFIG

    symbol: str
    days: int
    data: list[MarketHistoryItem]
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Asset-class filter helpers
# ---------------------------------------------------------------------------

_INDEX_ASSET_CLASSES = {"equity_index"}
_CRYPTO_ASSET_CLASSES = {"crypto"}
_COMMODITY_ASSET_CLASSES = {"commodity"}


def _filter_by_asset_class(
    items: list[dict[str, Any]], asset_classes: set[str]
) -> list[dict[str, Any]]:
    return [i for i in items if i.get("asset_class") in asset_classes]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "",
    summary="Latest market data",
    response_model=MarketsResponse,
    responses={
        503: {"description": "Market data service unavailable"},
    },
)
async def get_latest_markets() -> MarketsResponse:
    """Return the most recent market snapshot from the database.

    Reads cached DB data — does **not** trigger a fresh provider fetch.
    Includes indices, crypto, commodities, forex, and sector ETFs.

    Example response (truncated)::

        {
          "data": [
            {
              "symbol": "^GSPC",
              "name": "S&P 500",
              "assetClass": "equity_index",
              "price": 5250.12,
              "changePct": 0.43,
              "source": "yahoo",
              "capturedAt": "2026-03-17T06:30:00Z"
            }
          ],
          "count": 42,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        raw: dict[str, Any] = await svc.get_latest_markets()
    except Exception as exc:
        log.exception("markets: get_latest_markets failed")
        raise HTTPException(status_code=503, detail=f"Market service unavailable: {exc}") from exc

    items = _extract_market_items(raw)
    return MarketsResponse(data=items, count=len(items))


@router.get(
    "/snapshot",
    summary="Fresh market snapshot",
    response_model=MarketsResponse,
    responses={
        503: {"description": "One or more market providers failed"},
    },
)
async def snapshot_markets() -> MarketsResponse:
    """Trigger a fresh fetch from all market data providers and persist results.

    This endpoint is intentionally slow — it calls external APIs (Yahoo
    Finance, Finnhub, CoinGecko) in parallel and writes to the DB before
    returning.  Expect 3–10 s response times.

    Example response (truncated)::

        {
          "data": [...],
          "count": 42,
          "fetchedAt": "2026-03-17T10:05:00Z"
        }
    """
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        raw: dict[str, Any] = await svc.snapshot_markets()
    except Exception as exc:
        log.exception("markets: snapshot_markets failed")
        raise HTTPException(status_code=503, detail=f"Market snapshot failed: {exc}") from exc

    items = _extract_market_items(raw)
    return MarketsResponse(data=items, count=len(items))


@router.get(
    "/{symbol}/history",
    summary="Historical prices for a symbol",
    response_model=MarketHistoryResponse,
    responses={
        404: {"description": "No history found for symbol"},
        503: {"description": "Market service unavailable"},
    },
)
async def get_market_history(
    symbol: str = Path(..., pattern=r"^[A-Za-z0-9^=.\-]{1,20}$"),
    days: int = Query(default=7, ge=1, le=365, description="Number of calendar days to look back"),
) -> MarketHistoryResponse:
    """Return historical price snapshots for *symbol* over the last *days* days.

    Example request::

        GET /api/v1/markets/BTC-USD/history?days=30

    Example response (truncated)::

        {
          "symbol": "BTC-USD",
          "days": 30,
          "data": [
            {"capturedAt": "2026-02-15T06:30:00Z", "price": 91200.00, "changePct": 1.2}
          ],
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        raw: list[dict[str, Any]] = await svc.get_market_history(symbol, days)
    except Exception as exc:
        log.exception("markets: get_market_history failed for symbol=%s", symbol)
        raise HTTPException(status_code=503, detail=f"Market service unavailable: {exc}") from exc

    if not raw:
        raise HTTPException(status_code=404, detail=f"No history found for symbol '{symbol}'")

    history = [
        MarketHistoryItem(
            captured_at=row.get("captured_at", datetime.now(timezone.utc)),
            price=row["price"],
            change_pct=row.get("change_pct", 0.0),
        )
        for row in raw
    ]
    return MarketHistoryResponse(symbol=symbol.upper(), days=days, data=history)


@router.get(
    "/indices",
    summary="Major equity indices",
    response_model=MarketsResponse,
    responses={
        503: {"description": "Market service unavailable"},
    },
)
async def get_indices() -> MarketsResponse:
    """Return the latest snapshot filtered to major equity indices only.

    Covers S&P 500, Dow Jones, NASDAQ Composite, and Russell 2000.

    Example response (truncated)::

        {
          "data": [{"symbol": "^GSPC", "name": "S&P 500", "assetClass": "equity_index", ...}],
          "count": 4,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        raw: dict[str, Any] = await svc.get_latest_markets()
    except Exception as exc:
        log.exception("markets: get_indices failed")
        raise HTTPException(status_code=503, detail=f"Market service unavailable: {exc}") from exc

    all_items = _extract_market_items(raw)
    items = [i for i in all_items if i.asset_class in _INDEX_ASSET_CLASSES]
    return MarketsResponse(data=items, count=len(items))


@router.get(
    "/crypto",
    summary="Crypto prices",
    response_model=MarketsResponse,
    responses={
        503: {"description": "Market service unavailable"},
    },
)
async def get_crypto() -> MarketsResponse:
    """Return the latest snapshot filtered to cryptocurrency instruments.

    Example response (truncated)::

        {
          "data": [{"symbol": "BTC-USD", "assetClass": "crypto", "price": 91200.00, ...}],
          "count": 8,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        raw: dict[str, Any] = await svc.get_latest_markets()
    except Exception as exc:
        log.exception("markets: get_crypto failed")
        raise HTTPException(status_code=503, detail=f"Market service unavailable: {exc}") from exc

    all_items = _extract_market_items(raw)
    items = [i for i in all_items if i.asset_class in _CRYPTO_ASSET_CLASSES]
    return MarketsResponse(data=items, count=len(items))


@router.get(
    "/commodities",
    summary="Commodity prices",
    response_model=MarketsResponse,
    responses={
        503: {"description": "Market service unavailable"},
    },
)
async def get_commodities() -> MarketsResponse:
    """Return the latest snapshot filtered to commodity instruments.

    Covers gold, silver, crude oil, copper, natural gas, etc.

    Example response (truncated)::

        {
          "data": [{"symbol": "GC=F", "name": "Gold", "assetClass": "commodity", ...}],
          "count": 6,
          "fetchedAt": "2026-03-17T10:00:00Z"
        }
    """
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        raw: dict[str, Any] = await svc.get_latest_markets()
    except Exception as exc:
        log.exception("markets: get_commodities failed")
        raise HTTPException(status_code=503, detail=f"Market service unavailable: {exc}") from exc

    all_items = _extract_market_items(raw)
    items = [i for i in all_items if i.asset_class in _COMMODITY_ASSET_CLASSES]
    return MarketsResponse(data=items, count=len(items))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


_KEY_TO_ASSET_CLASS: dict[str, str] = {
    "indices": "equity_index",
    "commodities": "commodity",
    "forex": "forex",
    "crypto": "crypto",
    "stablecoins": "crypto",
    "sectors": "sector",
}


def _extract_market_items(raw: dict[str, Any] | list[dict[str, Any]]) -> list[MarketItem]:
    """Normalise the service return value into a flat list of :class:`MarketItem`.

    Services return a dict keyed by asset class (indices, commodities, etc.).
    Each item may lack an ``asset_class`` field — we infer it from the dict key.

    Args:
        raw: Raw return value from :class:`~src.services.MarketService`.

    Returns:
        Flat list of validated :class:`MarketItem` instances.
    """
    tagged_rows: list[dict[str, Any]] = []

    if isinstance(raw, list):
        tagged_rows = raw
    elif isinstance(raw, dict):
        for key, value in raw.items():
            asset_class = _KEY_TO_ASSET_CLASS.get(key)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        if asset_class and "asset_class" not in item:
                            item = {**item, "asset_class": asset_class}
                        # Ensure change_pct has a default
                        if "change_pct" not in item:
                            item.setdefault("change_pct", 0.0)
                        tagged_rows.append(item)

    items: list[MarketItem] = []
    for row in tagged_rows:
        try:
            items.append(MarketItem.model_validate(row))
        except Exception:
            log.debug("markets: skipping malformed row: %s", row)
    return items
