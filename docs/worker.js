// The bot's engine room. Prices come straight from the exchange to this browser.
// Every answer is turned into Bybit's format, because the Python engines read that.
let PYODIDE = "https://cdn.jsdelivr.net/npm/pyodide@314.0.8/";
const cfg = Object.fromEntries(new URLSearchParams(location.search));
if (cfg.pyodide) PYODIDE = cfg.pyodide;
const BYBIT = cfg.bybit || "https://api.bybit.com", BYBIT_WS = cfg.bybitws || "wss://stream.bybit.com/v5/public/linear";
const OKX = cfg.okx || "https://www.okx.com", OKX_WS = cfg.okxws || "wss://ws.okx.com:8443/ws/v5/public";

const get = async (url) => {
  const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 15000);
  try {
    const r = await fetch(url, { signal: stop.signal });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } finally { clearTimeout(timer); }
};
const q = (o) => new URLSearchParams(o).toString();

const bybit = {
  name: "Bybit", ws: BYBIT_WS,
  async call(path, o) {
    const b = await get(`${BYBIT}/v5/market/${path}?${q({ category: "linear", ...o })}`);
    if (b.retCode !== 0) throw new Error(`Bybit ${b.retCode}: ${b.retMsg}`);
    return b.result;
  },
  async instruments() {
    let all = [], cursor = "";
    for (let i = 0; i < 20; i++) {
      const r = await this.call("instruments-info", cursor ? { limit: 1000, cursor } : { limit: 1000 });
      all = all.concat(r.list); cursor = r.nextPageCursor;
      if (!cursor) break;
    }
    return all;
  },
  tickers() { return this.call("tickers", {}).then((r) => r.list); },
  orderbook({ symbol }) { return this.call("orderbook", { symbol, limit: 500 }); },
  klines({ symbol, interval, limit }) { return this.call("kline", { symbol, interval, limit }).then((r) => r.list); },
  funding({ symbol, start, end }) { return this.call("funding/history", { symbol, startTime: start + 1, endTime: end, limit: 200 }).then((r) => r.list.map((x) => [x.fundingRateTimestamp, x.fundingRate])); },
  sub: (s, on) => JSON.stringify({ op: on ? "subscribe" : "unsubscribe", args: s.map((x) => `tickers.${x}`) }),
  ping: '{"op":"ping"}',
  read(m) { return m.topic?.startsWith("tickers.") ? [m.topic.slice(8), { bid: m.data.bid1Price, ask: m.data.ask1Price, last: m.data.lastPrice, change: m.data.price24hPcnt, turnover: m.data.turnover24h, funding: m.data.fundingRate }] : null; },
};

// OKX lists tokenised shares beside coins, so only well-known coins are allowed there.
const COINS = new Set("BTC ETH SOL XRP DOGE BNB ADA AVAX LINK LTC DOT NEAR UNI AAVE TRX BCH ARB OP APT HYPE TON SHIB XLM HBAR ZEC ENA TAO FIL ATOM ETC PEPE SUI ICP INJ SEI TIA WLD CRV LDO ONDO JUP RENDER FET ALGO POL".split(" "));
const okxId = (s) => s.replace(/USDT$/, "-USDT-SWAP"), okxSym = (id) => id.replace("-USDT-SWAP", "USDT");
const okx = {
  name: "OKX", ws: OKX_WS, size: {},
  async call(path, o) {
    const b = await get(`${OKX}/api/v5/${path}?${q(o)}`);
    if (b.code !== "0") throw new Error(`OKX ${b.code}: ${b.msg}`);
    return b.data;
  },
  async instruments() {
    const list = (await this.call("public/instruments", { instType: "SWAP" })).filter((x) => x.instId.endsWith("-USDT-SWAP") && x.settleCcy === "USDT" && COINS.has(x.instId.split("-")[0]));
    const coins = (x, n) => String(Number((Number(x.ctVal) * Number(x.ctMult || 1) * Number(n)).toPrecision(12)));
    for (const x of list) this.size[x.instId] = Number(x.ctVal) * Number(x.ctMult || 1);
    return list.map((x) => ({
      symbol: okxSym(x.instId), baseCoin: x.instId.split("-")[0], quoteCoin: "USDT", settleCoin: "USDT", contractType: "LinearPerpetual", status: x.state === "live" ? "Trading" : "Closed", symbolType: "",
      launchTime: x.listTime || "0", priceFilter: { tickSize: x.tickSz }, lotSizeFilter: { qtyStep: coins(x, x.lotSz), minOrderQty: coins(x, x.minSz), maxMktOrderQty: coins(x, x.maxMktSz || 1e6), minNotionalValue: "5" },
    }));
  },
  row(x) {
    const last = Number(x.last), open = Number(x.open24h);
    return { symbol: okxSym(x.instId), lastPrice: x.last, bid1Price: x.bidPx, ask1Price: x.askPx, highPrice24h: x.high24h, lowPrice24h: x.low24h, turnover24h: String(Number(x.volCcy24h) * last), price24hPcnt: open ? String(last / open - 1) : "0" };
  },
  async tickers() { return (await this.call("market/tickers", { instType: "SWAP" })).filter((x) => x.instId.endsWith("-USDT-SWAP")).map(this.row); },
  async orderbook({ symbol }) {
    const id = okxId(symbol), k = this.size[id], b = (await this.call("market/books", { instId: id, sz: 400 }))[0], f = (s) => s.map((x) => [x[0], String(Number(x[1]) * k)]);
    return { s: symbol, b: f(b.bids), a: f(b.asks) };
  },
  async klines({ symbol, interval, limit }) {
    const bar = { 1: "1m", 5: "5m", 15: "15m", 60: "1H", 240: "4H", D: "1Dutc" }[interval];
    return (await this.call("market/candles", { instId: okxId(symbol), bar, limit: Math.min(300, limit) })).map((c) => [c[0], c[1], c[2], c[3], c[4], c[6], c[7]]);
  },
  async funding({ symbol, start, end }) { return (await this.call("public/funding-rate-history", { instId: okxId(symbol) })).filter((x) => +x.fundingTime > start && +x.fundingTime <= end).map((x) => [x.fundingTime, x.realizedRate || x.fundingRate]); },
  sub: (s, on) => JSON.stringify({ op: on ? "subscribe" : "unsubscribe", args: s.map((x) => ({ channel: "tickers", instId: okxId(x) })) }),
  ping: "ping",
  read(m) { if (m.arg?.channel !== "tickers" || !m.data) return null; const r = okx.row(m.data[0]); return [r.symbol, { bid: r.bid1Price, ask: r.ask1Price, last: r.lastPrice, change: r.price24hPcnt, turnover: r.turnover24h }]; },
};

