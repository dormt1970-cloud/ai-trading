"""News engine (condition 3 of 3), free version: fixed rules, no AI.

It reads headlines, not markets. A direction needs fresh, one-sided news, seen by two
independent sources or published by an official one. No news is no direction.
"""
import re
from dataclasses import asdict, dataclass, field

from strategies import Direction, Verdict

CONDITIONS = ("relevant", "one_sided", "strong", "confirmed")
MAX_AGE_H, HALF_LIFE_H = 24, 8
MIN_SOURCES_OK = 3
NAMES = {"BTC": "bitcoin", "ETH": "ethereum|ether", "SOL": "solana", "XRP": "ripple", "DOGE": "dogecoin", "BNB": "bnb chain|binance coin", "ADA": "cardano",
         "AVAX": "avalanche", "LINK": "chainlink", "LTC": "litecoin", "DOT": "polkadot", "NEAR": "near protocol", "UNI": "uniswap", "AAVE": "aave", "TRX": "tron",
         "BCH": "bitcoin cash", "ARB": "arbitrum", "OP": "optimism", "APT": "aptos", "HYPE": "hyperliquid", "TON": "toncoin", "SHIB": "shiba inu", "XLM": "stellar",
         "HBAR": "hedera", "ZEC": "zcash", "ENA": "ethena", "TAO": "bittensor", "FIL": "filecoin", "ATOM": "cosmos", "ETC": "ethereum classic", "XMR": "monero", "PEPE": "pepe", "SUI": "sui network"}
MARKET = re.compile(r"\b(crypto|cryptocurrenc\w+|digital assets?|stablecoins?|fomc|federal reserve|fed|interest rates?|inflation|cpi|tariffs?)\b", re.I)
RULES = [(re.compile(rf"\b(?:{p})\b", re.I), w) for p, w in (
    (r"hack(?:ed|s)?|exploit(?:ed|s)?|stolen|drained|breach(?:ed)?", -1.0), (r"delist(?:s|ed|ing)?", -1.0), (r"bankrupt\w*|insolven\w+", -1.0),
    (r"sues?|sued|lawsuits?|charge[sd]|fraud|indict\w+", -.8), (r"ban(?:s|ned)?|crackdown|outlaw\w*", -.8), (r"rate hikes?|raises? (?:interest )?rates", -.8),
    (r"outflows?", -.6), (r"war|missiles?|invasion|airstrikes?|sanctions?", -.6), (r"outage|halt(?:s|ed)?", -.6), (r"delay(?:s|ed)?|rejects?|rejected|denie[sd]", -.5),
    (r"crash\w*|plunge\w*|tumbl\w+|slump\w*|sell-?off", -.3),
    (r"approv(?:es?|ed|al)", .8), (r"rate cuts?|cuts? (?:interest )?rates|lowers? rates", .8), (r"lawsuit dismissed|drops? (?:the )?(?:lawsuit|case)", 1.6), (r"inflows?", .6),
    (r"partner(?:s|ship)|integrat\w+|adopt\w*", .5), (r"strategic reserve|treasury (?:buys?|adds?)", .6), (r"upgrades?|mainnet launch", .4), (r"etf (?:launch\w*|debut\w*)", .6),
    (r"surg\w+|rall(?:y|ies|ied)|soar\w*|jump\w*|all-time high", .3))]
NEGATION = re.compile(r"\b(not|no|never|without|denies|denied|rejects?|rejected|false|fake|unlikely|could|may|might|if)\b", re.I)
STOP = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "as", "is", "at", "by", "with", "from", "after", "its", "it", "be", "that"}


def score(title: str) -> float:
    """-1 to 1. A negated or merely possible event counts for nothing: a missed signal is cheaper than a wrong one."""
    total = 0.0
    for rx, w in RULES:
        if m := rx.search(title):
            before = " ".join(title[:m.start()].split()[-4:])
            if not NEGATION.search(before):
                total += w
    return max(-1.0, min(1.0, total))


