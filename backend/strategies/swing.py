"""Swing engine (condition 2 of 3): four timeframes, all must fit one direction.

  4H  broad trend            1H  swing structure and room to move
  15M breakout and retest    5M  entry timing

The broad trend may be an established one (higher highs and higher lows) or a change of
trend (a close beyond the last swing). The second case matters: a Wyckoff signal comes at
the end of a range, before a full 4H trend exists. SHORT runs the same code on prices
multiplied by -1. Thresholds are starting points: stage 13 tests them on real history.
"""
from dataclasses import asdict, dataclass, field

from strategies import Direction, Verdict
from strategies.wyckoff import Params as DataRules
from strategies.wyckoff import atr, data_problem

CONDITIONS = ("trend_4h", "structure_1h", "room", "breakout", "retest", "timing")
FRAMES = {"240": (14400, 60), "60": (3600, 150), "15": (900, 150), "5": (300, 60)}  # seconds, minimum candles


@dataclass(frozen=True)
class Params:
    pivot: int = 2               # candles on each side of a swing point, so it is confirmed late, never early
    min_swing_atr: float = 1     # smaller moves are not swings
    level_bars: int = 20         # the broken level was the extreme of this many 15M candles
    break_bars: int = 32         # how old a breakout may be, in 15M candles
    break_atr: float = 0.1
    retest_atr: float = 0.5
    fail_atr: float = 0.5
    room_atr: float = 1.5        # 1H ATRs to the next opposing 1H swing
    max_chase_atr: float = 2.5   # 15M ATRs away from the level: later than this is chasing
    timing_bars: int = 3


@dataclass(frozen=True)
class SwingResult:
    verdict: Verdict
    side: str
    level: float | None          # the broken 15M level
    target: float | None         # next opposing 1H swing
    frames: dict[str, str]       # structure in real terms: bull, bear, turning_bull, turning_bear, mixed
    candle_time: int | None
    atr: float | None = None     # 15M ATR

    def as_dict(self) -> dict:
        return asdict(self.verdict) | {k: v for k, v in asdict(self).items() if k != "verdict"} | dict(total=len(CONDITIONS))


@dataclass
class Bars:
    h: list[float]
    l: list[float]  # noqa: E741
    c: list[float]
    a: list[float] = field(default_factory=list)

    @classmethod
    def of(cls, rows: list[dict], sign: int) -> "Bars":
        hi, lo = ("high", "low") if sign > 0 else ("low", "high")
        b = cls([sign * r[hi] for r in rows], [sign * r[lo] for r in rows], [sign * r["close"] for r in rows])
        b.a = atr(b.h, b.l, b.c, 14)
        return b


def swings(b: Bars, p: Params) -> list[tuple[int, float, bool]]:
    """Alternating swing points as (index, price, is_high), using closed and confirmed candles only."""
    out: list[tuple[int, float, bool]] = []
    k = p.pivot
    for i in range(k, len(b.c) - k):
        near = [j for j in range(i - k, i + k + 1) if j != i]
        for price, is_high, ok in ((b.h[i], True, all(b.h[i] >= b.h[j] for j in near)), (b.l[i], False, all(b.l[i] <= b.l[j] for j in near))):
            if not ok:
                continue
            if out and out[-1][2] == is_high:
                if (price > out[-1][1]) == is_high:
                    out[-1] = (i, price, is_high)  # a further extreme replaces the earlier one
            elif not out or abs(price - out[-1][1]) >= p.min_swing_atr * b.a[i]:
                out.append((i, price, is_high))
    return out


def structure(b: Bars, p: Params) -> str:
    pts = swings(b, p)
    highs, lows = [x[1] for x in pts if x[2]][-2:], [x[1] for x in pts if not x[2]][-2:]
    if len(highs) < 2 or len(lows) < 2:
        return "mixed"
    up, down = highs[1] > highs[0] and lows[1] > lows[0], highs[1] < highs[0] and lows[1] < lows[0]
    if not up and b.c[-1] > highs[1]:
        return "turning_bull"
    if not down and b.c[-1] < lows[1]:
        return "turning_bear"
    return "bull" if up else "bear" if down else "mixed"