let source = null, ws = null, wanted = [], timer = 0, heard = 0, wait = 1000;
const quotes = {};
const tell = (type, value) => postMessage({ type, value });

// Bybit first, as specified. OKX only if Bybit cannot be read from here.
async function pick() {
  const why = [];
  for (const s of [bybit, okx]) {
    try { if ((await s.tickers()).length > 5) { source = s; tell("source", s.name); return; } } catch (e) { why.push(`${s.name}: ${e.name === "TypeError" ? "blocked or offline" : e.message}`); }
  }
  throw new Error(why.join(" | ") || "no exchange answered");
}
async function ask(what, args) {
  try {
    if (!source) await pick();
    return JSON.stringify({ data: await source[what](JSON.parse(args)) });
  } catch (e) { return JSON.stringify({ error: String(e.message || e) }); }
}
function connect() {
  clearInterval(timer);
  if (ws) { ws.onclose = null; ws.close(); ws = null; }
  if (!source || !wanted.length) { setTimeout(connect, 1000); return; }
  const mine = ws = new WebSocket(source.ws), read = source.read;
  heard = Date.now();
  let beat = 0;
  mine.onopen = () => mine.send(source.sub(wanted, true));
  mine.onmessage = (e) => {
    heard = Date.now();
    if (e.data === "pong") return;
    const got = read(JSON.parse(e.data));
    if (!got) return;
    wait = 1000;
    const row = quotes[got[0]] ??= {};
    for (const [k, v] of Object.entries(got[1])) if (v !== undefined && v !== "") row[k] = Number(v); // changes only: keep the rest
    row.at = Date.now() / 1000;
  };
  mine.onclose = () => { clearInterval(timer); setTimeout(connect, wait); wait = Math.min(wait * 2, 20000); };
  timer = setInterval(() => {
    if (Date.now() - heard > 25000) { mine.onclose = null; connect(); return; }
    if (++beat % 4 === 0 && mine.readyState === 1) mine.send(source.ping);
  }, 5000);
}
function follow(json) {
  const next = JSON.parse(json), gone = wanted.filter((x) => !next.includes(x)), fresh = next.filter((x) => !wanted.includes(x));
  wanted = next;
  for (const x of gone) delete quotes[x];
  if (ws?.readyState !== 1) return;
  if (gone.length) ws.send(source.sub(gone, false));
  if (fresh.length) ws.send(source.sub(fresh, true));
}
const ready = () => JSON.stringify(Object.fromEntries(Object.entries(quotes).filter(([, r]) => r.bid && r.ask && r.last)));

let bot = null;
onmessage = async ({ data }) => {
  if (data.type === "wake") { if (bot && Date.now() - heard > 8000) { wait = 1000; connect(); } return; }
  if (data.type === "ask") { postMessage({ type: "answer", id: data.id, value: await bot.ask(data.path, data.body || "") }); return; }
  try {
    tell("step", 1);
    const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
    const py = await loadPyodide({ indexURL: PYODIDE });
    tell("step", 2);
    const files = await (await fetch("python.json?v=mya0xhx4")).json();
    for (const [name, text] of Object.entries(files)) { const dir = "/bot/" + name.split("/").slice(0, -1).join("/"); py.FS.mkdirTree(dir); py.FS.writeFile("/bot/" + name, text); }
    py.runPython("import sys; sys.path.insert(0, '/bot')");
    bot = py.pyimport("bot").Bot(ask, ready, follow, (json) => tell("save", json), data.saved || "");
    bot.start();
    connect();
    tell("step", 3);
    const view = py.runPython("import json\nlambda b: json.dumps(b.overview())");
    setInterval(() => tell("overview", view(bot)), 700);
  } catch (e) { tell("fatal", String(e.message || e)); }
};
