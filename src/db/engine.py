"""Async SQLAlchemy engine, session factory, and lifecycle helpers."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    # aiosqlite requires check_same_thread=False via connect_args
    connect_args={"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {},
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def init_db() -> None:
    """Create all tables defined in the ORM metadata.

    Safe to call on every startup — uses CREATE TABLE IF NOT EXISTS semantics
    via ``checkfirst=True`` (the default for ``create_all``).
    """
    # Import here to guarantee models are registered on the metadata before
    # create_all is called, even if models.py has not been imported elsewhere.
    from src.db.models import Base  # noqa: PLC0415

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Async context manager that yields a database session.

    Intended for non-FastAPI callers (CLI scripts, background services).
    For FastAPI route dependencies use :func:`get_session_dep` instead.

    Example::

        async with get_session() as session:
            result = await session.execute(select(MarketSnapshot))
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_session_dep() -> AsyncGenerator[AsyncSession, None]:
    """Async generator for use as a FastAPI ``Depends`` target.

    FastAPI requires a plain async generator (not an ``@asynccontextmanager``
    decorated function) so it can drive the generator protocol itself.

    Example::

        @router.get("/snapshots")
        async def list_snapshots(
            session: AsyncSession = Depends(get_session_dep),
        ):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
