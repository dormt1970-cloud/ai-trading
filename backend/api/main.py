import asyncio
import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from sqlalchemy import select

from api import auth
from core.config import settings
from core.db import AppSetting, Equity, Event, News, Position, Session, add_event, bot_row, init_db, load_analyses, load_universe, now, setting
from core.schemas import CommandBody, LoginBody, RiskSettings
from execution import BOOKS, CAPITAL, live_value
from execution.stats import report
from market.bybit import INTERVALS, BybitError, BybitPublic
from market.feed import MarketFeed

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
ENGINE_DEAD_AFTER_S = 15
_cache: dict = dict(at=0.0, value={})
_lock = asyncio.Lock()
_klines: dict[tuple, tuple[float, list]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    app.state.feed = MarketFeed(
        BybitPublic(settings.bybit_rest_url), settings.bybit_ws_url, load_universe,
        settings.stale_after_s, add_event,
    )
    app.state.feed.start()
    yield
    await app.state.feed.stop()


app = FastAPI(title="AI Trading API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def login_first(request: Request, call_next):
    """Everything needs a login, except the login itself and the health check."""
    if not auth.public(request.url.path) and not auth.valid(request.cookies.get(auth.COOKIE)):
        return JSONResponse(dict(detail="login required"), 401)
    return await call_next(request)


Admin = Depends(auth.require_admin)


async def bot_view() -> dict:
    async with Session() as s:
        b = await bot_row(s)
    alive = b.heartbeat is not None and (now() - b.heartbeat).total_seconds() < ENGINE_DEAD_AFTER_S
    return dict(desired=b.desired, actual=b.actual if alive else "offline", engine_alive=alive)


async def overview() -> dict:
    """Shared by every browser, so it is rebuilt at most twice a second."""
    async with _lock:
        if time.monotonic() - _cache["at"] > 0.4:
            _cache.update(value=await build_overview(), at=time.monotonic())
    return _cache["value"]


async def build_overview() -> dict:
    feed: MarketFeed = app.state.feed
    async with Session() as s:
        found = await load_analyses(s, set(feed.rows))
        test = await setting(s, "test")
    return dict(
        mode="demo",
        simulated_feed=settings.simulated_feed,
        feed=feed.status(),
        bot=await bot_view(),
        test=None if test is None else test | dict(now=time.time()),
        engines={name: dict(checked=sum(r["reliable"] for r in got.values()), total=len(feed.rows)) for name, got in found.items()},
        markets=[m | {name: got.get(m["symbol"]) for name, got in found.items()} for m in feed.snapshot()],
    )


@app.get("/api/health")
async def health():
    return dict(ok=True, feed=app.state.feed.status()["state"])


@app.get("/api/overview")
async def get_overview():
    return await overview()


@app.get("/api/klines")
async def klines(symbol: str, interval: str = "15"):
    if interval not in INTERVALS or symbol not in app.state.feed.rows:
        raise HTTPException(422, "unknown symbol or interval")
    key, t = (symbol, interval), time.monotonic()
    if key not in _klines or t - _klines[key][0] > 5:
        try:
            _klines[key] = (t, await app.state.feed.rest.klines(symbol, interval, 300))
        except BybitError as e:
            raise HTTPException(502, str(e)) from e
    return _klines[key][1]


def _last(sym: str) -> float | None:
    return app.state.feed.rows.get(sym, {}).get("last")


def _row(p: Position) -> dict:
    cols = ("id", "book", "symbol", "side", "status", "created", "opened", "closed", "qty", "leverage", "margin", "risk", "limit", "entry", "exit", "first_stop", "stop", "fees", "funding", "pnl", "reason", "engines")
    r = {c: getattr(p, c) for c in cols}
    if p.status == "open":
        r["last"] = _last(p.symbol)
        r["pnl"] = live_value(p, r["last"] or p.entry)
    return r


@app.get("/api/books")
async def books():
    """Result of every paper book: the specified rule and the three comparisons."""
    async with Session() as s:
        pos = list((await s.execute(select(Position).where(Position.status.in_(("open", "closed"))))).scalars())
        eq = list((await s.execute(select(Equity).order_by(Equity.at))).scalars())
    out = []
    for name, engines in BOOKS.items():
        mine = [p for p in pos if p.book == name]
        closed = [dict(pnl=p.pnl, fees=p.fees, funding=p.funding, symbol=p.symbol, market=p.engines.get("market", "unknown")) for p in mine if p.status == "closed"]
        value = CAPITAL + sum(p.pnl if p.status == "closed" else live_value(p, _last(p.symbol) or p.entry) for p in mine)
        curve = [[e.at, e.value] for e in eq if e.book == name]
        thin = max(1, len(curve) // 300)
        out.append(dict(name=name, engines=engines, open=sum(p.status == "open" for p in mine), curve=curve[::thin], **report(closed, [v for _, v in curve], CAPITAL, value)))
    return out


@app.get("/api/positions")
async def positions():
    async with Session() as s:
        return [_row(p) for p in (await s.execute(select(Position).where(Position.status.in_(("pending", "open"))).order_by(Position.id))).scalars()]


@app.get("/api/trades")
async def trades():
    async with Session() as s:
        return [_row(p) for p in (await s.execute(select(Position).where(Position.status == "closed").order_by(Position.closed.desc()).limit(500))).scalars()]


@app.get("/api/news")
async def news():
    async with Session() as s:
        rows = (await s.execute(select(News).order_by(News.at.desc()).limit(100))).scalars()
        src = await setting(s, "news_sources") or dict(rows=[])
        return dict(sources=src["rows"], items=[dict(id=n.id, at=n.at.isoformat(), source=n.source, official=n.official, trust=n.trust, title=n.title, url=n.url, score=n.score, tags=n.tags) for n in rows])


@app.post("/api/auth/login")
async def login(body: LoginBody, response: Response):
    try:
        auth.check_password(body.password)
    except HTTPException as e:
        await add_event("warn", "auth", "login_failed", str(e.detail))
        raise
    response.set_cookie(auth.COOKIE, auth.issue(), max_age=auth.TTL, httponly=True, samesite="strict", secure=settings.cookie_secure)
    await add_event("info", "auth", "login")
    return dict(ok=True)


@app.post("/api/auth/logout")
async def logout(response: Response):
    response.delete_cookie(auth.COOKIE)
    return dict(ok=True)


@app.get("/api/auth/me")
async def me(request: Request):
    return dict(admin=auth.valid(request.cookies.get(auth.COOKIE)))


@app.post("/api/bot/command", dependencies=[Admin])
async def command(body: CommandBody):
    target = dict(start="running", pause="paused", stop="stopped", emergency="emergency", clear_emergency="stopped")[body.command]
    async with Session() as s:
        b = await bot_row(s, lock=True)
        if b.desired == "emergency" and body.command not in ("emergency", "clear_emergency"):
            raise HTTPException(409, "clear the emergency stop first")
        if b.desired != "emergency" and body.command == "clear_emergency":
            raise HTTPException(409, "no emergency stop is active")
        b.desired = target
        await add_event("warn" if target == "emergency" else "info", "bot", f"command_{body.command}", s=s)
        await s.commit()
    _cache["at"] = 0.0
    return await bot_view()


@app.get("/api/events", dependencies=[Admin])
async def events():
    async with Session() as s:
        rows = (await s.execute(select(Event).order_by(Event.id.desc()).limit(50))).scalars()
        return [dict(id=e.id, at=e.at.isoformat(), level=e.level, source=e.source, code=e.code, detail=e.detail) for e in rows]


@app.get("/api/settings/risk", dependencies=[Admin])
async def get_risk() -> RiskSettings:
    async with Session() as s:
        row = await s.get(AppSetting, "risk")
    return RiskSettings(**(row.value if row else {}))


@app.put("/api/settings/risk", dependencies=[Admin])
async def put_risk(body: RiskSettings) -> RiskSettings:
    async with Session() as s:
        await s.merge(AppSetting(key="risk", value=body.model_dump()))
        await add_event("info", "settings", "risk_updated", str(body.model_dump()), s=s)
        await s.commit()
    return body


@app.websocket("/ws")
async def ws(sock: WebSocket):
    """Pushes the same payload as /api/overview, twice a second."""
    origin = urlsplit(sock.headers.get("origin", "")).hostname
    if not auth.valid(sock.cookies.get(auth.COOKIE)) or origin and origin != urlsplit("//" + sock.headers.get("host", "")).hostname:
        await sock.close(1008)
        return
    await sock.accept()

    async def push():
        while True:
            await sock.send_json(await overview())
            await asyncio.sleep(0.5)

    task = asyncio.create_task(push())
    try:
        while True:
            await sock.receive_text()  # notices when the browser leaves
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
