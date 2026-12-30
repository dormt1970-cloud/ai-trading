"""The bot inside a web page. Runs in Pyodide with the server's own engines, risk rules and
statistics. Only storage differs: memory plus the browser's local storage instead of
PostgreSQL. No news engine, because news sites do not let a web page read their feeds.
"""
import asyncio
import json
import time
from types import SimpleNamespace as NS

import fast
from execution_stats import report
from market import universe
from market.base import INTERVALS, BybitError
from risk import MAKER, SLIPPAGE, TAKER, Refused, floor_step, plan, trail
from strategies import Direction, swing, wyckoff
from strategies.books import BOOKS, CAPITAL, FRESH_QUOTE, GAP, LIMIT_TTL, MAX_RUN, live_value, sgn, stop_risk
from strategies.books import signal_for as full_signal

ACCOUNTS = ("no_news", "wyckoff", "swing", "fast")
LIMITS = dict(risk_per_trade_usdt=(0.1, 5), max_open_positions=(1, 3), max_leverage=(1, 5), max_margin_pct=(0.1, 12))
AGE = dict(wyckoff=9000, swing=1200, fast=660)
now = time.time


def signal_for(book, sym, found):
    if book != "fast":
        return full_signal(book, sym, found)
    r = found["fast"].get(sym)
    if not r or not r["reliable"] or r["direction"] == "NONE":
        return None
    return Direction(r["direction"]), f"f{r['candle_time']}{r['direction']}", r["stop"]


