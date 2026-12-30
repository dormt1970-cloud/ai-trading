import pytest

from strategies.swing import CONDITIONS, Bars, Params, analyze, structure
from tests.patterns import accumulation, frames, mirror, mirror_frames, noise_frames, resample, swing_story


def test_full_story_is_long_and_its_mirror_is_short():
    a, b = analyze(swing_story()), analyze(mirror_frames(swing_story()))
    assert (a.verdict.direction, a.verdict.unmet, a.frames["240"]) == ("LONG", [], "bull")
    assert (b.verdict.direction, b.verdict.unmet, b.frames["240"]) == ("SHORT", [], "bear")
    assert a.level + b.level == pytest.approx(400)


@pytest.mark.parametrize("stop,lacks", [("pause", "breakout"), ("breakout", "retest"), ("failed", "breakout")])
def test_unfinished_or_failed_setup_is_not_a_signal(stop, lacks):
    v = analyze(swing_story(stop)).verdict
    assert v.direction == "NONE" and lacks in v.unmet


def test_same_15m_setup_against_the_4h_trend_is_rejected():
    r = analyze(swing_story(trend=-1))
    assert r.verdict.direction == "NONE" and r.frames["240"] == "bear"


def test_wyckoff_signal_and_4h_trend_can_agree():
    """Right after accumulation there is no 4H uptrend yet, only a change of trend."""
    for rows, want in ((accumulation(), "turning_bull"), (mirror(accumulation()), "turning_bear")):
        assert structure(Bars.of(resample(rows, 14400), 1), Params()) == want


def test_a_swing_point_never_uses_an_unconfirmed_candle():
    from strategies.swing import swings
    b = Bars.of(swing_story()["60"], 1)
    assert max(i for i, _, _ in swings(b, Params())) <= len(b.c) - 1 - Params().pivot


def test_any_bad_timeframe_makes_the_answer_unreliable():
    good = swing_story()
    for f in good:
        v = analyze(good | {f: good[f][:20]}).verdict
        assert not v.reliable and v.direction == "NONE" and v.unmet == list(CONDITIONS)
    assert not analyze({}).verdict.reliable
    assert not analyze(good, now=good["5"][-1]["time"] + 5000).verdict.reliable


def test_random_walks_give_few_signals():
    hits = sum(analyze(frames(noise_frames(s))).verdict.direction != "NONE" for s in range(60))
    assert hits <= 12
