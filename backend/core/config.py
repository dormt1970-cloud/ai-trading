import secrets
from functools import cached_property

from pydantic_settings import BaseSettings, SettingsConfigDict

OFFICIAL_REST = "https://api.bybit.com"
OFFICIAL_WS = "wss://stream.bybit.com/v5/public/linear"
WYCKOFF_INTERVAL = "60"  # 1H candles


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://trader:trader@localhost:5432/trading"
    admin_password: str = ""
    cookie_secure: bool = False
    # Public market data. Bybit documents that Demo uses the mainnet public feed.
    bybit_rest_url: str = OFFICIAL_REST
    bybit_ws_url: str = OFFICIAL_WS
    universe_size: int = 10
    universe_refresh_s: int = 300
    stale_after_s: float = 15
    news_test_url: str = ""  # tests only
    test_days: int = 30

    @cached_property
    def session_secret(self) -> bytes:
        return secrets.token_bytes(32)  # new on each start: a restart logs everyone out

    @property
    def simulated_feed(self) -> bool:
        """True when market data does not come from Bybit. The UI shows a warning."""
        return (self.bybit_rest_url, self.bybit_ws_url) != (OFFICIAL_REST, OFFICIAL_WS) or bool(self.news_test_url)


settings = Settings()
