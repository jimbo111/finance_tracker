"""Central API router — aggregates all versioned sub-routers.

All routes are mounted under the ``/api/v1`` prefix here so individual
sub-router files declare paths relative to their own domain (e.g.
``/markets`` rather than ``/api/v1/markets``).
"""

from fastapi import APIRouter

from src.api.briefing import router as briefing_router
from src.api.macro import router as macro_router
from src.api.markets import router as markets_router
from src.api.risk import router as risk_router
from src.api.trade import router as trade_router

router = APIRouter(prefix="/api/v1")

router.include_router(markets_router)
router.include_router(macro_router)
router.include_router(risk_router)
router.include_router(trade_router)
router.include_router(briefing_router)