def tags(title: str, bases: list[str]) -> list[str]:
    """Coins named in the headline; '*' when it concerns the whole market."""
    out = []
    for base in bases:
        plain = re.sub(r"^10+", "", base)
        by_ticker = len(plain) >= 3 and re.search(rf"(?<![\w$]){re.escape(plain)}(?!\w)|\${re.escape(plain)}\b", title)
        name = NAMES.get(plain)
        if by_ticker and not title.isupper() or name and re.search(rf"\b(?:{name})\b(?! cash| classic)", title, re.I):
            out.append(base)
    if MARKET.search(title):
        out.append("*")
    return out


def words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in STOP}


def same_story(a: set[str], b: set[str]) -> bool:
    return bool(a and b) and len(a & b) / len(a | b) >= .5


@dataclass(frozen=True)
class NewsResult:
    verdict: Verdict
    side: str
    balance: float
    stories: list[dict] = field(default_factory=list)
    candle_time: int = 0

    def as_dict(self) -> dict:
        return asdict(self.verdict) | {k: v for k, v in asdict(self).items() if k != "verdict"} | dict(total=len(CONDITIONS))


def analyze(base: str, items: list[dict], sources_ok: int, now: float) -> NewsResult:
    """items: title, source, trust (0-1), official, time, score, tags."""
    if sources_ok < MIN_SOURCES_OK:
        return NewsResult(Verdict("news", Direction.NONE, False, "sources_down", [], list(CONDITIONS)), "NONE", 0, [], int(now))
    groups: list[dict] = []
    for it in sorted(items, key=lambda x: x["time"]):
        age = (now - it["time"]) / 3600
        if not 0 <= age <= MAX_AGE_H or not it["score"] or not (base in it["tags"] or "*" in it["tags"]):
            continue
        w = words(it["title"])
        g = next((g for g in groups if same_story(g["words"], w)), None)
        if g is None:
            groups.append(g := dict(words=w, title=it["title"], time=it["time"], sources={}, scores=[], direct=False))
        g["sources"][it["source"]] = max(g["sources"].get(it["source"], 0), it["trust"])
        g["official"] = g.get("official", False) or it["official"]
        g["scores"].append(it["score"])
        g["direct"] |= base in it["tags"]
    for g in groups:
        signs = {s > 0 for s in g["scores"]}
        mean = 0 if len(signs) > 1 else sum(g["scores"]) / len(g["scores"])  # sources contradict each other
        g["value"] = mean * max(g["sources"].values()) * (1 if g["direct"] else .5) * .5 ** ((now - g["time"]) / 3600 / HALF_LIFE_H)
    groups = [g for g in groups if g["value"]]
    if not groups:
        return NewsResult(Verdict("news", Direction.NONE, True, "missing_relevant", [], list(CONDITIONS)), "NONE", 0, [], int(now))
    up, down = sum(g["value"] for g in groups if g["value"] > 0), -sum(g["value"] for g in groups if g["value"] < 0)
    side = Direction.LONG if up >= down else Direction.SHORT
    mine = [g for g in groups if (g["value"] > 0) == (side == Direction.LONG)]
    met = {"relevant"}
    if max(up, down) >= .75 * (up + down):
        met.add("one_sided")
    if max(up, down) >= .5:
        met.add("strong")
    if len({s for g in mine for s in g["sources"]}) >= 2 or any(g["official"] for g in mine):
        met.add("confirmed")
    unmet = [k for k in CONDITIONS if k not in met]
    stories = [dict(title=g["title"], sources=sorted(g["sources"]), value=round(g["value"], 2)) for g in sorted(groups, key=lambda g: -abs(g["value"]))[:5]]
    return NewsResult(Verdict("news", side if not unmet else Direction.NONE, True, f"missing_{unmet[0]}" if unmet else "complete", [k for k in CONDITIONS if k in met], unmet),
                      str(side), round(up - down, 2), stories, int(now))
