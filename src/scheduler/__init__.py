"""Scheduler package for the Finance Tracker engine.

Public API::

    from src.scheduler import configure_scheduler

    scheduler = configure_scheduler()
    scheduler.start()
"""

from src.scheduler.jobs import configure_scheduler

__all__ = ["configure_scheduler"]
