"""Paper trading on real public prices. No exchange account, no API key, no order leaves this server.

Four books trade side by side, each with its own 1,000 USDT:
  strict   the specified rule: Wyckoff, Swing and News must agree
  no_news, wyckoff, swing   comparisons, to show what each engine adds and to collect enough trades
"""
import logging
import time

from sqlalchemy import select

from core.db import AppSetting, Equity, Position, Session, add_event, load_analyses, setting
from core.schemas import RiskSettings
from market.bybit import BybitPublic
from risk import MAKER, SLIPPAGE, TAKER, Refused, floor_step, plan, trail
from strategies import Direction, Verdict, decide

log = logging.getLogger("paper")
BOOKS = {"strict": ("wyckoff", "swing", "news"), "no_news": ("wyckoff", "swing"), "wyckoff": ("wyckoff",), "swing": ("swing",)}
CAPITAL = 1000.0
LIMIT_TTL = 180       # seconds a limit order waits
MAX_RUN = 0.25        # market entry only if the price ran less than this share of the stop distance
GAP = 90              # seconds without a price check after which history is replayed
FRESH_QUOTE = 20


def sgn(side: str) -> int:
    return 1 if side == "LONG" else -1


def live_value(p: Position, last: float) -> float:
    """Result so far of an open position, net of what it has paid."""
    return (last - p.entry) * p.qty * sgn(p.side) - p.fees - p.funding


def stop_risk(p: Position) -> float:
    """What closing at the current stop would still lose."""
    if p.status == "pending":
        return p.risk
    return max(0.0, (p.entry - p.stop) * p.qty * sgn(p.side) + p.stop * p.qty * (TAKER + SLIPPAGE))


def signal_for(book: str, sym: str, found: dict) -> tuple[Direction, str, float] | None:
    """(side, signal key, stop) when all engines of the book agree."""
    got = [found[e].get(sym) for e in BOOKS[book]]
    if not all(got):
        return None
    side = decide([Verdict(e, Direction(r["direction"]), r["reliable"], "") for e, r in zip(BOOKS[book], got)], BOOKS[book])
    if side == Direction.NONE:
        return None
    if "wyckoff" in BOOKS[book]:
        r = found["wyckoff"][sym]
        return side, f"w{r['events'][-1]['time']}{side}", r["invalidation"] - sgn(side) * .2 * r["atr"]
    r = found["swing"][sym]
    return side, f"s{r['level']:.6g}{side}", r["level"] - sgn(side) * r["atr"]


