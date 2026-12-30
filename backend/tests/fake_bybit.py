"""TEST ONLY. A local stand-in shaped like Bybit's documented v5 responses, with invented prices.

It exists so tests run without internet. The UI shows a warning whenever it is in use.
"""
import asyncio
import json
import math
import random
import time
from email.utils import formatdate

from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from tests.patterns import accumulation, mirror, mirror_frames, swing_story

COINS = {"BTC": (91000, 9e9), "ETH": (3150, 5e9), "SOL": (188, 2.4e9), "XRP": (2.1, 1.3e9), "DOGE": (.21, 8e8), "BNB": (870, 6e8),
         "SUI": (2.9, 5e8), "ADA": (.72, 4e8), "LINK": (17.4, 3.5e8), "AVAX": (24.8, 3e8), "LTC": (96, 2.2e8), "TINY": (.01, 1e6)}
price = {c: float(p) for c, (p, _) in COINS.items()}
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"])
drop = {"now": False}
STEP = {"1": 60, "5": 300, "15": 900, "60": 3600, "240": 14400, "D": 86400}


def tick_size(p: float) -> float:
    return 10 ** (math.floor(math.log10(p)) - 4)


def ok(result):
    return dict(retCode=0, retMsg="OK", result=result, retExtInfo={}, time=int(time.time() * 1000))


def ticker(c):
    p, (base, turn) = price[c], COINS[c]
    t = tick_size(p)
    d = dict(symbol=c + "USDT", lastPrice=p, markPrice=p, price24hPcnt=p / base - 1 + .012 * math.sin(len(c) * base), highPrice24h=max(p, base) * 1.03,
             lowPrice24h=min(p, base) * .975, turnover24h=turn, fundingRate=.0001, bid1Price=p, ask1Price=p + t, bid1Size=2e5 / p, ask1Size=2e5 / p)
    return {k: v if isinstance(v, str) else f"{v:.10f}" for k, v in d.items()}


def inst(symbol, base, **kw):
    t = tick_size(price.get(base, 1))
    return dict(symbol=symbol, baseCoin=base, quoteCoin="USDT", settleCoin="USDT", contractType="LinearPerpetual", status="Trading",
                symbolType="", launchTime="1600000000000", priceFilter=dict(tickSize=f"{t:.10f}".rstrip("0")),
                lotSizeFilter=dict(qtyStep="0.001", minOrderQty="0.001", maxMktOrderQty="1000000", minNotionalValue="5")) | kw


ALL = [inst(c + "USDT", c) for c in COINS] + [inst("USDCUSDT", "USDC"), inst("XAUUSDT", "XAU", symbolType="commodity")]


@app.get("/v5/market/instruments-info")
def instruments(cursor: str = ""):
    half = len(ALL) // 2  # two pages, to exercise the cursor
    return ok(dict(category="linear", list=ALL[half:] if cursor else ALL[:half], nextPageCursor="" if cursor else "p2"))


def flatter(rows, k=.5):
    """The same shape in a narrower price range, so that the stop is at a realistic distance."""
    return [r | {f: 110 + (r[f] - 110) * k for f in ("open", "high", "low", "close")} for r in rows]


DRAWN = {"SOLUSDT": flatter(accumulation(after=3)), "DOGEUSDT": mirror(accumulation(after=3)), "SUIUSDT": accumulation("spring")}

# SOL gets all three engines on LONG: a 1H Wyckoff story plus the other timeframes of a swing story
SWINGS = {"SOLUSDT": {k: v for k, v in swing_story().items() if k != "60"}, "ETHUSDT": swing_story(), "BNBUSDT": mirror_frames(swing_story()), "BTCUSDT": swing_story("breakout")}


