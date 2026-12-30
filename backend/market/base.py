"""Shared by the server client and the browser version. No dependencies."""

INTERVALS = {"1": 60, "5": 300, "15": 900, "60": 3600, "240": 14400, "D": 86400}


class BybitError(RuntimeError):
    pass
