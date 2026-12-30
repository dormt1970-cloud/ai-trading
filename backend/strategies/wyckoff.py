"""Strict Wyckoff engine (condition 1 of 3).

Looks for one full, ordered sequence and nothing less:

  LONG : decline -> range -> spring -> close back inside -> volume -> quiet retest -> sign of strength
  SHORT: advance -> range -> upthrust -> close back inside -> volume -> quiet retest -> sign of weakness

SHORT is the same code run on prices multiplied by -1, so both sides follow identical rules.
All distances are in ATR or in range heights, so the rules adapt to volatility.
Only closed candles go in. Thresholds are starting points, not proven values: stage 13 tests them.
"""
from dataclasses import asdict, dataclass, field

from strategies import Direction, Verdict

CONDITIONS = ("trend", "range", "false_break", "reentry", "volume", "retest", "strength", "fresh")


@dataclass(frozen=True)
class Params:
    atr_n: int = 14
    vol_n: int = 20
    lengths: tuple[int, ...] = (30, 40, 55, 75, 100, 120)  # candles in the range
    min_height_atr: float = 3
    max_height_atr: float = 14
    touch_zone: float = 0.2      # share of the height that counts as touching an edge
    min_touches: int = 2         # separate visits to each edge
    touch_gap: int = 4           # candles between two separate visits
    max_drift: float = 0.35      # regression drift over the range, as share of its height
    trend_lookback: int = 40
    trend_atr: float = 2         # how far beyond the range the earlier move started
    min_pierce_atr: float = 0.1
    max_pierce_atr: float = 1.5  # deeper than this is a real break, not a false one
    reentry_bars: int = 3
    spring_vol: float = 1.3      # versus the average of the 20 candles before it
    bounce: float = 0.25         # move away before a retest counts, share of height
    pullback: float = 0.5        # a retest gives back at least this share of the bounce
    retest_bars: int = 20
    retest_zone: float = 0.35
    retest_vol: float = 0.8      # versus the volume of the false break
    sos_bars: int = 20
    sos_range_atr: float = 1.2
    sos_vol: float = 1.5
    sos_close: float = 0.67      # closes in the top third of its own candle
    fresh_bars: int = 6
    lookback: int = 60
    min_candles: int = 220


@dataclass
class Progress:
    met: set[str] = field(default_factory=set)
    support: float = 0
    resistance: float = 0
    extreme: float | None = None  # spring low; a later stop loss belongs beyond it
    start: int = 0
    at: int = 0
    events: list[tuple[str, int, float]] = field(default_factory=list)


@dataclass(frozen=True)
class WyckoffResult:
    verdict: Verdict
    side: str            # the side that is furthest along: LONG, SHORT or NONE
    support: float | None
    resistance: float | None
    invalidation: float | None
    range_start: int | None
    events: list[dict]
    candle_time: int | None
    atr: float | None = None

    def as_dict(self) -> dict:
        v = asdict(self.verdict)
        return v | {k: val for k, val in asdict(self).items() if k != "verdict"} | dict(total=len(CONDITIONS))


def atr(h, l, c, n) -> list[float]:
    out, a = [h[0] - l[0]], h[0] - l[0]
    for i in range(1, len(c)):
        tr = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        a += (tr - a) / min(i + 1, n)
        out.append(a)
    return out


def _visits(hits: list[int], gap: int) -> int:
    count, last = 0, -10**9
    for i in hits:
        if i - last >= gap:
            count += 1
        last = i
    return count


def _is_range(h, l, c, s: int, e: int, a: float, p: Params) -> tuple[float, float] | None:
    lo, hi = min(l[s:e]), max(h[s:e])
    height, n = hi - lo, e - s
    if not p.min_height_atr * a <= height <= p.max_height_atr * a:
        return None
    zone = height * p.touch_zone
    if _visits([i for i in range(s, e) if l[i] <= lo + zone], p.touch_gap) < p.min_touches:
        return None
    if _visits([i for i in range(s, e) if h[i] >= hi - zone], p.touch_gap) < p.min_touches:
        return None
    mx, my = (n - 1) / 2, sum(c[s:e]) / n
    slope = sum((k - mx) * (c[s + k] - my) for k in range(n)) / (n * (n * n - 1) / 12)
    return (lo, hi) if abs(slope) * n <= p.max_drift * height else None


def _side(o, h, l, c, v, p: Params) -> Progress:
    """Best live sequence in "long space". A sequence that was broken or timed out is dropped."""
    n, a = len(c), atr(h, l, c, p.atr_n)
    best = Progress()

    def keep(x: Progress) -> None:
        nonlocal best
        if (len(x.met), x.at) > (len(best.met), best.at):
            best = x

    def base(s: int, e: int, lo: float, hi: float) -> Progress:
        x = Progress({"range"}, lo, hi, None, s, e)
        before = range(s - p.trend_lookback, s)
        if max(h[i] for i in before) >= hi + p.trend_atr * a[s] and sum(c[i] for i in before) / len(before) > (lo + hi) / 2:
            x.met.add("trend")
        return x

    for size in p.lengths:  # a range that is still open, no false break yet
        s = n - size
        if s >= p.trend_lookback and (r := _is_range(h, l, c, s, n, a[-1], p)):
            keep(base(s, n - 1, *r))

    for i in range(max(n - p.lookback, p.trend_lookback + p.lengths[0]), n):
        for size in p.lengths:
            s = i - size
            if s < p.trend_lookback:
                break
            if l[i] > min(l[s:i]) - p.min_pierce_atr * a[i - 1] or not (r := _is_range(h, l, c, s, i, a[i - 1], p)):
                continue
            x = _sequence(h, l, c, v, a, i, *r, base(s, i, *r), p)
            if x:
                keep(x)
    return best


