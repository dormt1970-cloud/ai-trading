"""Collects headlines from public feeds. Nothing here decides anything: see strategies/news.py."""
import asyncio
import hashlib
import html
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime

import httpx
from defusedxml import ElementTree

from core.config import settings

log = logging.getLogger("news")
MAX_BYTES = 4_000_000


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    trust: float
    official: bool = False
    every: int = 900  # seconds


SOURCES = [
    Source("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", .8),
    Source("Cointelegraph", "https://cointelegraph.com/rss", .6),
    Source("The Block", "https://www.theblock.co/rss.xml", .8),
    Source("Decrypt", "https://decrypt.co/feed", .7),
    Source("Federal Reserve", "https://www.federalreserve.gov/feeds/press_monetary.xml", 1, True, 120),
    Source("SEC", "https://www.sec.gov/news/pressreleases.rss", 1, True, 300),
    Source("Bybit", "bybit", 1, True, 120),
]
if settings.news_test_url:
    SOURCES = [Source(f"Test {x}", f"{settings.news_test_url}/{x}", .8, every=20) for x in "ABC"]


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", text or ""))).strip()[:300]


def parse(xml: bytes) -> list[dict]:
    """RSS 2.0 and Atom. Entries without a usable date or an https link are ignored."""
    out = []
    for node in ElementTree.fromstring(xml).iter():
        if node.tag.split("}")[-1] not in ("item", "entry"):
            continue
        got = {c.tag.split("}")[-1]: c for c in node}
        link = got["link"].text or got["link"].get("href") if "link" in got else None
        when = next((got[k].text for k in ("pubDate", "published", "updated", "date") if k in got and got[k].text), None)
        title = clean(got["title"].text if "title" in got else None)
        try:
            t = parsedate_to_datetime(when.strip()) if "," in when or not when.strip()[:4].isdigit() else datetime.fromisoformat(when.strip())
            stamp = t.timestamp()
        except (ValueError, TypeError, AttributeError):
            continue
        if title and link and re.match(r"https?://", link.strip()):
            out.append(dict(title=title, url=link.strip()[:500], time=int(stamp)))
    return out


def item_id(url: str) -> str:
    return hashlib.sha256(url.split("?")[0].encode()).hexdigest()[:32]


class Collector:
    def __init__(self, bybit) -> None:
        self.bybit = bybit
        self.http = httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "ai-trading-paper-bot/1.0 (personal, non-commercial)"})
        self.next: dict[str, float] = {}
        self.good: dict[str, float] = {}
        self.error: dict[str, str] = {}
        self.etag: dict[str, dict] = {}

    async def _read(self, s: Source) -> list[dict]:
        if s.url == "bybit":
            rows = (await self.bybit.get("/v5/announcements/index", locale="en-US", limit=20))["list"]
            return [dict(title=clean(r["title"]), url=r["url"], time=int(r.get("publishTime") or r["dateTimestamp"]) // 1000) for r in rows]
        async with self.http.stream("GET", s.url, headers=self.etag.get(s.name, {})) as r:
            if r.status_code == 304:
                return []
            r.raise_for_status()
            body = b""
            async for part in r.aiter_bytes():
                body += part
                if len(body) > MAX_BYTES:
                    raise ValueError("feed too large")
            tag = r.headers.get("etag")
            if tag:
                self.etag[s.name] = {"If-None-Match": tag}
        return await asyncio.to_thread(parse, body)

    async def collect(self) -> list[dict]:
        """New reads from the sources that are due. One broken source never affects another."""
        async def one(s: Source) -> list[dict]:
            self.next[s.name] = time.time() + s.every
            try:
                rows = await self._read(s)
                self.good[s.name] = time.time()
                self.error.pop(s.name, None)
            except Exception as e:
                self.error[s.name] = f"{type(e).__name__}: {e}"[:160]
                self.next[s.name] = time.time() + min(s.every, 300)
                return []
            t = time.time()
            return [r | dict(id=item_id(r["url"]), source=s.name, trust=s.trust, official=s.official) for r in rows if t - 172_800 < r["time"] < t + 600]

        due = [s for s in SOURCES if time.time() >= self.next.get(s.name, 0)]
        return [r for rows in await asyncio.gather(*map(one, due)) for r in rows]

    def health(self) -> list[dict]:
        t = time.time()
        return [dict(name=s.name, ok=t - self.good.get(s.name, 0) < max(2400, s.every * 3), official=s.official, last=int(self.good.get(s.name, 0)) or None, error=self.error.get(s.name, "")) for s in SOURCES]
