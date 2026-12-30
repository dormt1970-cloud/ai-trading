import hashlib
import hmac
import time

from fastapi import HTTPException, Request

from core.config import settings

COOKIE, TTL = "session", 12 * 3600
_fails: list[float] = []


def _sign(exp: str) -> str:
    return hmac.new(settings.session_secret, exp.encode(), hashlib.sha256).hexdigest()


def issue() -> str:
    exp = str(int(time.time()) + TTL)
    return f"{exp}.{_sign(exp)}"


def valid(token: str | None) -> bool:
    exp, _, sig = (token or "").partition(".")
    return exp.isdigit() and hmac.compare_digest(sig.encode(), _sign(exp).encode()) and int(exp) > time.time()


def check_password(password: str) -> None:
    if len(settings.admin_password) < 8:
        raise HTTPException(503, "ADMIN_PASSWORD in .env must have at least 8 characters")
    t = time.time()
    _fails[:] = [f for f in _fails if t - f < 60]
    if len(_fails) >= 5:
        raise HTTPException(429, "too many attempts, wait a minute")
    if not hmac.compare_digest(password.encode(), settings.admin_password.encode()):
        _fails.append(t)
        raise HTTPException(401, "wrong password")


def public(path: str) -> bool:
    return path in ("/api/health", "/api/auth/login", "/api/auth/logout", "/api/auth/me")


def require_admin(request: Request) -> None:
    if not valid(request.cookies.get(COOKIE)):
        raise HTTPException(401, "login required")
