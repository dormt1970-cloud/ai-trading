"""The paper books against a real PostgreSQL, with a clock and prices that the test controls."""
import os

import pytest
from sqlalchemy import select

from core.db import Analysis, AppSetting, Base, Position, Session, engine, init_db, now
from execution import Paper, begin_test
from market.bybit import BybitError

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL is not set")


class World:
    def __init__(self):
        import time
        self.t, self.price, self.candles, self.rates, self.down = time.time(), 100.0, [], [], False
        self.paper = Paper(self, self.quote, lambda: self.t)

    def quote(self, sym):
        return dict(bid=self.price - .01, ask=self.price + .01, last=self.price, at=self.t)

    async def klines(self, *_):
        if self.down:
            raise BybitError("down")
        return self.candles

    async def funding(self, sym, a, b):
        return [(t, r) for t, r in self.rates if a < t <= b]

    async def go(self, price=None, seconds=1, state="running", ok=True):
        self.t += seconds
        self.price = price or self.price
        await self.paper.cycle(state, ok)

    async def rows(self, book="swing"):
        async with Session() as s:
            return list((await s.execute(select(Position).where(Position.book == book).order_by(Position.id))).scalars())

    async def signal(self, side="LONG", level=98.0, frame="bull"):
        async with Session() as s:
            import time
            await s.merge(Analysis(symbol="AUSDT", engine="swing", at=now(), result=dict(direction=side, reliable=True, level=level, atr=1.0, met=[], reason="", candle_time=time.time(), frames={"60": frame, "240": "bull"})))
            await s.commit()


@pytest.fixture
async def w():
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
    await init_db()
    world = World()
    async with Session() as s:
        await s.merge(AppSetting(key="universe", value=dict(rows=[dict(symbol="AUSDT", lot=dict(step="0.001", min="0.001", max="1000", notional="5"))])))
        await begin_test(s, world.t, 30)
        await s.commit()
    await world.signal()
    yield world
    await engine.dispose()


async def opened(w):
    await w.go()
    await w.go(99.97)
    p = (await w.rows())[0]
    assert p.status == "open" and p.entry == pytest.approx(99.99)
    return p


async def test_limit_waits_then_fills_once(w):
    await w.go()
    assert [p.status for p in await w.rows()] == ["pending"]
    await w.go()
    assert (await w.rows())[0].status == "pending"  # the ask has not come down to the limit
    await w.go(99.97)
    await w.go()
    rows = await w.rows()
    assert [p.status for p in rows] == ["open"] and rows[0].stop == 97 and rows[0].fees == pytest.approx(rows[0].entry * rows[0].qty * .0002)


async def test_stop_costs_about_the_planned_risk_and_the_signal_is_used_up(w):
    await opened(w)
    await w.go(96.95)
    p = (await w.rows())[0]
    assert (p.status, p.reason) == ("closed", "stop_loss") and -5.2 < p.pnl < -4.5
    await w.go(100)
    assert len(await w.rows()) == 1


async def test_trailing_stop_locks_in_profit(w):
    await opened(w)
    for price in (103.5, 108, 106):
        await w.go(price)
    assert (await w.rows())[0].stop == pytest.approx(108 - 2.99)
    await w.go(104.9)
    p = (await w.rows())[0]
    assert p.reason == "trailing_stop" and p.pnl > 0


async def test_unfilled_limit_becomes_market_only_nearby(w):
    await w.go()
    await w.go(100.3, 181)
    assert (await w.rows())[0].status == "cancelled"  # a pause longer than the gap limit
    await w.signal(level=98.1)
    await w.go()
    for _ in range(4):
        await w.go(100.5, 50)
    p = (await w.rows())[1]
    assert p.status == "open" and p.entry > 100.5
    assert p.qty * ((p.entry - p.stop) + (p.entry + p.stop) * .00085) <= 5.001


async def test_price_that_ran_away_is_not_chased(w):
    await w.go()
    for _ in range(4):
        await w.go(102, 50)
    assert (await w.rows())[0].reason == "price_ran_away"


async def test_signal_that_vanished_cancels_the_order(w):
    await w.go()
    await w.signal("NONE")
    for _ in range(4):
        await w.go(100.1, 50)
    assert (await w.rows())[0].reason == "signal_gone"


async def test_stop_hit_while_the_bot_was_off(w):
    p = await opened(w)
    base = int(w.t // 60 * 60) + 120
    w.candles = [dict(time=base, open=100, high=100, low=99, close=99), dict(time=base + 60, open=95, high=99, low=94, close=99)]
    await w.go(105, 3600)
    p = (await w.rows())[0]
    assert p.reason == "stop_while_offline" and p.exit == pytest.approx(95 * .9997)  # gapped through: the open, not the stop


async def test_no_guess_when_the_missing_prices_cannot_be_read(w):
    await opened(w)
    w.down = True
    with pytest.raises(BybitError):
        await w.go(90, 3600)
    assert (await w.rows())[0].status == "open"


async def test_funding_is_paid_by_longs_and_only_once(w):
    p = await opened(w)
    w.rates = [(int((w.t + 30) * 1000), .001)]
    for _ in range(4):
        await w.go(100, 61)
    assert (await w.rows())[0].funding == pytest.approx(p.qty * 100 * .001)


async def test_structure_change_closes(w):
    await opened(w)
    for _ in range(61):
        await w.go(100.5, 60)
    assert (await w.rows())[0].status == "open"
    await w.signal(frame="turning_bear")
    await w.go(100.5, 61)
    assert (await w.rows())[0].reason == "structure_change"


async def test_pause_blocks_entries_but_protects_positions(w):
    await w.go(state="paused")
    assert await w.rows() == []
    await opened(w)
    await w.go(96, state="paused")
    assert (await w.rows())[0].reason == "stop_loss"


async def test_no_entry_without_live_prices_and_emergency_closes(w):
    await w.go(ok=False)
    assert await w.rows() == []
    await opened(w)
    await w.go(state="emergency")
    assert (await w.rows())[0].reason == "emergency"


async def test_only_books_whose_engines_agree_trade(w):
    await opened(w)
    assert [len(await w.rows(b)) for b in ("strict", "no_news", "wyckoff")] == [0, 0, 0]
