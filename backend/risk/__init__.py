"""Position size and the checks that every order must pass, whatever the engines say."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from math import ceil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.schemas import RiskSettings

TAKER, MAKER = 0.00055, 0.0002  # Bybit non-VIP perpetual fees
SLIPPAGE = 0.0003               # assumed loss versus the visible price on market orders and stops
MIN_STOP, MAX_STOP = 0.003, 0.12


@dataclass(frozen=True)
class Plan:
    qty: float
    leverage: int
    margin: float
    risk: float


class Refused(Exception):
    pass


def floor_step(qty: float, step: str) -> float:
    s = Decimal(step)
    return float((Decimal(repr(qty)) / s).to_integral_value(ROUND_DOWN) * s)


def plan(side: str, entry: float, stop: float, equity: float, rules: RiskSettings, lot: dict, held: list[dict]) -> Plan:
    """`held`: this book's open and pending positions as dicts with symbol, side, margin and risk (loss if stopped now)."""
    sign = 1 if side == "LONG" else -1
    dist = (entry - stop) * sign
    if equity <= 0:
        raise Refused("no_equity")
    if not MIN_STOP <= dist / entry <= MAX_STOP:
        raise Refused("stop_distance")
    if len(held) >= rules.max_open_positions:
        raise Refused("max_positions")
    cost = (entry + stop) * (TAKER + SLIPPAGE)  # per coin, both ways
    cap = equity * rules.max_margin_pct / 100
    qty = min(rules.risk_per_trade_usdt / (dist + cost), cap * rules.max_leverage / entry, float(lot["max"]))
    qty = floor_step(qty, lot["step"])
    value = qty * entry
    if qty < float(lot["min"]) or value < float(lot.get("notional") or 5):
        raise Refused("below_exchange_minimum")
    leverage = max(1, ceil(value / cap - 1e-9))
    if leverage > rules.max_leverage:
        raise Refused("leverage")
    if dist / entry * 1.5 > 1 / leverage - 0.01:
        raise Refused("stop_too_close_to_liquidation")
    margin, risk = value / leverage, qty * (dist + cost)
    if sum(h["margin"] for h in held) + margin > equity:
        raise Refused("margin")
    # Crypto majors move together, so positions in one direction count as one bet: two risks at most.
    if sum(h["risk"] for h in held if h["side"] == side) + risk > 2 * rules.risk_per_trade_usdt + 1e-9:
        raise Refused("correlated_risk")
    return Plan(qty, leverage, margin, risk)


def trail(side: str, entry: float, first_stop: float, stop: float, extreme: float) -> float:
    """After a gain of one initial risk the stop follows at that distance. It never moves back."""
    sign, unit = (1 if side == "LONG" else -1), abs(entry - first_stop)
    if (extreme - entry) * sign < unit:
        return stop
    return max(stop, extreme - unit) if sign > 0 else min(stop, extreme + unit)
