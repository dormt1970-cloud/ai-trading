"""Numbers for the report. They describe what happened and do not predict anything."""
from collections import defaultdict

ENOUGH = 30  # fewer closed trades than this say very little


def _group(trades: list[dict], key) -> list[dict]:
    g = defaultdict(list)
    for t in trades:
        g[key(t)].append(t["pnl"])
    return sorted((dict(name=k, trades=len(v), pnl=sum(v), wins=sum(x > 0 for x in v)) for k, v in g.items()), key=lambda r: -r["pnl"])


def report(trades: list[dict], curve: list[float], capital: float, equity: float) -> dict:
    """trades: closed, each with pnl (net), fees, funding, symbol and market."""
    n, pnl = len(trades), [t["pnl"] for t in trades]
    won, lost = sum(x for x in pnl if x > 0), -sum(x for x in pnl if x < 0)
    peak, worst = capital, 0.0
    for v in [*curve, equity]:
        peak = max(peak, v)
        worst = max(worst, (peak - v) / peak)
    return dict(
        trades=n, equity=equity, net=equity - capital, ret=(equity - capital) / capital, drawdown=worst,
        win_rate=sum(x > 0 for x in pnl) / n if n else None, profit_factor=won / lost if lost else None, expectancy=sum(pnl) / n if n else None,
        fees=sum(t["fees"] for t in trades), funding=sum(t["funding"] for t in trades), enough=n >= ENOUGH,
        by_symbol=_group(trades, lambda t: t["symbol"]), by_market=_group(trades, lambda t: t["market"]),
    )
