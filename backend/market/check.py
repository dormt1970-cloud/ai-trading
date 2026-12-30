"""Connection check: python -m market.check. Prints what the server really gets from Bybit."""
import asyncio
import json

import websockets

from core.config import settings
from market.bybit import BybitPublic
from market.universe import scan


async def main() -> None:
    api = BybitPublic(settings.bybit_rest_url)
    print("source:", settings.bybit_rest_url, "(TEST DATA)" if settings.simulated_feed else "(Bybit)")
    print("contracts:", len(await api.instruments()))
    rows, _ = await scan(api, [], set())
    top = [r["symbol"] for r in rows]
    print("REST ok, top 10:")
    for r in rows:
        print(f"  {r['symbol']:<14} score {r['score']:>5}  spread {r['spread_bps']:.2f} bps  depth {r['depth']:,} USDT")
    print("candles ok:", len(await api.klines(top[0], "15", 50)))
    async with websockets.connect(settings.bybit_ws_url, open_timeout=10) as ws:
        await ws.send(json.dumps({"op": "subscribe", "args": [f"tickers.{top[0]}"]}))
        async with asyncio.timeout(15):
            while "topic" not in (m := json.loads(await ws.recv())):
                pass
    print("WebSocket ok:", m["topic"])
    await api.close()


asyncio.run(main())
