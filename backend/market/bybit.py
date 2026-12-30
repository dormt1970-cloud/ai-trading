"""Public Bybit v5 REST client (no API key).

Docs: https://bybit-exchange.github.io/docs/v5/market/instrument , /tickers , /kline
"""
import asyncio
import time

import httpx

INTERVALS = {"1": 60, "5": 300, "15": 900, "60": 3600, "240": 14400, "D": 86400}


class BybitError(RuntimeError):
    pass


class BybitPublic:
    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None):
        self.http = httpx.AsyncClient(base_url=base_url, timeout=10, transport=transport)

    async def get(self, path: str, retries: int = 2, **params) -> dict:
        for attempt in range(retries + 1):
            try:
                r = await self.http.get(path, params=params)
                if r.status_code == 403:
                    raise BybitError("Bybit refused this server (HTTP 403): rate limit or unsupported country")
                r.raise_for_status()
                body = r.json()
                if body.get("retCode") != 0:
                    raise BybitError(f"Bybit {body.get('retCode')}: {body.get('retMsg')}")
                return body["result"]
            except (httpx.HTTPError, ValueError) as e:
                if attempt == retries:
                    raise BybitError(f"{type(e).__name__} calling Bybit") from e
                await asyncio.sleep(0.5 * 2**attempt)
        raise AssertionError("unreachable")

    async def instruments(self) -> list[dict]:
        rows, cursor = [], ""
        for _ in range(20):  # more than 500 linear symbols exist, so follow the cursor
            page = {"cursor": cursor} if cursor else {}
            res = await self.get("/v5/market/instruments-info", category="linear", limit=1000, **page)
            rows += res["list"]
            cursor = res.get("nextPageCursor") or ""
            if not cursor:
                break
        return rows

    async def tickers(self) -> list[dict]:
        return (await self.get("/v5/market/tickers", category="linear"))["list"]

    async def klines(self, symbol: str, interval: str, limit: int) -> list[dict]:
        res = await self.get("/v5/market/kline", category="linear", symbol=symbol, interval=interval, limit=limit)
        out = [
            dict(time=int(r[0]) // 1000, open=float(r[1]), high=float(r[2]), low=float(r[3]),
                 close=float(r[4]), volume=float(r[5]))
            for r in res["list"]
        ]
        return sorted(out, key=lambda c: c["time"])  # Bybit sends newest first

    async def closed_klines(self, symbol: str, interval: str, limit: int) -> list[dict]:
        """Without the candle that is still moving: engines must not decide on it."""
        rows = await self.klines(symbol, interval, limit)
        return [r for r in rows if r["time"] + INTERVALS[interval] <= time.time()]

    async def funding(self, symbol: str, start_ms: int, end_ms: int) -> list[tuple[int, float]]:
        """Settled funding after start_ms and up to end_ms, oldest first."""
        res = await self.get("/v5/market/funding/history", category="linear", symbol=symbol, startTime=start_ms + 1, endTime=end_ms, limit=200)
        return sorted((int(r["fundingRateTimestamp"]), float(r["fundingRate"])) for r in res["list"])

    async def orderbook(self, symbol: str, limit: int = 500) -> dict:
        return await self.get("/v5/market/orderbook", category="linear", symbol=symbol, limit=limit)

    async def close(self) -> None:
        await self.http.aclose()
