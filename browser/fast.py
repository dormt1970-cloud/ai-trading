"""Demonstration account only: loose rules, so that entries, stops and exits can be seen the same day.

5M close beyond the last six candles, in the direction of the 15M structure. No edge is claimed.
"""
from strategies.swing import Bars, Params, structure

HOLD = 3600  # seconds; a demonstration trade never waits longer


def analyze(five: list[dict], fifteen: list[dict]) -> dict:
    out = dict(direction="NONE", reliable=len(five) >= 60 and len(fifteen) >= 60, stop=None, candle_time=five[-1]["time"] if five else None)
    if not out["reliable"]:
        return out
    b = Bars.of(fifteen, 1)
    state, last, before = structure(b, Params()), five[-1]["close"], five[-7:-1]
    gap = max(1.5 * b.a[-1], 0.004 * last)
    if "bull" in state and last > max(k["high"] for k in before):
        return out | dict(direction="LONG", stop=last - gap)
    if "bear" in state and last < min(k["low"] for k in before):
        return out | dict(direction="SHORT", stop=last + gap)
    return out
