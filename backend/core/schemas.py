from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

BotCommand = Literal["start", "pause", "stop", "emergency", "clear_emergency"]


class RiskSettings(BaseModel):
    """The upper bounds are the hard limits of the specification. The API refuses more."""

    model_config = ConfigDict(extra="forbid")

    risk_per_trade_usdt: float = Field(5, gt=0, le=5)
    max_open_positions: int = Field(3, ge=1, le=3)
    max_leverage: float = Field(5, ge=1, le=5)
    max_margin_pct: float = Field(12, gt=0, le=12)


class LoginBody(BaseModel):
    password: str = Field(max_length=200)


class CommandBody(BaseModel):
    command: BotCommand
