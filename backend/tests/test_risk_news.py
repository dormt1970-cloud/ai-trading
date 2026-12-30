import time

import pytest

from core.schemas import RiskSettings
from execution.stats import report
from news import parse
from risk import Refused, plan, trail
from strategies.news import analyze, score, tags

RULES = RiskSettings()
LOT = dict(step="0.001", min="0.001", max="1000", notional="5")


def go(side="LONG", entry=100.0, stop=97.0, equity=1000.0, held=(), rules=RULES, **lot):
    return plan(side, entry, stop, equity, rules, LOT | lot, list(held))


@pytest.mark.parametrize("side,stop", [("LONG", 97), ("LONG", 99.5), ("LONG", 91), ("SHORT", 103), ("SHORT", 100.4)])
def test_loss_at_the_stop_never_exceeds_the_limit(side, stop):
    x = go(side, stop=stop)
    d = 1 if side == "LONG" else -1
    loss = (100 - stop) * d * x.qty + (100 + stop) * x.qty * (.00055 + .0003)
    assert loss <= 5.0001 and x.margin <= 120.0001 and x.leverage <= 5


def test_size_follows_the_stop_not_the_leverage():
    assert go(stop=97).qty == pytest.approx(go(stop=94).qty * 2, rel=.06)


one = dict(side="LONG", margin=100, risk=5)


@pytest.mark.parametrize("why,kw", [
    ("stop_distance", dict(stop=99.9)), ("stop_distance", dict(stop=101)), ("stop_distance", dict(stop=80)), ("max_positions", dict(held=[one] * 3)),
    ("correlated_risk", dict(held=[one] * 2)), ("below_exchange_minimum", dict(min="50")), ("no_equity", dict(equity=0)),
])
def test_refusals(why, kw):
    with pytest.raises(Refused, match=why):
        go(**kw)


def test_two_longs_leave_room_for_a_short():
    assert go("SHORT", stop=103, held=[one] * 2).qty > 0


def test_stop_only_moves_to_less_risk():
    stop = 97.0
    for extreme in (100, 102, 103, 109, 109):
        new = trail("LONG", 100, 97, stop, extreme)
        assert new >= stop
        stop = new
    assert stop == 106 and trail("LONG", 100, 97, 106, 104) == 106
    assert trail("SHORT", 100, 103, 103, 97) == 100 and trail("SHORT", 100, 103, 99, 96.5) == 99


@pytest.mark.parametrize("title,sign", [
    ("SEC approves spot Solana ETF", 1), ("Major exchange hacked, $40M stolen", -1), ("SEC has not approved the ETF", 0), ("SEC could approve ETF soon", 0),
    ("Bitcoin conference opens in Lisbon", 0), ("Fed cuts rates by 25 basis points", 1), ("Judge says lawsuit dismissed against Ripple", 1)])
def test_headline_scores(title, sign):
    s = score(title)
    assert (s > 0) - (s < 0) == sign


def test_tags_do_not_guess():
    coins = ["BTC", "SOL", "LINK", "OP", "1000PEPE"]
    assert tags("Solana and Bitcoin rise", coins) == ["BTC", "SOL"]
    assert tags("Click the link to console the solo winner", coins) == []
    assert tags("PEPE jumps", coins) == ["1000PEPE"] and tags("Fed holds interest rates", coins) == ["*"]


NOW = 1_800_000_000


def item(title, source="A", hours=1, official=False, trust=.8):
    return dict(title=title, source=source, trust=trust, official=official, time=NOW - hours * 3600, score=score(title), tags=tags(title, ["SOL"]))


def ask(*items, ok=5):
    return analyze("SOL", list(items), ok, NOW).verdict


def test_news_needs_confirmation_and_one_direction():
    a, b = item("SEC approves Solana ETF"), item("Solana ETF approved by SEC", "B")
    assert ask(a).direction == "NONE" and "confirmed" in ask(a).unmet
    assert ask(a, b).direction == "LONG"
    assert ask(item("SEC approves Solana ETF", official=True, trust=1)).direction == "LONG"
    assert ask(a, b, item("Solana bridge hacked", "C")).direction == "NONE"
    assert ask(item("SEC approves Solana ETF", hours=30), item("Solana ETF approved by SEC", "B", 30)).direction == "NONE"
    assert ask().direction == "NONE" and ask().reliable
    assert not ask(a, b, ok=2).reliable


def test_copies_of_one_story_do_not_add_up():
    a, b = item("SEC approves Solana ETF"), item("Solana ETF approved by SEC", "B")
    r = analyze("SOL", [a, b, item("SEC approves Solana ETF", "C")], 5, NOW)
    assert len(r.stories) == 1 and r.balance == pytest.approx(analyze("SOL", [a, b], 5, NOW).balance)


def test_feed_parser():
    rss = b"<rss><channel><item><title>A &lt;b&gt;x&lt;/b&gt;</title><link>https://a.b/1</link><pubDate>Wed, 30 Dec 2026 08:00:00 GMT</pubDate></item><item><title>js</title><link>javascript:alert(1)</link><pubDate>Wed, 30 Dec 2026 08:00:00 GMT</pubDate></item><item><title>undated</title><link>https://a.b/2</link></item></channel></rss>"
    assert [(x["title"], x["url"]) for x in parse(rss)] == [("A x", "https://a.b/1")]
    atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title><link href="https://a.b/3"/><updated>2026-12-30T08:00:00Z</updated></entry></feed>'
    assert parse(atom)[0]["time"] == parse(rss)[0]["time"]
    with pytest.raises(Exception):
        parse(b'<!DOCTYPE x [<!ENTITY a "b">]><rss>&a;</rss>')


def test_report():
    t = [dict(pnl=p, fees=1, funding=.1, symbol=s, market="bull") for p, s in ((10, "A"), (-5, "A"), (-5, "B"), (6, "B"))]
    r = report(t, [1000, 1010, 990], 1000, 1006)
    assert (r["win_rate"], r["profit_factor"], r["expectancy"], r["trades"]) == (.5, 1.6, 1.5, 4) and r["drawdown"] == pytest.approx(20 / 1010)
    empty = report([], [], 1000, 1000)
    assert empty["win_rate"] is None and empty["profit_factor"] is None and empty["drawdown"] == 0
