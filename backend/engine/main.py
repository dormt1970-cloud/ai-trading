"""The bot process. It runs apart from the API and does not need an open browser.

Independent loops: obey commands, choose contracts, run the engines, read news, trade on
paper. Analysis runs in every state, because it only reads public data. Trades are paper
only: this repository contains no code that can send an order to an exchange.
"""
import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

from core.config import WYCKOFF_INTERVAL, settings
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from core.db import Analysis, AppSetting, News, Session, add_event, bot_row, init_db, load_universe, now, setting
from execution import Paper, begin_test
from market import universe
from market.bybit import INTERVALS, BybitPublic
from market.feed import MarketFeed
from news import SOURCES, Collector
from strategies import news as news_rules
from strategies import swing, wyckoff

log = logging.getLogger("engine")


STATE = dict(actual="stopped")


async def step() -> str:
    async with Session() as s:
        b = await bot_row(s, lock=True)
        if b.actual != b.desired:
            await add_event("info", "engine", "state_changed", f"{b.actual} -> {b.desired}", s=s)
            if b.desired == "running":
                await begin_test(s, time.time(), settings.test_days)
            b.actual = b.desired
        b.heartbeat = now()
        await s.commit()
        STATE["actual"] = b.actual
        return b.actual


class Scanner:
    def __init__(self, api: BybitPublic):
        self.api, self.pending = api, set()
        self.paper: Paper | None = None
        self.done: dict[tuple[str, str], int] = {}  # (engine, symbol) -> open time of the last candle analysed

    async def choose(self) -> None:
        old = await load_universe()
        rows, self.pending = await universe.scan(self.api, old, self.pending, settings.universe_size)
        before, after = {r["symbol"] for r in old}, {r["symbol"] for r in rows}
        async with Session() as s:
            await s.merge(AppSetting(key="universe", value=dict(rows=rows)))
            if before != after:
                await add_event("info", "scan", "contracts_changed", f"in: {', '.join(sorted(after - before)) or '-'} | out: {', '.join(sorted(before - after)) or '-'}", s=s)
            await s.commit()

    async def analyse(self) -> None:
        jobs = (("wyckoff", INTERVALS[WYCKOFF_INTERVAL], self._wyckoff), ("swing", INTERVALS["5"], self._swing))
        listed = [r["symbol"] for r in await load_universe()]
        # A coin that left the list but still has a position keeps being analysed.
        for sym in dict.fromkeys(listed + (await self.paper.open_symbols() if self.paper else [])):
            for name, size, run in jobs:
                # Give Bybit three seconds to publish the closed candle.
                if self.done.get((name, sym)) == int((time.time() - 3) // size) * size - size:
                    continue
                res = await run(sym)
                await self._store(name, sym, res)
                if res.candle_time is not None:
                    self.done[name, sym] = res.candle_time

    async def _wyckoff(self, sym: str):
        candles = await self.api.closed_klines(sym, WYCKOFF_INTERVAL, 400)
        return await asyncio.to_thread(wyckoff.analyze, candles, INTERVALS[WYCKOFF_INTERVAL], now=time.time())

    async def _swing(self, sym: str):
        got = await asyncio.gather(*(self.api.closed_klines(sym, f, 300) for f in swing.FRAMES))
        return await asyncio.to_thread(swing.analyze, dict(zip(swing.FRAMES, got)), now=time.time())

    @staticmethod
    async def _store(name: str, sym: str, res) -> None:
        async with Session() as s:
            old = await s.get(Analysis, (sym, name))
            was = old.result["direction"] if old else "NONE"
            await s.merge(Analysis(symbol=sym, engine=name, at=now(), result=res.as_dict()))
            if res.verdict.direction != was:
                await add_event("info", name, "signal_changed", f"{sym}: {was} -> {res.verdict.direction}", s=s)
            await s.commit()


async def forever(name: str, job, every: float, retry: float) -> None:
    """One loop failing never stops the others. A repeated error is stored once."""
    last = ""
    while True:
        try:
            await job()
            last, wait = "", every
        except Exception as e:
            log.exception("%s failed", name)
            msg, wait = str(e) or type(e).__name__, retry
            if msg != last:
                last = msg
                try:
                    await add_event("error", "engine", f"{name}_failed", msg)
                except Exception:
                    log.exception("could not store event")
        await asyncio.sleep(wait)


class Newsroom:
    def __init__(self, api: BybitPublic):
        self.collector = Collector(api)

    async def run(self) -> None:
        rows = await self.collector.collect()
        listed = await load_universe()
        bases = {r["symbol"]: r["base"] for r in listed}
        health, t = self.collector.health(), time.time()
        async with Session() as s:
            for r in rows:
                await s.execute(insert(News).values(
                    id=r["id"], at=datetime.fromtimestamp(r["time"], timezone.utc), source=r["source"], official=r["official"], trust=r["trust"], title=r["title"],
                    url=r["url"], score=news_rules.score(r["title"]), tags=[],
                ).on_conflict_do_nothing())
            await s.execute(delete(News).where(News.at < now() - timedelta(days=7)))
            await s.merge(AppSetting(key="news_sources", value=dict(rows=health)))
            recent = list((await s.execute(select(News).where(News.at > now() - timedelta(hours=news_rules.MAX_AGE_H)))).scalars())
            names = list(bases.values())
            for n in recent:  # the list of coins changes, so tags are refreshed
                found = news_rules.tags(n.title, names)
                if found != n.tags:
                    n.tags = found
            items = [dict(title=n.title, source=n.source, trust=n.trust, official=n.official, time=n.at.timestamp(), score=n.score, tags=n.tags) for n in recent]
            await s.commit()
        for sym, base in bases.items():
            await Scanner._store("news", sym, news_rules.analyze(base, items, sum(h["ok"] for h in health), t))


class Trader:
    """Feeds real prices to the paper books and watches that nothing is out of order."""

    def __init__(self, api: BybitPublic, scanner: Scanner):
        self.feed = MarketFeed(api, settings.bybit_ws_url, self._symbols, settings.stale_after_s, add_event)
        self.paper = Paper(api, self._quote)
        scanner.paper = self.paper

    async def _symbols(self) -> list[dict]:
        rows = await load_universe()
        have = {r["symbol"] for r in rows}
        return rows + [dict(symbol=x, score=0) for x in await self.paper.open_symbols() if x not in have]

    def _quote(self, sym: str) -> dict | None:
        r = self.feed.rows.get(sym)
        if not r or not all(k in r for k in ("bid", "ask", "last", "seen")):
            return None
        return dict(bid=r["bid"], ask=r["ask"], last=r["last"], at=r["seen"])

    async def run(self) -> None:
        async with Session() as s:
            test = await setting(s, "test")
        over = bool(test) and time.time() > test["started"] + test["days"] * 86400
        await self.paper.cycle(STATE["actual"], bool(test) and not over and self.feed.status()["state"] == "live")


async def note_downtime() -> None:
    """The 30 days count honestly: time without a running bot is recorded."""
    async with Session() as s:
        b, test = await bot_row(s), await setting(s, "test")
        if test and b.heartbeat and (away := (now() - b.heartbeat).total_seconds()) > 15:
            await s.merge(AppSetting(key="test", value=test | dict(offline=test["offline"] + away)))
            await add_event("warn", "engine", "was_offline", f"{away / 60:.0f} minutes", s=s)
            await s.commit()


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    await init_db()
    await note_downtime()
    await add_event("info", "engine", "engine_started")
    api = BybitPublic(settings.bybit_rest_url)
    scanner = Scanner(api)
    trader, newsroom = Trader(api, scanner), Newsroom(api)
    trader.feed.start()
    await asyncio.gather(
        forever("command", step, 1, 1),
        forever("scan", scanner.choose, settings.universe_refresh_s, 15),
        forever("analysis", scanner.analyse, 5, 15),
        forever("news", newsroom.run, min(60, *(x.every for x in SOURCES)), 30),
        forever("paper", trader.run, 1, 2),
    )


if __name__ == "__main__":
    asyncio.run(main())