def _sequence(h, l, c, v, a, i, lo, hi, x: Progress, p: Params) -> Progress | None:
    n, height, unit = len(c), hi - lo, a[i - 1]
    back = next((j for j in range(i, min(i + p.reentry_bars, n)) if c[j] > lo), None)
    end = back if back is not None else min(i + p.reentry_bars, n) - 1
    low_at = min(range(i, end + 1), key=lambda j: l[j])
    extreme = l[low_at]
    if lo - extreme > p.max_pierce_atr * unit:
        return None
    if back is None and i + p.reentry_bars <= n:
        return None  # had its chance to come back and did not
    x.met.add("false_break")
    x.extreme, x.at = extreme, end
    x.events.append(("false_break", low_at, extreme))
    if back is None:
        return x
    x.met.add("reentry")
    avg = sum(v[i - p.vol_n:i]) / p.vol_n
    spring_vol = max(v[i:back + 1])
    if spring_vol >= p.spring_vol * avg:
        x.met.add("volume")

    def broken(k: int) -> bool:
        return l[k] < extreme or c[k] < lo

    top, test = h[back], None
    for k in range(back + 1, min(back + 1 + p.retest_bars, n)):
        if broken(k):
            return None
        if top - lo >= p.bounce * height and l[k] <= lo + min(p.retest_zone * height, (1 - p.pullback) * (top - lo)):
            if v[k] > p.retest_vol * spring_vol:
                return None  # heavy volume on the way back: the other side is still there
            test = k
            break
        top = max(top, h[k])
    if test is None:
        return x if n - 1 - back < p.retest_bars else None
    x.met.add("retest")
    x.events.append(("retest", test, l[test]))
    x.at = test
    for m in range(test + 1, min(test + 1 + p.sos_bars, n)):
        if broken(m):
            return None
        size, avg = h[m] - l[m], sum(v[m - p.vol_n:m]) / p.vol_n
        if c[m] > hi and size >= p.sos_range_atr * a[m - 1] and c[m] >= l[m] + p.sos_close * size and v[m] >= p.sos_vol * avg:
            if any(c[k] < hi - 0.5 * a[k] for k in range(m + 1, n)):
                return None  # fell back into the range: the breakout itself was false
            x.met.add("strength")
            x.events.append(("strength", m, c[m]))
            x.at = m
            if n - 1 - m <= p.fresh_bars:
                x.met.add("fresh")
            return x
    return x if n - 1 - test < p.sos_bars else None


def data_problem(candles: list[dict], step: int, p: Params = Params(), now: float | None = None) -> str | None:
    if len(candles) < p.min_candles:
        return "not_enough_candles"
    if any(b["time"] - a["time"] != step for a, b in zip(candles, candles[1:])):
        return "gap_in_candles"
    if any(not (0 < k["low"] <= min(k["open"], k["close"]) and max(k["open"], k["close"]) <= k["high"]) for k in candles):
        return "bad_prices"
    if sum(k["volume"] <= 0 for k in candles) > 0.02 * len(candles):
        return "missing_volume"
    if now is not None and now - (candles[-1]["time"] + step) > step * 1.5:
        return "old_candles"
    return None


def analyze(candles: list[dict], step: int, p: Params = Params(), now: float | None = None) -> WyckoffResult:
    def none(reason: str, reliable: bool) -> WyckoffResult:
        t = candles[-1]["time"] if candles else None
        return WyckoffResult(Verdict("wyckoff", Direction.NONE, reliable, reason, [], list(CONDITIONS)), "NONE", None, None, None, None, [], t)

    if problem := data_problem(candles, step, p, now):
        return none(problem, False)
    o, h, l, c, v = ([k[f] for k in candles] for f in ("open", "high", "low", "close", "volume"))
    neg = lambda xs: [-x for x in xs]  # noqa: E731
    long, short = _side(o, h, l, c, v, p), _side(neg(o), neg(l), neg(h), neg(c), v, p)
    if not long.met and not short.met:
        return none("no_range", True)
    full = [len(x.met) == len(CONDITIONS) for x in (long, short)]
    is_long = (len(long.met), long.at) >= (len(short.met), short.at)
    best, sign, side = (long, 1, Direction.LONG) if is_long else (short, -1, Direction.SHORT)
    direction = side if any(full) and not all(full) else Direction.NONE
    met = [k for k in CONDITIONS if k in best.met]
    unmet = [k for k in CONDITIONS if k not in best.met]
    reason = "both_sides" if all(full) else "complete" if direction != Direction.NONE else f"missing_{unmet[0]}"
    edges = sorted((best.support * sign, best.resistance * sign))
    return WyckoffResult(
        Verdict("wyckoff", direction, True, reason, met, unmet), str(side), edges[0], edges[1],
        None if best.extreme is None else best.extreme * sign, candles[best.start]["time"],
        [dict(kind=k, time=candles[i]["time"], price=x * sign) for k, i, x in best.events], candles[-1]["time"],
        atr(h, l, c, p.atr_n)[-1],
    )
