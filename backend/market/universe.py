"""Chooses the ten contracts with the best trading conditions, and keeps the list stable.

1. Cheap filter on the whole market: crypto USDT perpetuals, age, turnover, spread.
2. For the best 25: order-book depth within 0.10% of the mid price, and candle quality.
3. A newcomer replaces a member only if it is clearly better in two scans in a row.
"""
import asyncio
import time
from math import log10

from market.bybit import INTERVALS, BybitError, BybitPublic
from strategies.wyckoff import data_problem

STABLES = {"USDC", "USDE", "DAI", "FDUSD", "TUSD", "USDD", "PYUSD", "USDP", "BUSD", "USD1", "RLUSD", "USTC", "EUR", "USDS"}
# symbolType values that Bybit documents for linear contracts that are not crypto
NON_CRYPTO = {"stock", "commodity", "forex", "etf"}
MIN_TURNOVER = 20_000_000
MAX_SPREAD_BPS = 5
MIN_DEPTH = 50_000  # USDT on the thinner side
MIN_AGE_DAYS = 60
SHORTLIST = 25
MARGIN = 4  # points a newcomer must win by


def eligible(instruments: list[dict], now_ms: float | None = None) -> dict[str, dict]:
    oldest_ok = (now_ms or time.time() * 1000) - MIN_AGE_DAYS * 86_400_000
    return {
        i["symbol"]: i
        for i in instruments
        if i.get("contractType") == "LinearPerpetual"
        and i.get("status") == "Trading"
        and i.get("quoteCoin") == "USDT"
        and i.get("settleCoin") == "USDT"
        and i.get("baseCoin") not in STABLES
        and (i.get("symbolType") or "").lower() not in NON_CRYPTO
        and int(i.get("launchTime") or 0) <= oldest_ok
    }


def score(t: dict) -> dict | None:
    """Up to 70 points from the ticker, or None when a minimum fails or the data is broken."""
    try:
        bid, ask = float(t["bid1Price"]), float(t["ask1Price"])
        turnover, last = float(t["turnover24h"]), float(t["lastPrice"])
        high, low = float(t["highPrice24h"]), float(t["lowPrice24h"])
    except (KeyError, TypeError, ValueError):
        return None
    if min(bid, ask, last, low) <= 0 or ask < bid:
        return None
    spread = (ask - bid) / ((ask + bid) / 2) * 1e4
    if turnover < MIN_TURNOVER or spread > MAX_SPREAD_BPS:
        return None
    rng = (high - low) / last * 100
    liquidity = min(1, log10(turnover / MIN_TURNOVER) / 3)
    tight = 1 - spread / MAX_SPREAD_BPS
    # Enough movement to swing trade, but not a runaway coin: best between 3% and 10%.
    movement = rng / 3 if rng < 3 else 1 if rng <= 10 else max(0, 1 - (rng - 10) / 20)
    return dict(symbol=t["symbol"], score=30 * liquidity + 20 * tight + 20 * movement, spread_bps=round(spread, 2), range_pct=round(rng, 2))


def depth(book: dict, band: float = 0.001) -> float:
    """USDT available within `band` of the mid price, on the thinner side.

    When the book we received ends before the band does, this is a lower bound.
    """
    bids, asks = ([(float(p), float(q)) for p, q in book[k]] for k in ("b", "a"))
    if not bids or not asks or asks[0][0] < bids[0][0]:
        return 0
    mid = (bids[0][0] + asks[0][0]) / 2
    return min(sum(p * q for p, q in bids if p >= mid * (1 - band)), sum(p * q for p, q in asks if p <= mid * (1 + band)))


def finish(row: dict, usdt: float) -> dict | None:
    """Adds up to 30 points for depth."""
    if usdt < MIN_DEPTH:
        return None
    return row | dict(depth=round(usdt), score=round(row["score"] + 30 * min(1, log10(usdt / MIN_DEPTH) / 2.5), 1))


def merge(current: list[str], ranked: list[dict], pending: set[str], size: int = 10) -> tuple[list[dict], set[str]]:
    """New list, plus the newcomers that must win once more before they may enter."""
    rows = {r["symbol"]: r for r in ranked}
    chosen = [s for s in current if s in rows][:size]
    ideal = sorted(ranked, key=lambda r: (r["score"] + (MARGIN if r["symbol"] in current else 0), r["symbol"]), reverse=True)[:size]
    ideal_set, waiting = {r["symbol"] for r in ideal}, set()
    for sym in (r["symbol"] for r in ideal if r["symbol"] not in chosen):
        if len(chosen) < size:
            chosen.append(sym)
        elif sym in pending:
            chosen.remove(min((s for s in chosen if s not in ideal_set), key=lambda s: rows[s]["score"]))
            chosen.append(sym)
        else:
            waiting.add(sym)
    return sorted((rows[s] for s in chosen), key=lambda r: -r["score"]), waiting


async def scan(api: BybitPublic, current: list[dict], pending: set[str], size: int = 10) -> tuple[list[dict], set[str]]:
    instruments, tickers = await api.instruments(), await api.tickers()
    ok, old = eligible(instruments), {r["symbol"]: r for r in current}
    rows = sorted((s for t in tickers if t.get("symbol") in ok and (s := score(t))), key=lambda r: -r["score"])
    rows = rows[:SHORTLIST] + [r for r in rows[SHORTLIST:] if r["symbol"] in old]
    gate, failed = asyncio.Semaphore(5), []

    async def check(row: dict) -> dict | None:
        async with gate:
            try:
                book = await api.orderbook(row["symbol"])
                candles = await api.closed_klines(row["symbol"], "60", 300)
            except BybitError as e:
                failed.append(str(e))
                return old.get(row["symbol"])  # one failed request is no reason to drop a member
        if data_problem(candles, INTERVALS["60"], now=time.time()):
            return None
        info = ok[row["symbol"]]
        q = info["lotSizeFilter"]
        lot = dict(step=q["qtyStep"], min=q["minOrderQty"], max=q["maxMktOrderQty"], notional=q.get("minNotionalValue"))
        return finish(row | dict(base=info["baseCoin"], tick=info["priceFilter"]["tickSize"], lot=lot), depth(book))

    ranked = [r for r in await asyncio.gather(*map(check, rows)) if r]
    if len(failed) > len(rows) / 3:
        raise BybitError(f"scan stopped, {len(failed)} of {len(rows)} contracts failed: {failed[0]}")
    if not ranked:
        raise BybitError("no contract passed the minimum checks")
    return merge(list(old), ranked, pending, size)
