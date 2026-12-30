"""Whole-system test: real PostgreSQL, API and engine as separate processes, stand-in exchange.

Needs TEST_DATABASE_URL pointing to an empty test database.
"""
import asyncio
import json
import os
import signal
import subprocess
import sys
import time

import httpx
import pytest
import websockets

DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB, reason="TEST_DATABASE_URL is not set")
API = "http://127.0.0.1:8101"
ENV = os.environ | dict(DATABASE_URL=DB or "", ADMIN_PASSWORD="test-password-1", BYBIT_REST_URL="http://127.0.0.1:8102",
                        BYBIT_WS_URL="ws://127.0.0.1:8102/v5/public/linear", STALE_AFTER_S="2", NEWS_TEST_URL="http://127.0.0.1:8102/rss")


def run(*args):
    return subprocess.Popen([sys.executable, "-m", *args], env=ENV)


def fake():
    return run("uvicorn", "tests.fake_bybit:app", "--port", "8102", "--log-level", "warning")


def wait(check, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if r := check():
                return r
        except httpx.HTTPError:
            pass
        time.sleep(.2)
    raise AssertionError("timed out")


web = httpx.Client(base_url=API)


def view():
    r = web.get("/api/overview")
    if r.status_code == 401:
        web.post("/api/auth/login", json={"password": "test-password-1"})
        r = web.get("/api/overview")
    return r.raise_for_status().json()


@pytest.fixture(scope="module")
def procs():
    p = dict(fake=fake(), api=run("uvicorn", "api.main:app", "--port", "8101", "--log-level", "warning"), engine=run("engine.main"))
    wait(lambda: view()["feed"]["state"] == "live" and view()["bot"]["engine_alive"], 40)
    yield p
    for x in p.values():
        x.terminate()
        x.wait()


@pytest.fixture(scope="module")
def admin(procs):
    c = httpx.Client(base_url=API)
    assert c.post("/api/auth/login", json={"password": "test-password-1"}).status_code == 200
    return c


def test_ten_live_markets_and_warning_flag(procs):
    d = view()
    syms = [m["symbol"] for m in d["markets"]]
    assert len(syms) == 10 and "TINYUSDT" not in syms and d["simulated_feed"] is True
    c = web.get("/api/klines", params=dict(symbol="BTCUSDT", interval="15")).json()
    assert len(c) == 300 and c == sorted(c, key=lambda x: x["time"])
    assert web.get("/api/klines", params=dict(symbol="NOPE")).status_code == 422


def test_engine_results_reach_the_site(procs):
    def ready():
        w = {m["symbol"]: m["wyckoff"] for m in view()["markets"]}
        return w if len(w) == 10 and all(m["wyckoff"] and m["swing"] for m in view()["markets"]) else None
    w = wait(ready)
    assert w["SOLUSDT"]["direction"] == "LONG" and w["DOGEUSDT"]["direction"] == "SHORT"
    assert w["SUIUSDT"]["direction"] == "NONE" and "false_break" in w["SUIUSDT"]["met"]
    sw = {m["symbol"]: m["swing"] for m in view()["markets"]}
    assert (sw["ETHUSDT"]["direction"], sw["BNBUSDT"]["direction"], sw["BTCUSDT"]["direction"]) == ("LONG", "SHORT", "NONE")
    assert all(m["depth"] > 50_000 for m in view()["markets"])


async def test_browser_socket_moves(procs):
    async with websockets.connect("ws://127.0.0.1:8101/ws", additional_headers={"Cookie": f"session={web.cookies['session']}"}) as ws:
        a = json.loads(await ws.recv())
        await asyncio.sleep(1.5)
        for _ in range(3):
            b = json.loads(await ws.recv())
        assert [m["last"] for m in a["markets"]] != [m["last"] for m in b["markets"]]


def test_anonymous_cannot_control(procs):
    assert httpx.post(API + "/api/bot/command", json={"command": "start"}).status_code == 401
    for path in ("overview", "events", "books", "positions", "trades", "news", "klines?symbol=BTCUSDT"):
        assert httpx.get(f"{API}/api/{path}").status_code == 401
    assert httpx.get(API + "/api/settings/risk", cookies={"session": "9999999999.bad"}).status_code == 401


async def test_socket_refuses_strangers(procs):
    for headers in ({}, {"Cookie": f"session={web.cookies['session']}", "Origin": "https://evil.example"}):
        with pytest.raises(websockets.exceptions.InvalidStatus):
            async with websockets.connect("ws://127.0.0.1:8101/ws", additional_headers=headers):
                pass


def test_news_reaches_the_site_and_agrees(procs):
    got = wait(lambda: (n := {m["symbol"]: m["news"] for m in view()["markets"]}) and n["SOLUSDT"] and n["SOLUSDT"]["reliable"] and n)
    assert (got["SOLUSDT"]["direction"], got["DOGEUSDT"]["direction"], got["ADAUSDT"]["direction"]) == ("LONG", "SHORT", "NONE")
    page = web.get("/api/news").json()
    assert len(page["items"]) == 6 and all(x["ok"] for x in page["sources"])


def test_risk_settings(admin):
    assert admin.put("/api/settings/risk", json=dict(risk_per_trade_usdt=50)).status_code == 422
    assert admin.put("/api/settings/risk", json=dict(risk_per_trade_usdt=3)).status_code == 200
    assert admin.get("/api/settings/risk").json()["risk_per_trade_usdt"] == 3


def test_engine_obeys_and_survives_a_crash(admin, procs):
    cmd = lambda c: admin.post("/api/bot/command", json={"command": c}).status_code
    assert cmd("start") == 200
    wait(lambda: view()["bot"]["actual"] == "running")
    opened = wait(lambda: (p := {(x["book"], x["symbol"]): x for x in web.get("/api/positions").json() if x["status"] == "open"}) and ("strict", "SOLUSDT") in p and p, 60)
    one = opened["strict", "SOLUSDT"]
    assert one["side"] == "LONG" and one["stop"] < one["entry"] and one["risk"] <= 3.0001 and one["margin"] <= 121 and one["leverage"] <= 5
    assert all(sum(k[0] == b for k in opened) <= 3 for b in ("strict", "no_news", "wyckoff", "swing"))
    procs["engine"].send_signal(signal.SIGKILL)
    procs["engine"].wait()
    wait(lambda: view()["bot"]["actual"] == "offline")
    procs["engine"] = run("engine.main")
    wait(lambda: view()["bot"]["actual"] == "running")
    after = {(x["book"], x["symbol"]): x["id"] for x in web.get("/api/positions").json()}
    assert after["strict", "SOLUSDT"] == one["id"] and len(after) == len(set(after))  # same position, no duplicate order
    assert view()["test"]["offline"] > 10
    assert cmd("emergency") == 200
    assert cmd("start") == 409
    wait(lambda: view()["bot"]["actual"] == "emergency")
    wait(lambda: web.get("/api/positions").json() == [])
    done = web.get("/api/trades").json()
    assert {t["reason"] for t in done} <= {"emergency", "stop_loss", "trailing_stop"} and all(t["fees"] > 0 for t in done)
    strict = web.get("/api/books").json()[0]
    assert strict["trades"] == 1 and strict["equity"] == pytest.approx(1000 + strict["expectancy"]) and strict["enough"] is False
    assert cmd("clear_emergency") == 200
    wait(lambda: view()["bot"]["actual"] == "stopped")


def test_feed_recovers_after_exchange_goes_away(admin, procs):
    procs["fake"].kill()
    procs["fake"].wait()
    wait(lambda: view()["feed"]["state"] != "live")
    procs["fake"] = fake()
    wait(lambda: view()["feed"]["state"] == "live", 40)
    codes = {e["code"] for e in admin.get("/api/events").json()}
    assert {"ws_disconnected", "ws_connected", "command_start", "risk_updated"} <= codes


def test_login_is_rate_limited(procs):
    codes = [httpx.post(API + "/api/auth/login", json={"password": "wrong"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