@app.get("/v5/market/orderbook")
def orderbook(symbol: str, limit: int = 25):
    p, turn = price[symbol[:-4]], COINS[symbol[:-4]][1]
    t, size = tick_size(p), turn / 2e4 / p
    return ok(dict(s=symbol, b=[[f"{p - i * t:.10f}", f"{size:.6f}"] for i in range(limit)], a=[[f"{p + (i + 1) * t:.10f}", f"{size:.6f}"] for i in range(limit)]))


@app.get("/v5/market/tickers")
def tickers():
    return ok(dict(category="linear", list=[ticker(c) for c in COINS]))


@app.get("/v5/market/kline")
def kline(symbol: str, interval: str, limit: int = 200):
    if symbol in SWINGS and interval in SWINGS[symbol]:
        story, step = SWINGS[symbol][interval], STEP[interval]
        k, now = COINS[symbol[:-4]][0] / SWINGS[symbol]["5"][-1]["close"], int(time.time()) // step * step
        story = [r | dict(time=now - (len(story) - i) * step) for i, r in enumerate(story)]
        c = story[-1]["close"]
        story.append(dict(time=now, open=c, high=c, low=c, close=c, volume=10.0))
        rows = [[str(r["time"] * 1000)] + [f"{r[f] * k:.8f}" for f in ("open", "high", "low", "close")] + [str(r["volume"]), "1"] for r in reversed(story)]
        return ok(dict(category="linear", symbol=symbol, list=rows[:limit]))
    if interval == "60" and symbol in DRAWN:  # a drawn story, scaled so that it ends near the current price
        story, now = DRAWN[symbol], int(time.time()) // 3600 * 3600
        k = COINS[symbol[:-4]][0] / story[-1]["close"]
        story = story + [story[-1] | dict(open=story[-1]["close"], high=story[-1]["close"], low=story[-1]["close"])]
        rows = [[str((now - i * 3600) * 1000)] + [f"{r[f] * k:.8f}" for f in ("open", "high", "low", "close")] + [str(r["volume"]), "1"] for i, r in enumerate(reversed(story))]
        return ok(dict(category="linear", symbol=symbol, list=rows[:limit]))
    s, rng = STEP[interval], random.Random(symbol + interval)
    end, p, rows = int(time.time()) // s * s, price[symbol[:-4]], []
    for i in range(limit):
        o = p * (1 + rng.gauss(0, .004))
        rows.append([str((end - i * s) * 1000)] + [f"{x:.8f}" for x in (o, max(o, p) * (1 + abs(rng.gauss(0, .002))), min(o, p) * (1 - abs(rng.gauss(0, .002))), p, rng.uniform(50, 400), 1)])
        p = o
    return ok(dict(category="linear", symbol=symbol, list=rows))


