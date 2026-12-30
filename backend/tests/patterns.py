"""TEST ONLY. Hand-drawn price paths with a known answer."""
import random

STEP = 3600


def accumulation(stop: str = "strength", after: int = 1, **change) -> list[dict]:
    """Decline, range 100-110, spring, retest, sign of strength. `stop` cuts the story early."""
    k = dict(spring_low=98.9, spring_close=101, spring_vol=260, retest_vol=70, retest_low=101.2, sos_vol=320, sos_close=112.5) | change
    rng, rows, p = random.Random(7), [], 150.0

    def bar(close, vol=100.0, low=None, high=None):
        nonlocal p
        o, p = p, close
        w = .35 + rng.random() * .2
        rows.append(dict(open=o, high=high if high is not None else max(o, close) + w, low=low if low is not None else min(o, close) - w,
                         close=close, volume=vol * (1 if vol != 100 else .9 + rng.random() * .2)))

    def to(target, bars, vol=100.0):
        start = p
        for i in range(1, bars + 1):
            bar(start + (target - start) * i / bars + (rng.random() - .5) * .3, vol)

    for i in range(170):
        bar(150 + rng.random() - .5)
    to(101, 45)
    for edge in (109, 101, 109.2, 101.2, 108.8, 101):
        to(edge, 8)
    if stop != "range":
        bar(k["spring_close"], k["spring_vol"], low=k["spring_low"])
        if stop != "spring":
            to(105, 5)
            to(k["retest_low"] + .6, 4, k["retest_vol"])
            if stop != "retest":
                to(107, 5)
                bar(k["sos_close"], k["sos_vol"], high=k["sos_close"] + .3)
                for i in range(after):
                    bar(k["sos_close"] + .3 + i * .05)
    return [r | dict(time=i * STEP) for i, r in enumerate(rows)]


def mirror(rows: list[dict], top: float = 260) -> list[dict]:
    return [r | dict(open=top - r["open"], high=top - r["low"], low=top - r["high"], close=top - r["close"]) for r in rows]


def noise(seed: int, n: int = 400, vol: float = .006) -> list[dict]:
    """A random walk: nothing in it can be predicted."""
    r, p, rows = random.Random(seed), 100.0, []
    for i in range(n):
        path = [p]
        for _ in range(12):
            path.append(path[-1] * (1 + r.gauss(0, vol / 12 ** .5)))
        p = path[-1]
        rows.append(dict(time=i * STEP, open=path[0], high=max(path), low=min(path), close=p, volume=100 * r.lognormvariate(0, .5)))
    return rows


def resample(rows: list[dict], step: int) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        t = r["time"] // step * step
        if out and out[-1]["time"] == t:
            k = out[-1]
            k.update(high=max(k["high"], r["high"]), low=min(k["low"], r["low"]), close=r["close"], volume=k["volume"] + r["volume"])
        else:
            out.append(r | dict(time=t))
    return out


def frames(five: list[dict]) -> dict[str, list[dict]]:
    return {"240": resample(five, 14400), "60": resample(five, 3600)[-300:], "15": resample(five, 900)[-300:], "5": five[-300:]}


def swing_story(stop: str = "entry", trend: int = 1) -> dict[str, list[dict]]:
    """5M path: a rising 4H trend, a pause under resistance, breakout, retest, push."""
    rng, rows, p = random.Random(3), [], 100.0

    def to(target, bars, wiggle=.12):
        nonlocal p
        start = p
        for i in range(1, bars + 1):
            c = start + (target - start) * i / bars + rng.gauss(0, wiggle)
            rows.append(dict(time=len(rows) * 300, open=p, high=max(p, c) + .08, low=min(p, c) - .08, close=c, volume=100.0))
            p = c

    level = 100.0
    for _ in range(9):
        to(level + 9 * trend, 240)
        to(level + 4 * trend, 144)
        level += 5 * trend if trend > 0 else -5
    top = p + (5.5 if trend > 0 else -3)  # beyond the last 4H high, or well below it
    to(top, 60)
    for dip in (3.2, 2.2, 1.4):  # higher lows under one resistance
        to(top - dip, 48)
        to(top, 48)
    to(top - .8, 12)
    if stop != "pause":
        to(top + 1.6, 15)
        if stop != "breakout":
            to(top + .25, 18, .05)
            if stop == "failed":
                to(top - 2.5, 18)
            else:
                to(top + .8, 6, .02)
    while len(rows) % 48:  # start earlier so that every timeframe ends on a closed candle
        rows.insert(0, dict(time=0, open=100.0, high=100.1, low=99.9, close=100.0, volume=100.0))
    return frames([r | dict(time=i * 300) for i, r in enumerate(rows)])


def mirror_frames(f: dict[str, list[dict]], top: float = 400) -> dict[str, list[dict]]:
    return {k: mirror(v, top) for k, v in f.items()}


def noise_frames(seed: int, n: int = 48 * 80) -> list[dict]:
    return [r | dict(time=i * 300) for i, r in enumerate(noise(seed, n, .0018))]
