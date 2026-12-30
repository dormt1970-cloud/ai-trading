"""Contract that the three engines (Wyckoff, Swing, News) follow, and the rule that joins them."""
from dataclasses import dataclass, field
from enum import StrEnum


class Direction(StrEnum):
    LONG = "LONG"
    SHORT = "SHORT"
    NONE = "NONE"


@dataclass(frozen=True)
class Verdict:
    engine: str
    direction: Direction
    reliable: bool
    reason: str
    met: list[str] = field(default_factory=list)
    unmet: list[str] = field(default_factory=list)


REQUIRED = ("wyckoff", "swing", "news")


def decide(verdicts: list[Verdict], required: tuple[str, ...] = REQUIRED) -> Direction:
    """A direction only when every required engine is present, reliable and agrees."""
    by_name = {v.engine: v for v in verdicts}
    if len(verdicts) != len(required) or set(by_name) != set(required):
        return Direction.NONE
    if not all(v.reliable for v in verdicts):
        return Direction.NONE
    directions = {v.direction for v in verdicts}
    return directions.pop() if len(directions) == 1 else Direction.NONE
