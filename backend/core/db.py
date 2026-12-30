import asyncio
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Index, String, UniqueConstraint, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from core.config import settings

log = logging.getLogger("db")
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class BotState(Base):
    """One row (id=1). The API writes `desired`, the engine process writes the rest."""

    __tablename__ = "bot_state"
    id: Mapped[int] = mapped_column(primary_key=True)
    desired: Mapped[str] = mapped_column(String(16), default="stopped")
    actual: Mapped[str] = mapped_column(String(16), default="stopped")
    heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class Analysis(Base):
    """Latest result of one engine for one contract."""

    __tablename__ = "analysis"
    symbol: Mapped[str] = mapped_column(String(40), primary_key=True)
    engine: Mapped[str] = mapped_column(String(16), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict] = mapped_column(JSON)


class News(Base):
    __tablename__ = "news"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[str] = mapped_column(String(40))
    official: Mapped[bool] = mapped_column(Boolean)
    trust: Mapped[float]
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(500))
    score: Mapped[float]
    tags: Mapped[list] = mapped_column(JSON)


class Position(Base):
    """A paper order and the position it becomes. `book` is one of execution.BOOKS."""

    __tablename__ = "positions"
    __table_args__ = (
        # The database itself refuses a second live position per coin, and a second trade on one signal.
        Index("one_live_position", "book", "symbol", unique=True, postgresql_where=text("status IN ('pending','open')")),
        UniqueConstraint("book", "symbol", "signal"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    book: Mapped[str] = mapped_column(String(16), index=True)
    symbol: Mapped[str] = mapped_column(String(40))
    side: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(12), index=True)
    signal: Mapped[str] = mapped_column(String(60))
    created: Mapped[float]
    opened: Mapped[float | None]
    closed: Mapped[float | None]
    checked: Mapped[float]           # last moment at which the price was compared with the stop
    funded: Mapped[float]            # funding is settled up to here
    qty: Mapped[float]
    leverage: Mapped[int]
    margin: Mapped[float]
    risk: Mapped[float]
    limit: Mapped[float] = mapped_column("limit_price")
    entry: Mapped[float | None]
    exit: Mapped[float | None] = mapped_column("exit_price")
    first_stop: Mapped[float]
    stop: Mapped[float]
    extreme: Mapped[float]
    fees: Mapped[float] = mapped_column(default=0)
    funding: Mapped[float] = mapped_column(default=0)
    pnl: Mapped[float | None]        # net of fees and funding
    reason: Mapped[str | None] = mapped_column(String(40))
    engines: Mapped[dict] = mapped_column(JSON)


class Equity(Base):
    __tablename__ = "equity"
    book: Mapped[str] = mapped_column(String(16), primary_key=True)
    at: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[float]


class Event(Base):
    """Audit log: commands, settings changes, connection problems."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    level: Mapped[str] = mapped_column(String(8))
    source: Mapped[str] = mapped_column(String(16))
    code: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(300), default="")


async def init_db(attempts: int = 30) -> None:
    for i in range(attempts):
        try:
            async with engine.begin() as c:
                # API and engine start together: the lock lets one of them create the tables.
                await c.execute(text("SELECT pg_advisory_xact_lock(727272)"))
                await c.run_sync(Base.metadata.create_all)
                await c.execute(
                    text(
                        "INSERT INTO bot_state (id, desired, actual) VALUES (1,'stopped','stopped')"
                        " ON CONFLICT DO NOTHING"
                    )
                )
            return
        except Exception as e:
            if i == attempts - 1:
                raise
            log.warning("database not ready (%s), retrying", type(e).__name__)
            await asyncio.sleep(1)


async def add_event(level: str, source: str, code: str, detail: str = "", s: AsyncSession | None = None) -> None:
    row = Event(level=level, source=source, code=code, detail=detail[:300])
    if s is not None:
        s.add(row)
        return
    async with Session() as own:
        own.add(row)
        await own.commit()


async def bot_row(s: AsyncSession, lock: bool = False) -> BotState:
    q = select(BotState).where(BotState.id == 1)
    return (await s.execute(q.with_for_update() if lock else q)).scalar_one()


async def load_universe() -> list[dict]:
    async with Session() as s:
        row = await s.get(AppSetting, "universe")
    return row.value["rows"] if row else []


# Seconds since the data behind a result. Older than this, the result does not count.
MAX_AGE = dict(wyckoff=9000, swing=1200, news=1800)


async def load_analyses(s: AsyncSession, symbols) -> dict[str, dict[str, dict]]:
    rows = (await s.execute(select(Analysis).where(Analysis.engine.in_(MAX_AGE), Analysis.symbol.in_(symbols)))).scalars()
    out: dict[str, dict[str, dict]] = {name: {} for name in MAX_AGE}
    for row in rows:
        r = row.result
        if r["candle_time"] is None or time.time() - r["candle_time"] > MAX_AGE[row.engine]:
            r = r | dict(direction="NONE", reliable=False, reason="old_candles")
        out[row.engine][row.symbol] = r
    return out


async def setting(s: AsyncSession, key: str) -> dict | None:
    row = await s.get(AppSetting, key)
    return row.value if row else None
