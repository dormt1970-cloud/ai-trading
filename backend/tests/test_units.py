import time

import pytest
from pydantic import ValidationError

from core.schemas import RiskSettings
from market import universe
from market.feed import MarketFeed
from strategies import Direction, Verdict, decide


def inst(sym, **kw):
    return dict(symbol=sym + "USDT", baseCoin=sym, quoteCoin="USDT", settleCoin="USDT", contractType="LinearPerpetual", status="Trading", symbolType="", launchTime="1500000000000") | kw


def tick(sym, turnover=1e9, spread=.01, last=100.0, **kw):
    return dict(symbol=sym + "USDT", lastPrice=str(last), bid1Price=str(last), ask1Price=str(last + spread), bid1Size="1000", ask1Size="1000",
                turnover24h=str(turnover), highPrice24h="103", lowPrice24h="98") | kw


def test_filters_out_what_the_spec_forbids():
    rows = [inst("BTC"), inst("USDC"), inst("XAU", symbolType="commodity"), inst("TSLA", symbolType="stock"), inst("OLD", status="Closed"),
            inst("NEW", symbolType="innovation"), inst("Q", contractType="LinearFutures"), inst("C", quoteCoin="USDC", settleCoin="USDC"), inst("YOUNG", launchTime=str(int(time.time() * 1000)))]
    assert set(universe.eligible(rows)) == {"BTCUSDT", "NEWUSDT"}


@pytest.mark.parametrize("t", [tick("A", turnover=1e6), tick("A", spread=1), tick("A", spread=-1), tick("A", lastPrice=""), tick("A", last=0)])
def test_bad_or_illiquid_ticker_is_rejected(t):
    assert universe.score(t) is None


def row(sym, points):
    return dict(symbol=sym, score=points)


def test_newcomer_must_win_clearly_and_twice():
    pick = lambda out: [r["symbol"] for r in out[0]]
    close = universe.merge(["A"], [row("A", 50), row("B", 53)], {"B"}, 1)
    assert pick(close) == ["A"] and close[1] == set()
    first = universe.merge(["A"], [row("A", 50), row("B", 60)], set(), 1)
    assert pick(first) == ["A"] and first[1] == {"B"}
    assert pick(universe.merge(["A"], [row("A", 50), row("B", 60)], first[1], 1)) == ["B"]


def test_member_that_fails_the_checks_leaves_at_once():
    assert [r["symbol"] for r in universe.merge(["A", "C"], [row("B", 10), row("C", 5)], set(), 2)[0]] == ["B", "C"]


def test_depth_counts_only_the_band_and_the_thinner_side():
    book = dict(b=[["99.95", "10"], ["99.5", "9999"]], a=[["100.05", "20"], ["101", "9999"]])
    assert universe.depth(book) == pytest.approx(999.5)
    assert universe.depth(dict(b=[], a=[["1", "1"]])) == 0
    assert universe.finish(dict(score=50), 1000) is None


def test_delta_keeps_fields_that_did_not_arrive():
    f = MarketFeed(None, "", None, 1)
    f.rows = {"AUSDT": {"last": 1.0, "funding": .01, "score": 1}}
    f.handle(dict(topic="tickers.AUSDT", type="delta", ts=0, data={"lastPrice": "2"}))
    assert f.rows["AUSDT"]["last"] == 2 and f.rows["AUSDT"]["funding"] == .01


@pytest.mark.parametrize("bad", [dict(risk_per_trade_usdt=5.01), dict(max_open_positions=4), dict(max_leverage=6), dict(max_margin_pct=13), dict(x=1)])
def test_hard_risk_limits_cannot_be_raised(bad):
    with pytest.raises(ValidationError):
        RiskSettings(**bad)


def v(name, d=Direction.LONG, ok=True):
    return Verdict(name, d, ok, "")


def test_decision_needs_three_reliable_matching_engines():
    full = [v("wyckoff"), v("swing"), v("news")]
    assert decide(full) == Direction.LONG
    assert decide(full[:2]) == Direction.NONE
    assert decide([*full[:2], v("news", Direction.SHORT)]) == Direction.NONE
    assert decide([*full[:2], v("news", ok=False)]) == Direction.NONE
    assert decide([v("wyckoff")] * 3) == Direction.NONE
    assert decide([]) == Direction.NONE