@app.get("/v5/market/funding/history")
def funding(symbol: str, startTime: int, endTime: int, limit: int = 200):
    slot = 60_000  # every minute, so that a short test sees some
    return ok(dict(category="linear", list=[dict(symbol=symbol, fundingRate="0.0001", fundingRateTimestamp=str(t)) for t in range(startTime // slot * slot + slot, endTime + 1, slot)]))


HEADLINES = {"A": ["SEC approves new Solana ETF for US investors", "Exchange confirms Dogecoin bridge was hacked", "Bitcoin conference opens in Lisbon"],
             "B": ["SEC approves new Solana ETF, issuer says", "Dogecoin bridge hacked, exchange confirms"], "C": ["Cardano foundation publishes yearly report"]}


@app.get("/rss/{name}")
def rss(name: str):
    when = formatdate(time.time() - 1800, usegmt=True)
    items = "".join(f"<item><title>{t}</title><link>https://news.example/{name}/{i}</link><pubDate>{when}</pubDate></item>" for i, t in enumerate(HEADLINES[name]))
    return Response(f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{items}</channel></rss>', media_type="application/xml")


@app.websocket("/v5/public/linear")
async def stream(ws: WebSocket):
    await ws.accept()
    subs: set[str] = set()

    async def push():
        while True:
            await asyncio.sleep(.2)
            if drop["now"]:
                drop["now"] = False
                await ws.close()
                return
            for topic in list(subs):
                c = topic[8:-4]
                # pulled back to its base, so that a waiting limit order is always reached
                price[c] *= 1 + random.gauss(0, .0002) + .02 * (COINS[c][0] / price[c] - 1)
                full = ticker(c)
                data = {k: full[k] for k in ("symbol", "lastPrice", "bid1Price", "ask1Price")}  # a delta: other fields omitted
                await ws.send_text(json.dumps(dict(topic=topic, type="delta", ts=int(time.time() * 1000), data=data)))

    task = asyncio.create_task(push())
    try:
        while True:
            m = json.loads(await ws.receive_text())
            if m["op"] == "ping":
                await ws.send_text('{"success":true,"ret_msg":"pong","op":"ping"}')
            elif m["op"] == "subscribe":
                subs |= set(m["args"])
                await ws.send_text('{"success":true,"ret_msg":"","op":"subscribe"}')
            else:
                subs -= set(m["args"])
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        task.cancel()


# ---- the same invented market in OKX's format, for the page's second source ----
def okx(data):
    return dict(code="0", msg="", data=data)


def okx_row(c):
    t = ticker(c)
    return dict(instType="SWAP", instId=c + "-USDT-SWAP", last=t["lastPrice"], askPx=t["ask1Price"], bidPx=t["bid1Price"], askSz="10", bidSz="10", open24h=str(COINS[c][0]),
                high24h=t["highPrice24h"], low24h=t["lowPrice24h"], volCcy24h=str(COINS[c][1] / price[c]), vol24h="1", ts=str(int(time.time() * 1000)))


@app.get("/api/v5/market/tickers")
def okx_tickers():
    return okx([okx_row(c) for c in COINS])


@app.get("/api/v5/public/instruments")
def okx_instruments():
    return okx([dict(instId=c + "-USDT-SWAP", settleCcy="USDT", ctVal="0.01", ctMult="1", lotSz="0.1", minSz="0.1", maxMktSz="1000000", tickSz=i["priceFilter"]["tickSize"], state="live", listTime="1600000000000")
                for c in [*COINS, "KBSTOCK"] for i in [inst(c, c)]])


@app.get("/api/v5/market/books")
def okx_books(instId: str, sz: int = 1):
    r = orderbook(instId.replace("-USDT-SWAP", "USDT"), sz)["result"]
    return okx([{k: [[p, str(float(q) * 100), "0", "1"] for p, q in r[f]] for k, f in (("bids", "b"), ("asks", "a"))}])


@app.get("/api/v5/market/candles")
def okx_candles(instId: str, bar: str, limit: int = 100):
    iv = {"1m": "1", "5m": "5", "15m": "15", "1H": "60", "4H": "240", "1Dutc": "D"}[bar]
    return okx([[r[0], *r[1:5], "1", r[5], "1", "1"] for r in kline(instId.replace("-USDT-SWAP", "USDT"), iv, limit)["result"]["list"]])


@app.get("/api/v5/public/funding-rate-history")
def okx_funding(instId: str):
    return okx([])


@app.websocket("/ws/v5/public")
async def okx_stream(ws: WebSocket):
    await ws.accept()
    subs: set[str] = set()

    async def push():
        while True:
            await asyncio.sleep(.3)
            for i in list(subs):
                await ws.send_text(json.dumps(dict(arg=dict(channel="tickers", instId=i), data=[okx_row(i.split("-")[0])])))

    task = asyncio.create_task(push())
    try:
        while True:
            m = await ws.receive_text()
            if m == "ping":
                await ws.send_text("pong")
                continue
            m = json.loads(m)
            ids = {a["instId"] for a in m["args"]}
            subs = subs | ids if m["op"] == "subscribe" else subs - ids
            await ws.send_text(json.dumps(dict(event=m["op"], arg=m["args"][0])))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        task.cancel()
