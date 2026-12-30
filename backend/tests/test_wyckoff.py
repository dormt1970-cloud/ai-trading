import pytest

from strategies.wyckoff import CONDITIONS, analyze
from tests.patterns import STEP, accumulation, mirror, noise


def go(rows, **kw):
    return analyze(rows, STEP, **kw)


def test_full_sequence_is_long_and_its_mirror_is_short():
    a, b = go(accumulation()), go(mirror(accumulation()))
    assert (a.verdict.direction, a.verdict.unmet) == ("LONG", [])
    assert (b.verdict.direction, b.verdict.unmet) == ("SHORT", [])
    assert [e["kind"] for e in a.events] == ["false_break", "retest", "strength"]
    assert a.invalidation == pytest.approx(98.9) and b.invalidation == pytest.approx(260 - 98.9)
    assert a.support < 101 < 109 < a.resistance


@pytest.mark.parametrize("stop,has,lacks", [("range", "range", "false_break"), ("spring", "volume", "retest"), ("retest", "retest", "strength")])
def test_partial_story_is_never_a_signal(stop, has, lacks):
    v = go(accumulation(stop)).verdict
    assert v.direction == "NONE" and has in v.met and lacks in v.unmet and v.reason == f"missing_{lacks}"


@pytest.mark.parametrize("change", [
    dict(spring_vol=90),                        # spring without volume
    dict(retest_vol=250),                       # retest on heavy volume
    dict(spring_low=94),                        # too deep: a real breakdown
    dict(sos_vol=100),                          # breakout without volume
    dict(sos_close=108),                        # never leaves the range
    dict(retest_low=98.0),                      # retest breaks the spring low
])
def test_each_rule_can_block_alone(change):
    assert go(accumulation(**change)).verdict.direction == "NONE"


def test_the_way_up_is_not_a_retest():
    """The retest must be a real pullback: its event sits on the quiet leg, near support."""
    r = go(accumulation())
    test = next(e for e in r.events if e["kind"] == "retest")
    spring = next(e for e in r.events if e["kind"] == "false_break")
    assert (test["time"] - spring["time"]) / STEP > 5 and test["price"] < 103


def test_old_signal_expires():
    assert go(accumulation(after=6)).verdict.direction == "LONG"
    assert go(accumulation(after=7)).verdict.direction == "NONE"


def test_breakout_that_falls_back_is_cancelled():
    rows = accumulation()
    t = rows[-1]["time"] + STEP
    rows.append(dict(time=t, open=112, high=112.2, low=104, close=104.5, volume=150))
    assert go(rows).verdict.direction == "NONE"


def test_scale_does_not_matter():
    tiny = [r | {k: r[k] * 1e-6 for k in ("open", "high", "low", "close")} for r in accumulation()]
    assert go(tiny).verdict.direction == "LONG"


def test_bad_data_is_unreliable_not_neutral():
    rows = accumulation()
    end = rows[-1]["time"] + STEP
    assert go(rows, now=end).verdict.reliable
    for bad, kw in [(rows[-100:], {}), (rows[:50] + rows[51:], {}), ([r | dict(volume=0) for r in rows], {}), (rows, dict(now=end + 9 * STEP)), ([], {})]:
        v = go(bad, **kw).verdict
        assert not v.reliable and v.direction == "NONE" and v.unmet == list(CONDITIONS)


def test_random_walks_rarely_complete_the_sequence():
    hits = sum(go(noise(s)).verdict.direction != "NONE" for s in range(150))
    assert hits <= 3