class Paper:
    """`quote(symbol)` returns a dict with bid, ask, last and at (unix time), or None."""

    def __init__(self, api: BybitPublic, quote, clock=time.time):
        self.api, self.quote, self.now = api, quote, clock
        self._refused: dict[tuple, str] = {}
        self._last_slot = 0
        self._funding_at = 0.0

    def _fresh(self, sym: str) -> dict | None:
        q = self.quote(sym)
        return q if q and self.now() - q["at"] <= FRESH_QUOTE and 0 < q["bid"] <= q["ask"] else None

    async def open_symbols(self) -> list[str]:
        async with Session() as s:
            return list((await s.execute(select(Position.symbol).where(Position.status.in_(("pending", "open"))).distinct())).scalars())

    # ---- one pass, called every second ----
    async def cycle(self, state: str, may_enter: bool) -> None:
        async with Session() as s:
            rows = list((await s.execute(select(Position).where(Position.status.in_(("pending", "open"))).with_for_update())).scalars())
            t = self.now()
            settle = t - self._funding_at > 60
            for p in rows:
                if p.status == "pending":
                    await self._pending(s, p, state, may_enter)
                else:
                    await self._open(s, p, state, settle)
            if settle:
                self._funding_at = t
            await s.commit()
            if state == "running" and may_enter:
                await self._enter(s)
                await s.commit()
            await self._snapshot(s)

    # ---- positions ----
    async def _open(self, s, p: Position, state: str, settle: bool) -> None:
        t = self.now()
        if t - p.checked > GAP:
            await self._replay(s, p)
            if p.status != "open":
                return
        q = self._fresh(p.symbol)
        if q is None:
            return
        d = sgn(p.side)
        near = q["bid"] if d > 0 else q["ask"]  # the price at which this position could be closed now
        if (q["last"] - p.stop) * d <= 0:
            await self._close(s, p, min(p.stop * d, near * d) * d, t, "trailing_stop" if p.stop != p.first_stop else "stop_loss")
            return
        if state == "emergency":
            await self._close(s, p, near, t, "emergency")
            return
        if t - p.opened > 3600:
            swing = (await load_analyses(s, [p.symbol]))["swing"].get(p.symbol) if settle else None
            if swing and swing["reliable"] and swing["frames"].get("60") in (("bear", "turning_bear") if d > 0 else ("bull", "turning_bull")):
                await self._close(s, p, near, t, "structure_change")
                return
        p.extreme = max(p.extreme * d, q["last"] * d) * d
        new = trail(p.side, p.entry, p.first_stop, p.stop, p.extreme)
        if new != p.stop:
            p.stop = new
        if t - p.checked > 15:
            p.checked = t
        if settle:
            await self._fund(s, p, t)

    async def _replay(self, s, p: Position) -> None:
        """The bot was off or blind. Walk through the real candles it missed, worst case first."""
        t, d = self.now(), sgn(p.side)
        away = t - p.checked
        iv, sec = ("1", 60) if away < 55_000 else ("5", 300) if away < 280_000 else ("60", 3600)
        candles = await self.api.klines(p.symbol, iv, 1000)
        since = max(p.checked, p.opened + 60)
        for k in candles:
            if k["time"] + sec <= since:
                continue
            worst, best = (k["low"], k["high"]) if d > 0 else (k["high"], k["low"])
            if (worst - p.stop) * d <= 0:
                await self._close(s, p, min(p.stop * d, k["open"] * d) * d, k["time"] + sec, "stop_while_offline")
                return
            p.extreme = max(p.extreme * d, best * d) * d
            p.stop = trail(p.side, p.entry, p.first_stop, p.stop, p.extreme)
        p.checked = t
        await add_event("warn", "paper", "gap_replayed", f"{p.book} {p.symbol}: {away / 60:.0f} min", s=s)

    async def _fund(self, s, p: Position, until: float) -> None:
        for at, rate in await self.api.funding(p.symbol, int(p.funded * 1000), int(until * 1000)):
            q = self.quote(p.symbol)
            price = q["last"] if q else p.entry
            p.funding += p.qty * price * rate * sgn(p.side)  # a positive rate: longs pay shorts
            p.funded = at / 1000

    async def _close(self, s, p: Position, price: float, at: float, reason: str) -> None:
        try:
            await self._fund(s, p, at)
        except Exception as e:  # never keep a position open because funding could not be read
            await add_event("warn", "paper", "funding_unknown", f"{p.symbol}: {e}", s=s)
        d = sgn(p.side)
        p.exit = price * (1 - d * SLIPPAGE)
        p.fees += p.exit * p.qty * TAKER
        p.pnl = live_value(p, p.exit)
        p.status, p.closed, p.reason = "closed", at, reason
        await add_event("info", "paper", "closed", f"{p.book} {p.side} {p.symbol} {p.pnl:+.2f} USDT, {reason}", s=s)

    # ---- orders ----
    async def _fill(self, s, p: Position, price: float, fee: float) -> None:
        t = self.now()
        p.entry = p.extreme = price
        p.fees = price * p.qty * fee
        p.status, p.opened, p.checked, p.funded = "open", t, t, t
        await add_event("info", "paper", "opened", f"{p.book} {p.side} {p.symbol} at {price:.6g}, stop {p.stop:.6g}", s=s)

    async def _cancel(self, s, p: Position, reason: str) -> None:
        p.status, p.closed, p.reason = "cancelled", self.now(), reason
        await add_event("info", "paper", "cancelled", f"{p.book} {p.symbol}: {reason}", s=s)

    async def _pending(self, s, p: Position, state: str, may_enter: bool) -> None:
        t, d = self.now(), sgn(p.side)
        if state != "running" or not may_enter:
            return await self._cancel(s, p, "bot_not_running")
        if t - p.checked > GAP:
            return await self._cancel(s, p, "bot_was_offline")
        q = self._fresh(p.symbol)
        if q is None:
            return
        p.checked = t
        if (q["last"] - p.stop) * d <= 0:
            return await self._cancel(s, p, "stop_reached_first")
        far = q["ask"] if d > 0 else q["bid"]
        if (far - p.limit) * d <= 0:  # the other side of the book reached our price
            return await self._fill(s, p, p.limit, MAKER)
        if t - p.created < LIMIT_TTL:
            return
        again = signal_for(p.book, p.symbol, await load_analyses(s, [p.symbol]))
        if not again or again[0] != p.side:
            return await self._cancel(s, p, "signal_gone")
        price = far * (1 + d * SLIPPAGE)
        if (price - p.limit) * d > MAX_RUN * abs(p.limit - p.first_stop):
            return await self._cancel(s, p, "price_ran_away")
        # The worse price must still respect the planned risk.
        rules = RiskSettings(**(await setting(s, "risk") or {}))
        loss = p.qty * ((price - p.stop) * d + (price + p.stop) * (TAKER + SLIPPAGE))
        if loss > rules.risk_per_trade_usdt:
            universe = {r["symbol"]: r for r in (await setting(s, "universe") or dict(rows=[]))["rows"]}
            if p.symbol not in universe:
                return await self._cancel(s, p, "left_the_list")
            p.qty = floor_step(p.qty * rules.risk_per_trade_usdt / loss, universe[p.symbol]["lot"]["step"])
            if p.qty < float(universe[p.symbol]["lot"]["min"]):
                return await self._cancel(s, p, "below_exchange_minimum")
            p.risk, p.margin = rules.risk_per_trade_usdt, p.qty * price / p.leverage
        await self._fill(s, p, price, TAKER)

    async def _enter(self, s) -> None:
        rows = {r["symbol"]: r for r in (await setting(s, "universe") or dict(rows=[]))["rows"]}
        found = await load_analyses(s, rows)
        rules = RiskSettings(**(await setting(s, "risk") or {}))
        for book in BOOKS:
            for sym, row in rows.items():
                sig = signal_for(book, sym, found)
                q = self._fresh(sym) if sig and "lot" in row else None
                if not q:
                    continue
                side, key, stop = sig
                if (await s.execute(select(Position.id).where(Position.book == book, Position.symbol == sym, (Position.signal == key) | Position.status.in_(("pending", "open"))))).first():
                    continue
                held = list((await s.execute(select(Position).where(Position.book == book, Position.status.in_(("pending", "open"))))).scalars())
                price = q["bid"] if side == "LONG" else q["ask"]
                try:
                    x = plan(side, price, stop, await self.equity(s, book), rules, row["lot"], [dict(side=h.side, margin=h.margin, risk=stop_risk(h)) for h in held])
                except Refused as e:
                    if self._refused.get((book, sym, key)) != str(e):  # log a refusal once
                        self._refused[book, sym, key] = str(e)
                        await add_event("info", "risk", "refused", f"{book} {side} {sym}: {e}", s=s)
                    continue
                t = self.now()
                engines = {e: dict(direction=found[e][sym]["direction"], met=found[e][sym]["met"], reason=found[e][sym]["reason"]) if sym in found[e] else None for e in found}
                engines["market"] = (found["swing"].get(sym) or {}).get("frames", {}).get("240", "unknown")
                s.add(Position(book=book, symbol=sym, side=str(side), status="pending", signal=key, created=t, checked=t, funded=t, qty=x.qty, leverage=x.leverage, margin=x.margin,
                               risk=x.risk, limit=price, first_stop=stop, stop=stop, extreme=price, fees=0, funding=0, engines=engines))
                await s.flush()

    # ---- money ----
    async def equity(self, s, book: str) -> float:
        total = CAPITAL
        for p in (await s.execute(select(Position).where(Position.book == book, Position.status.in_(("open", "closed"))))).scalars():
            if p.status == "closed":
                total += p.pnl
            else:
                q = self.quote(p.symbol)
                total += live_value(p, q["last"] if q else p.entry)
        return total

    async def _snapshot(self, s) -> None:
        """Equity every 15 minutes, for the curve and the drawdown."""
        slot = int(self.now() // 900 * 900)
        if slot == self._last_slot or not await setting(s, "test"):
            return
        for book in BOOKS:
            await s.merge(Equity(book=book, at=slot, value=await self.equity(s, book)))
        await s.commit()
        self._last_slot = slot


async def begin_test(s, now: float, days: int) -> dict:
    """The clock starts at the first Start and never restarts by itself."""
    test = await setting(s, "test")
    if test is None:
        test = dict(started=now, days=days, offline=0.0)
        await s.merge(AppSetting(key="test", value=test))
        await add_event("info", "paper", "test_started", f"{days} days", s=s)
    return test
