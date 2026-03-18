"""APScheduler job definitions for the Finance Tracker engine.

All jobs are coroutines executed by an ``AsyncIOScheduler``.  The public
surface is :func:`configure_scheduler`, which returns a fully wired
scheduler ready to be started by the caller.

Cron reference (APScheduler CronTrigger fields)::

    second  minute  hour  day  month  day_of_week
    0       30      6     *    *      mon-fri        ← default SNAPSHOT_CRON

The ``snapshot_cron`` setting in :mod:`src.config` uses a 6-field
space-separated string (``"second minute hour day month dow"``).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from src.config import settings

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Job coroutines
# ---------------------------------------------------------------------------


async def _morning_briefing_job() -> None:
    """Generate and persist the daily morning briefing.

    Triggered by SNAPSHOT_CRON (default: 06:30 ET, weekdays).
    """
    log.info("scheduler: starting morning briefing job")
    try:
        from src.services import BriefingService  # noqa: PLC0415

        svc = BriefingService()
        briefing: dict[str, Any] = await svc.generate_daily_briefing()
        verdict = briefing.get("verdict", "UNKNOWN")
        risk_sev = (
            (briefing.get("risk") or {}).get("overall_risk", {}).get("severity")
            or (briefing.get("risk") or {}).get("overall", {}).get("severity")
            or "unknown"
        )
        log.info(
            "scheduler: morning briefing complete — verdict=%s risk=%s",
            verdict,
            risk_sev,
        )
    except Exception:  # noqa: BLE001
        log.exception("scheduler: morning briefing job failed")


async def _market_snapshot_job() -> None:
    """Capture a market snapshot during regular trading hours.

    Triggered every 15 minutes between 09:30 and 16:00 ET on weekdays.
    The market-hours gate is enforced by the CronTrigger schedule, but we
    add an in-process guard for clock-skew safety.
    """
    import zoneinfo  # noqa: PLC0415 — stdlib, deferred for clarity
    from datetime import datetime, timezone  # noqa: PLC0415

    tz = zoneinfo.ZoneInfo(settings.timezone)
    now_local = datetime.now(timezone.utc).astimezone(tz)

    # Gate: weekdays, 09:30–16:00
    if now_local.weekday() >= 5:
        log.debug("scheduler: market snapshot skipped — weekend")
        return
    market_open = now_local.replace(hour=9, minute=30, second=0, microsecond=0)
    market_close = now_local.replace(hour=16, minute=0, second=0, microsecond=0)
    if not (market_open <= now_local <= market_close):
        log.debug("scheduler: market snapshot skipped — outside market hours (%s)", now_local.time())
        return

    log.info("scheduler: starting market snapshot job")
    try:
        from src.services import MarketService  # noqa: PLC0415

        svc = MarketService()
        data = await svc.snapshot_markets()
        log.info("scheduler: market snapshot complete — %d keys", len(data))
    except Exception:  # noqa: BLE001
        log.exception("scheduler: market snapshot job failed")


async def _macro_update_job() -> None:
    """Refresh macro-economic indicators every 2 hours."""
    log.info("scheduler: starting macro update job")
    try:
        from src.services import MacroService  # noqa: PLC0415

        svc = MacroService()
        data = await svc.snapshot_macro()
        log.info("scheduler: macro update complete — %d keys", len(data))
    except Exception:  # noqa: BLE001
        log.exception("scheduler: macro update job failed")


# ---------------------------------------------------------------------------
# Synchronous wrappers (APScheduler calls these in the event loop)
# ---------------------------------------------------------------------------
# APScheduler 3.x with AsyncIOScheduler natively supports coroutine job
# functions — pass the coroutine function directly and it will be awaited.
# No sync wrapper needed; kept here as documentation only.


# ---------------------------------------------------------------------------
# Scheduler factory
# ---------------------------------------------------------------------------


def _parse_cron_trigger(cron_str: str, tz: str) -> CronTrigger:
    """Parse a 6-field cron string into a :class:`CronTrigger`.

    Field order: ``second minute hour day month day_of_week``

    Args:
        cron_str: Space-separated cron expression, e.g. ``"0 30 6 * * 1-5"``.
        tz: IANA timezone name for the trigger.

    Returns:
        Configured :class:`CronTrigger`.

    Raises:
        ValueError: If *cron_str* does not contain exactly 6 fields.
    """
    parts = cron_str.split()
    if len(parts) != 6:
        raise ValueError(
            f"snapshot_cron must have exactly 6 fields (got {len(parts)}): {cron_str!r}"
        )
    second, minute, hour, day, month, day_of_week = parts
    return CronTrigger(
        second=second,
        minute=minute,
        hour=hour,
        day=day,
        month=month,
        day_of_week=day_of_week,
        timezone=tz,
    )


def configure_scheduler() -> AsyncIOScheduler:
    """Create and return a fully configured :class:`AsyncIOScheduler`.

    The scheduler is **not** started — the caller is responsible for calling
    ``scheduler.start()`` and ``scheduler.shutdown()`` (or using it as an
    async context manager on APScheduler 4+).

    Returns:
        A configured :class:`AsyncIOScheduler` with all jobs registered.

    Example::

        scheduler = configure_scheduler()
        scheduler.start()
        # … run event loop …
        scheduler.shutdown()
    """
    tz = settings.timezone

    scheduler = AsyncIOScheduler(timezone=tz)

    # ------------------------------------------------------------------
    # Job 1: Morning briefing — driven by SNAPSHOT_CRON
    # ------------------------------------------------------------------
    try:
        briefing_trigger = _parse_cron_trigger(settings.snapshot_cron, tz)
    except ValueError:
        log.warning(
            "scheduler: invalid snapshot_cron %r — falling back to 06:30 ET weekdays",
            settings.snapshot_cron,
        )
        briefing_trigger = CronTrigger(
            hour=6, minute=30, second=0, day_of_week="mon-fri", timezone=tz
        )

    scheduler.add_job(
        _morning_briefing_job,
        trigger=briefing_trigger,
        id="morning_briefing",
        name="Morning Briefing",
        replace_existing=True,
        misfire_grace_time=300,  # 5-minute grace window
    )

    # ------------------------------------------------------------------
    # Job 2: Market snapshot — every 15 min, 09:30–16:00 ET, weekdays
    # ------------------------------------------------------------------
    scheduler.add_job(
        _market_snapshot_job,
        trigger=CronTrigger(
            minute="*/15",
            hour="9-16",
            day_of_week="mon-fri",
            timezone=tz,
        ),
        id="market_snapshot",
        name="Market Snapshot",
        replace_existing=True,
        misfire_grace_time=120,
    )

    # ------------------------------------------------------------------
    # Job 3: Macro update — every 2 hours
    # ------------------------------------------------------------------
    scheduler.add_job(
        _macro_update_job,
        trigger=IntervalTrigger(hours=2, timezone=tz),
        id="macro_update",
        name="Macro Update",
        replace_existing=True,
        misfire_grace_time=600,
    )

    log.info(
        "scheduler: configured %d job(s) — timezone=%s",
        len(scheduler.get_jobs()),
        tz,
    )
    return scheduler
