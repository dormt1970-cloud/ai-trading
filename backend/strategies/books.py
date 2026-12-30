"""Which engines each paper account follows, and the rules every account shares.

Used by the server (execution/) and by the browser version (browser/), so both trade alike.
"""
from __future__ import annotations

from risk import SLIPPAGE, TAKER
from strategies import Direction, Verdict, decide

BOOKS = {"strict": ("wyckoff", "swing", "news"), "no_news": ("wyckoff", "swing"), "wyckoff": ("wyckoff",), "swing": ("swing",)}
CAPITAL = 1000.0
LIMIT_TTL = 180       # seconds a limit order waits
MAX_RUN = 0.25        # market entry only if the price ran less than this share of the stop distance
GAP = 90              # seconds without a price check after which history is replayed
FRESH_QUOTE = 20


def sgn(side: str) -> int:
    return 1 if side == "LONG" else -1


def live_value(p, last: float) -> float:
    """Result so far of an open position, net of what it has paid."""
    return (last - p.entry) * p.qty * sgn(p.side) - p.fees - p.funding


def stop_risk(p) -> float:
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