def _setup(b: Bars, p: Params) -> tuple[float, bool, int] | None:
    """Latest broken 15M resistance: (level, was it retested and held, breakout index)."""
    n = len(b.c)
    for at, level, is_high in reversed(swings(b, p)):
        if not is_high:
            continue
        first = at + p.pivot + 1
        i = next((k for k in range(first, n) if b.c[k] > level + p.break_atr * b.a[k - 1]), None)
        if i is None:
            continue  # not broken: look at the resistance before it
        if max(b.h[max(0, i - p.level_bars):i]) > level + p.break_atr * b.a[i] * 2:
            continue  # a minor high inside the range, not its edge
        if n - 1 - i > p.break_bars or any(b.c[k] < level - p.fail_atr * b.a[i] for k in range(i + 1, n)):
            return None  # too old, or the breakout failed
        touched = any(b.l[k] <= level + p.retest_atr * b.a[i] for k in range(i + 1, n))
        return level, touched and b.c[-1] > level, i
    return None


def _side(rows: dict[str, list[dict]], sign: int, p: Params) -> tuple[set[str], float | None, float | None, dict[str, str]]:
    b = {f: Bars.of(r, sign) for f, r in rows.items()}
    state = {f: structure(b[f], p) for f in ("240", "60", "15")}
    met, now = set(), b["5"].c[-1]
    if state["240"] in ("bull", "turning_bull"):
        met.add("trend_4h")
    if state["60"] in ("bull", "turning_bull"):
        met.add("structure_1h")
    setup = _setup(b["15"], p)
    # Highs made after the breakout belong to this move. They are not resistance to it.
    until = rows["15"][setup[2]]["time"] - 3600 if setup else rows["5"][-1]["time"]
    above = [x[1] for x in swings(b["60"], p) if x[2] and x[1] > now and rows["60"][x[0]]["time"] <= until]
    target = min(above) if above else None
    if target is None or target - now >= p.room_atr * b["60"].a[-1]:
        met.add("room")
    level = None
    if setup:
        level, held, _ = setup
        met.add("breakout")
        if held:
            met.add("retest")
            f, unit = b["5"], b["15"].a[-1]
            n = len(f.c)
            push = any(f.c[k] > max(f.h[k - p.timing_bars:k]) for k in range(n - p.timing_bars, n))
            if push and level < now <= level + p.max_chase_atr * unit:
                met.add("timing")
    return met, level, target, state


def analyze(rows: dict[str, list[dict]], p: Params = Params(), now: float | None = None) -> SwingResult:
    last = rows["5"][-1]["time"] if rows.get("5") else None
    for f, (step, need) in FRAMES.items():
        if problem := data_problem(rows.get(f, []), step, DataRules(min_candles=need), now):
            return SwingResult(Verdict("swing", Direction.NONE, False, problem, [], list(CONDITIONS)), "NONE", None, None, {}, last)
    up, down = _side(rows, 1, p), _side(rows, -1, p)
    # The broad trend picks the side to show; the number of met rules breaks ties.
    rank = lambda s: ("trend_4h" in s[0], len(s[0]))  # noqa: E731
    is_long = rank(up) >= rank(down)
    met, level, target, _ = up if is_long else down
    sign, side = (1, Direction.LONG) if is_long else (-1, Direction.SHORT)
    full = len(met) == len(CONDITIONS)
    unmet = [k for k in CONDITIONS if k not in met]
    return SwingResult(
        Verdict("swing", side if full else Direction.NONE, True, "complete" if full else f"missing_{unmet[0]}", [k for k in CONDITIONS if k in met], unmet),
        str(side), None if level is None else level * sign, None if target is None else target * sign, up[3], last,
        atr(*([r[k] for r in rows["15"]] for k in ("high", "low", "close")), 14)[-1],
    )