class Api:
    """Public prices. `ask` is a JavaScript function that answers in Bybit's format, whatever the exchange."""

    def __init__(self, ask):
        self.ask = ask

    async def _get(self, what: str, **kw):
        out = json.loads(await self.ask(what, json.dumps(kw)))
        if "error" in out:
            raise BybitError(out["error"])
        return out["data"]

    async def instruments(self):
        return await self._get("instruments")

    async def tickers(self):
        return await self._get("tickers")

    async def orderbook(self, symbol):
        return await self._get("orderbook", symbol=symbol)

    async def klines(self, symbol, interval, limit):
        rows = await self._get("klines", symbol=symbol, interval=interval, limit=limit)
        return sorted((dict(time=int(r[0]) // 1000, open=float(r[1]), high=float(r[2]), low=float(r[3]), close=float(r[4]), volume=float(r[5])) for r in rows), key=lambda k: k["time"])

    async def closed_klines(self, symbol, interval, limit):
        return [k for k in await self.klines(symbol, interval, limit) if k["time"] + INTERVALS[interval] <= now()]

    async def funding(self, symbol, start_ms, end_ms):
        rows = await self._get("funding", symbol=symbol, start=start_ms, end=end_ms)
        return sorted((int(t), float(r)) for t, r in rows if start_ms < int(t) <= end_ms)


class Bot:
    def __init__(self, ask, quotes, follow, save, saved: str = ""):
        """quotes() -> JSON of the newest prices; follow(json) names the symbols to stream; save(json) stores the state."""
        self.api, self._quotes, self._follow, self._save = Api(ask), quotes, follow, save
        s = json.loads(saved) if saved else {}
        self.state = s.get("state", "running")
        self.rules = NS(**s.get("rules", dict(risk_per_trade_usdt=5, max_open_positions=3, max_leverage=5, max_margin_pct=12)))
        self.positions = [NS(**p) for p in s.get("positions", [])]
        self.events, self.curves, self.rows, self.next_id = s.get("events", []), {b: s.get("curves", {}).get(b, []) for b in ACCOUNTS}, s.get("rows", []), s.get("next_id", 1)
        self.found = dict(wyckoff={}, swing={}, fast={})
        self.done, self.pending, self.refused = {}, set(), {}
        self.prices, self.funding_at, self.errors, self.dirty = {}, 0.0, {}, False
        self.event("info", "page_opened")

    # ---- storage ----
    def event(self, level, code, detail=""):
        self.events = [dict(id=self.next_id, at=now(), level=level, source="page", code=code, detail=detail), *self.events[:99]]
        self.next_id += 1
        self.dirty = True

    def store(self):
        live = [p for p in self.positions if p.status in ("open", "pending")]
        past = [p for p in self.positions if p.status not in ("open", "pending")][-400:]
        self._save(json.dumps(dict(state=self.state, rules=vars(self.rules), positions=[vars(p) for p in past + live], events=self.events, curves=self.curves, rows=self.rows, next_id=self.next_id)))
        self.dirty = False

    # ---- market ----
    def live(self):
        return [p for p in self.positions if p.status in ("open", "pending")]

    def quote(self, sym):
        q = self.prices.get(sym)
        return q if q and q["bid"] and now() - q["at"] <= FRESH_QUOTE and 0 < q["bid"] <= q["ask"] else None

    def follow(self):
        self._follow(json.dumps(list(dict.fromkeys([r["symbol"] for r in self.rows] + [p.symbol for p in self.live()]))))

    async def choose(self):
        old = {r["symbol"] for r in self.rows}
        self.rows, self.pending = await universe.scan(self.api, self.rows, self.pending)
        new = {r["symbol"] for r in self.rows}
        if old != new:
            self.event("info", "contracts_changed", f"in: {', '.join(sorted(new - old)) or '-'} | out: {', '.join(sorted(old - new)) or '-'}")
        self.follow()

    async def analyse(self):
        for sym in dict.fromkeys([r["symbol"] for r in self.rows] + [p.symbol for p in self.live()]):
            for name, size in (("wyckoff", 3600), ("swing", 300)):
                if self.done.get((name, sym)) == int((now() - 3) // size) * size - size:
                    continue
                if name == "wyckoff":
                    res = wyckoff.analyze(await self.api.closed_klines(sym, "60", 300), 3600, now=now())
                else:
                    got = [await self.api.closed_klines(sym, f, 300) for f in swing.FRAMES]
                    rows = dict(zip(swing.FRAMES, got))
                    res = swing.analyze(rows, now=now())
                    self.found["fast"][sym] = fast.analyze(rows["5"], rows["15"])
                was = self.found[name].get(sym, {}).get("direction", "NONE")
                self.found[name][sym] = res.as_dict()
                if res.verdict.direction != was:
                    self.event("info", "signal_changed", f"{name} {sym}: {was} -> {res.verdict.direction}")
                if res.candle_time is not None:
                    self.done[name, sym] = res.candle_time
                await asyncio.sleep(0)

    def fresh_found(self):
        out = {}
        for name, rows in self.found.items():
            out[name] = {s: r if r["candle_time"] and now() - r["candle_time"] <= AGE[name] else r | dict(direction="NONE", reliable=False, reason="old_candles") for s, r in rows.items()}
        return out

    # ---- the paper accounts: the same steps as execution/ on the server ----
    async def cycle(self):
        self.prices = json.loads(self._quotes())
        settle = now() - self.funding_at > 60
        for p in self.live():
            await (self._pending(p) if p.status == "pending" else self._open(p, settle))
        if settle:
            self.funding_at = now()
        if self.state == "running":
            self._enter()
        slot = int(now() // 300 * 300)
        for b in ACCOUNTS:
            c = self.curves[b]
            if not c or c[-1][0] != slot:
                c.append([slot, self.equity(b)])
                self.curves[b] = c[-600:]
                self.dirty = True
        if self.dirty:
            self.store()

    async def _open(self, p, settle):
        t = now()
        if t - p.checked > GAP:
            await self._replay(p)
            if p.status != "open":
                return
        q = self.quote(p.symbol)
        if q is None:
            return
        d = sgn(p.side)
        near = q["bid"] if d > 0 else q["ask"]
        if (q["last"] - p.stop) * d <= 0:
            return await self._close(p, min(p.stop * d, near * d) * d, t, "trailing_stop" if p.stop != p.first_stop else "stop_loss")
        if self.state == "emergency":
            return await self._close(p, near, t, "emergency")
        if p.book == "fast" and t - p.opened > fast.HOLD:
            return await self._close(p, near, t, "time_exit")
        if t - p.opened > 3600:
            sw = self.fresh_found()["swing"].get(p.symbol)
            if sw and sw["reliable"] and sw["frames"].get("60") in (("bear", "turning_bear") if d > 0 else ("bull", "turning_bull")):
                return await self._close(p, near, t, "structure_change")
        p.extreme = max(p.extreme * d, q["last"] * d) * d
        new = trail(p.side, p.entry, p.first_stop, p.stop, p.extreme)
        if new != p.stop or t - p.checked > 15:
            p.stop, p.checked, self.dirty = new, t, True
        if settle:
            await self._fund(p, t)

    async def _replay(self, p):
        """The page was closed or asleep. Walk through the real candles it missed, worst case first."""
        t, d = now(), sgn(p.side)
        away = t - p.checked
        iv, sec = ("1", 60) if away < 16_000 else ("5", 300) if away < 85_000 else ("60", 3600)
        since = max(p.checked, p.opened + 60)
        for k in await self.api.klines(p.symbol, iv, 300):
            if k["time"] + sec <= since:
                continue
            worst, best = (k["low"], k["high"]) if d > 0 else (k["high"], k["low"])
            if (worst - p.stop) * d <= 0:
                return await self._close(p, min(p.stop * d, k["open"] * d) * d, k["time"] + sec, "stop_while_offline")
            p.extreme = max(p.extreme * d, best * d) * d
            p.stop = trail(p.side, p.entry, p.first_stop, p.stop, p.extreme)
        p.checked = t
        self.event("warn", "gap_replayed", f"{p.symbol}: {away / 60:.0f} min")

    async def _fund(self, p, until):
        for at, rate in await self.api.funding(p.symbol, int(p.funded * 1000), int(until * 1000)):
            q = self.prices.get(p.symbol)
            p.funding += p.qty * (q["last"] if q else p.entry) * rate * sgn(p.side)
            p.funded = at / 1000

    async def _close(self, p, price, at, reason):
        try:
            await self._fund(p, at)
        except Exception as e:
            self.event("warn", "funding_unknown", f"{p.symbol}: {e}")
        p.exit = price * (1 - sgn(p.side) * SLIPPAGE)
        p.fees += p.exit * p.qty * TAKER
        p.pnl = live_value(p, p.exit)
        p.status, p.closed, p.reason = "closed", at, reason
        self.event("info", "closed", f"{p.book} {p.side} {p.symbol} {p.pnl:+.2f} USDT, {reason}")

    def _fill(self, p, price, fee):
        p.entry = p.extreme = price
        p.fees = price * p.qty * fee
        p.status, p.opened, p.checked, p.funded = "open", now(), now(), now()
        self.event("info", "opened", f"{p.book} {p.side} {p.symbol} at {price:.6g}, stop {p.stop:.6g}")

    def _cancel(self, p, reason):
        p.status, p.closed, p.reason = "cancelled", now(), reason
        self.event("info", "cancelled", f"{p.book} {p.symbol}: {reason}")

    async def _pending(self, p):
        t, d = now(), sgn(p.side)
        if self.state != "running":
            return self._cancel(p, "bot_not_running")
        if t - p.checked > GAP:
            return self._cancel(p, "bot_was_offline")
        q = self.quote(p.symbol)
        if q is None:
            return
        p.checked = t
        if (q["last"] - p.stop) * d <= 0:
            return self._cancel(p, "stop_reached_first")
        far = q["ask"] if d > 0 else q["bid"]
        if (far - p.limit) * d <= 0:
            return self._fill(p, p.limit, MAKER)
        if t - p.created < LIMIT_TTL:
            return
        again = signal_for(p.book, p.symbol, self.fresh_found())
        if not again or again[0] != p.side:
            return self._cancel(p, "signal_gone")
        price = far * (1 + d * SLIPPAGE)
        if (price - p.limit) * d > MAX_RUN * abs(p.limit - p.first_stop):
            return self._cancel(p, "price_ran_away")
        loss = p.qty * ((price - p.stop) * d + (price + p.stop) * (TAKER + SLIPPAGE))
        if loss > self.rules.risk_per_trade_usdt:
            row = next((r for r in self.rows if r["symbol"] == p.symbol), None)
            if not row:
                return self._cancel(p, "left_the_list")
            p.qty = floor_step(p.qty * self.rules.risk_per_trade_usdt / loss, row["lot"]["step"])
            if p.qty < float(row["lot"]["min"]):
                return self._cancel(p, "below_exchange_minimum")
            p.risk, p.margin = self.rules.risk_per_trade_usdt, p.qty * price / p.leverage
        self._fill(p, price, TAKER)

    def _enter(self):
        found = self.fresh_found()
        for book in ACCOUNTS:
            for row in self.rows:
                sym = row["symbol"]
                sig = signal_for(book, sym, found)
                q = self.quote(sym) if sig else None
                if not q:
                    continue
                side, key, stop = sig
                mine = [p for p in self.positions if p.book == book]
                if any(p.symbol == sym and (p.signal == key or p.status in ("open", "pending")) for p in mine):
                    continue
                price = q["bid"] if side == "LONG" else q["ask"]
                held = [dict(side=p.side, margin=p.margin, risk=stop_risk(p)) for p in mine if p.status in ("open", "pending")]
                try:
                    x = plan(side, price, stop, self.equity(book), self.rules, row["lot"], held)
                except Refused as e:
                    if self.refused.get((book, sym, key)) != str(e):
                        self.refused[book, sym, key] = str(e)
                        self.event("info", "refused", f"{book} {side} {sym}: {e}")
                    continue
                t = now()
                engines = {e: dict(direction=found[e][sym]["direction"]) for e in ("wyckoff", "swing") if sym in found[e]}
                engines["market"] = found["swing"].get(sym, {}).get("frames", {}).get("240", "unknown")
                self.positions.append(NS(id=self.next_id, book=book, symbol=sym, side=str(side), status="pending", signal=key, created=t, opened=None, closed=None, checked=t, funded=t, qty=x.qty,
                                         leverage=x.leverage, margin=x.margin, risk=x.risk, limit=price, entry=None, exit=None, first_stop=stop, stop=stop, extreme=price, fees=0.0, funding=0.0, pnl=None, reason=None, engines=engines))
                self.next_id += 1
                self.dirty = True

    def equity(self, book):
        total = CAPITAL
        for p in self.positions:
            if p.book == book and p.status == "closed":
                total += p.pnl
            elif p.book == book and p.status == "open":
                total += live_value(p, self.prices.get(p.symbol, {}).get("last") or p.entry)
        return total

    # ---- answers for the screen ----
    def _view(self, p):
        r = dict(vars(p))
        if p.status == "open":
            r["last"] = self.prices.get(p.symbol, {}).get("last")
            r["pnl"] = live_value(p, r["last"] or p.entry)
        return r

    def overview(self):
        found, t = self.fresh_found(), now()
        rows = [r | self.prices.get(r["symbol"], {}) | {e: found[e].get(r["symbol"]) for e in ("wyckoff", "swing")} | dict(news=None) for r in self.rows]
        ages = [t - self.prices[r["symbol"]]["at"] for r in self.rows if r["symbol"] in self.prices]
        live = bool(ages) and min(ages) < 15
        return dict(mode="demo", browser=True, simulated_feed=False, test=None, bot=dict(desired=self.state, actual=self.state, engine_alive=True),
                    feed=dict(state="live" if live else "stale" if ages else "down" if self.errors else "connecting", lag_ms=None, error=" | ".join(self.errors.values()), reconnects=0),
                    engines={e: dict(checked=sum(r["reliable"] for s, r in found[e].items() if any(x["symbol"] == s for x in self.rows)), total=len(self.rows)) for e in ("wyckoff", "swing")} | dict(news=dict(checked=0, total=0)),
                    markets=[r for r in rows if r.get("last")])

    def books(self):
        out = []
        for b in ACCOUNTS:
            mine = [p for p in self.positions if p.book == b]
            shut = [dict(pnl=p.pnl, fees=p.fees, funding=p.funding, symbol=p.symbol, market=p.engines.get("market", "unknown")) for p in mine if p.status == "closed"]
            out.append(dict(name=b, engines=BOOKS.get(b, ()), open=sum(p.status == "open" for p in mine), curve=self.curves[b], **report(shut, [v for _, v in self.curves[b]], CAPITAL, self.equity(b))))
        return out

    def command(self, name):
        target = dict(start="running", pause="paused", stop="stopped", emergency="emergency", clear_emergency="stopped").get(name)
        if target is None or (self.state == "emergency") != (name == "clear_emergency") and name != "emergency":
            return False
        self.state = target
        self.event("info", f"command_{name}")
        return True

    def set_rules(self, new):
        if set(new) != set(LIMITS) or any(not isinstance(v, (int, float)) or not LIMITS[k][0] <= v <= LIMITS[k][1] for k, v in new.items()):
            return False
        self.rules = NS(**new)
        self.event("info", "risk_updated")
        return True

    async def ask(self, path: str, body: str) -> str:
        """The page calls this like the server's API. Returns {status, body}."""
        data, name, _, query = json.loads(body or "null"), *path.partition("?")
        ok, out = 200, None
        if name == "events":
            out = self.events
        elif name == "books":
            out = self.books()
        elif name == "positions":
            out = [self._view(p) for p in self.live()]
        elif name == "trades":
            out = [self._view(p) for p in reversed(self.positions) if p.status == "closed"]
        elif name == "klines":
            q = dict(x.split("=") for x in query.split("&"))
            out = await self.api.klines(q["symbol"], q["interval"], 300)
        elif name == "bot/command":
            ok = 200 if self.command(data["command"]) else 409
        elif name == "settings/risk":
            if data is not None and not self.set_rules(data):
                ok = 422
            out = vars(self.rules)
        else:
            ok = 404
        return json.dumps(dict(status=ok, body=out))

    async def forever(self, name, job, every, retry):
        while True:
            try:
                await job()
                self.errors.pop(name, None)
                wait = every
            except Exception as e:
                msg = f"{name}: {e or type(e).__name__}"
                if self.errors.get(name) != msg:
                    self.event("error", f"{name}_failed", str(e) or type(e).__name__)
                self.errors[name] = msg
                wait = retry
            await asyncio.sleep(wait)

    def start(self):
        self.follow()
        self.tasks = [asyncio.ensure_future(self.forever(*x)) for x in (("prices", self.choose, 300, 15), ("analysis", self.analyse, 5, 15), ("trading", self.cycle, 1, 3))]
