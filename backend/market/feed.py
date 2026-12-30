"""One live Bybit connection for the whole server, with an in-memory snapshot.

The engine process chooses the contracts and stores them; this feed follows that list.
"""
import asyncio
import json
import logging
import time

import websockets

from market.bybit import BybitPublic

log = logging.getLogger("feed")
FIELDS = {
    "lastPrice": "last", "markPrice": "mark", "price24hPcnt": "change", "highPrice24h": "high",
    "lowPrice24h": "low", "turnover24h": "turnover", "fundingRate": "funding", "bid1Price": "bid", "ask1Price": "ask",
}


class MarketFeed:
    def __init__(self, rest: BybitPublic, ws_url: str, load, stale_after_s: float, on_event=None):
        self.rest, self.ws_url, self.load = rest, ws_url, load
        self.stale_after_s, self.on_event = stale_after_s, on_event
        self.rows: dict[str, dict] = {}
        self.connected = False
        self.last_msg = 0.0
        self.lag_ms: int | None = None
        self.error = ""
        self.reconnects = 0
        self._ws = None
        self._tasks: list[asyncio.Task] = []

    # ---- state for the UI ----
    def status(self) -> dict:
        age = time.monotonic() - self.last_msg if self.last_msg else None
        live = self.connected and age is not None and age < self.stale_after_s
        state = "live" if live else "stale" if self.connected and self.last_msg else "connecting" if not self.error else "down"
        return dict(state=state, lag_ms=self.lag_ms, error=self.error, reconnects=self.reconnects)

    def snapshot(self) -> list[dict]:
        return sorted(self.rows.values(), key=lambda r: -r["score"])

    # ---- lifecycle ----
    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._universe_loop()), asyncio.create_task(self._ws_loop())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self.rest.close()

    async def _event(self, level: str, code: str, detail: str = "") -> None:
        log.info("%s %s", code, detail)
        if self.on_event:
            try:
                await self.on_event(level, "bybit", code, detail)
            except Exception:
                log.exception("could not store event")

    # ---- which contracts ----
    async def follow(self, picked: list[dict]) -> None:
        old, new = set(self.rows), {p["symbol"] for p in picked}
        first = {} if new <= old else {t["symbol"]: t for t in await self.rest.tickers()}
        rows = {}
        for p in picked:
            rows[p["symbol"]] = row = self.rows.get(p["symbol"], {}) | p
            if p["symbol"] in first:
                self._merge(row, first[p["symbol"]])
        self.rows = rows
        if self._ws and self.connected:
            await self._send("unsubscribe", old - new)
            await self._send("subscribe", new - old)

    async def _universe_loop(self) -> None:
        while True:
            try:
                await self.follow(await self.load())
                self.error = "" if self.connected else self.error
                await asyncio.sleep(3)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                msg = str(e) or type(e).__name__
                if msg != self.error:
                    await self._event("error", "rest_failed", msg)
                self.error = msg
                await asyncio.sleep(10)

    # ---- live prices ----
    @staticmethod
    def _merge(row: dict, data: dict) -> None:
        """Bybit deltas omit unchanged fields, so only overwrite what arrived."""
        for src, dst in FIELDS.items():
            if data.get(src) not in (None, ""):
                try:
                    row[dst] = float(data[src])
                except ValueError:
                    pass

    def handle(self, msg: dict) -> None:
        topic = msg.get("topic", "")
        if topic.startswith("tickers.") and (row := self.rows.get(topic[8:])):
            self._merge(row, msg["data"])
            row["seen"] = time.time()
            self.last_msg = time.monotonic()
            self.lag_ms = max(0, int(time.time() * 1000 - msg["ts"])) if "ts" in msg else None

    async def _send(self, op: str, symbols: set[str]) -> None:
        if symbols:
            await self._ws.send(json.dumps({"op": op, "args": [f"tickers.{s}" for s in sorted(symbols)]}))

    async def _ping(self, ws) -> None:
        while True:
            await asyncio.sleep(20)  # interval recommended by Bybit
            await ws.send('{"op":"ping"}')

    async def _ws_loop(self) -> None:
        delay = 1
        while True:
            if not self.rows:
                await asyncio.sleep(0.2)
                continue
            ping = None
            try:
                async with websockets.connect(self.ws_url, ping_interval=None, open_timeout=10) as ws:
                    self._ws, self.connected, self.error = ws, True, ""
                    await self._send("subscribe", set(self.rows))
                    await self._event("info", "ws_connected")
                    ping = asyncio.create_task(self._ping(ws))
                    while True:
                        # No data for this long means a dead connection, even if the socket looks open.
                        msg = json.loads(await asyncio.wait_for(ws.recv(), self.stale_after_s * 2))
                        if msg.get("op") == "subscribe" and msg.get("success") is False:
                            await self._event("error", "subscribe_failed", msg.get("ret_msg", ""))
                        self.handle(msg)
                        if msg.get("topic"):
                            delay = 1
            except asyncio.CancelledError:
                raise
            except Exception as e:
                was = self.connected
                self.error = f"live feed: {type(e).__name__}"
                self.reconnects += 1
                self.connected, self._ws = False, None
                if was or self.reconnects == 1:
                    await self._event("warn", "ws_disconnected", type(e).__name__)
            finally:
                self.connected, self._ws = False, None
                if ping:
                    ping.cancel()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)
