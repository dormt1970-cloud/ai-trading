"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type Wyckoff = {
  direction: "LONG" | "SHORT" | "NONE"; side: "LONG" | "SHORT" | "NONE"; reliable: boolean; reason: string; met: string[]; unmet: string[]; total: number;
  support: number | null; resistance: number | null; invalidation: number | null; events: { kind: string; time: number; price: number }[]; candle_time: number | null;
};
export type Swing = Pick<Wyckoff, "direction" | "side" | "reliable" | "reason" | "met" | "unmet" | "total" | "candle_time"> & { level: number | null; target: number | null; frames: Record<string, string> };
export type NewsView = Pick<Wyckoff, "direction" | "side" | "reliable" | "reason" | "met" | "unmet" | "total" | "candle_time"> & { balance: number; stories: { title: string; sources: string[]; value: number }[] };
export type EngineName = "wyckoff" | "swing" | "news";
export type Test = { started: number; days: number; offline: number; now: number };
export type Group = { name: string; trades: number; pnl: number; wins: number };
export type Book = { name: BookName; engines: EngineName[]; open: number; curve: [number, number][]; trades: number; equity: number; net: number; ret: number; drawdown: number; win_rate: number | null; profit_factor: number | null; expectancy: number | null; fees: number; funding: number; enough: boolean; by_symbol: Group[]; by_market: Group[] };
export type BookName = "strict" | "no_news" | "wyckoff" | "swing" | "fast";
export type Position = { id: number; book: BookName; symbol: string; side: "LONG" | "SHORT"; status: string; created: number; opened: number | null; closed: number | null; qty: number; leverage: number; margin: number; risk: number; limit: number; entry: number | null; exit: number | null; last?: number | null; first_stop: number; stop: number; fees: number; funding: number; pnl: number | null; reason: string | null; engines: Record<string, { direction: string } | null | string> };
export type Market = { wyckoff: Wyckoff | null; swing: Swing | null; news: NewsView | null; depth: number; symbol: string; base: string; tick: string; last: number; mark: number; change: number; high: number; low: number; turnover: number; funding: number; score: number; spread_bps: number; range_pct: number };
export type Overview = {
  mode: "demo"; simulated_feed: boolean;
  /** Set when the bot runs inside this page instead of on a server. */
  browser?: boolean; source?: string;
  feed: { state: "live" | "stale" | "connecting" | "down"; lag_ms: number | null; error: string; reconnects: number };
  bot: { desired: string; actual: string; engine_alive: boolean };
  test: Test | null;
  engines: Record<EngineName, { checked: number; total: number }>;
  markets: Market[];
};
type Live = { data: Overview | null; online: boolean; admin: boolean | null; checkAdmin: () => Promise<void> };
const Ctx = createContext<Live>(null!);
export const useLive = () => useContext(Ctx);

export function LiveProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Overview | null>(null);
  const [online, setOnline] = useState(true);
  const [admin, setAdmin] = useState<boolean | null>(null);
  const checkAdmin = useCallback(async () => {
    try { setAdmin((await (await fetch("/api/auth/me")).json()).admin); } catch {}
  }, []);
  useEffect(() => { void checkAdmin(); }, [checkAdmin]);
  useEffect(() => {
    if (!admin) { setData(null); return; }
    let ws: WebSocket, retry: ReturnType<typeof setTimeout>, quiet: ReturnType<typeof setTimeout>, over = false, delay = 1000;
    const page = location.protocol === "https:" ? "wss" : "ws";
    // Behind the HTTPS proxy everything shares one address. At home the API has its own port.
    const url = process.env.NEXT_PUBLIC_WS_URL || (location.port ? `${page}://${location.hostname}:8000/ws` : `${page}://${location.host}/ws`);
    const open = () => {
      ws = new WebSocket(url);
      const watch = () => { clearTimeout(quiet); quiet = setTimeout(() => ws.close(), 6000); };
      watch();
      ws.onmessage = (e) => { setData(JSON.parse(e.data)); setOnline(true); delay = 1000; watch(); };
      ws.onclose = () => { clearTimeout(quiet); if (over) return; setOnline(false); void checkAdmin(); retry = setTimeout(open, delay); delay = Math.min(delay * 2, 15000); };
    };
    open();
    return () => { over = true; clearTimeout(retry); clearTimeout(quiet); ws.close(); };
  }, [admin, checkAdmin]);
  return <Ctx.Provider value={{ data, online, admin, checkAdmin }}>{children}</Ctx.Provider>;
}

/** Reads an API address again every `every` milliseconds. Keeps the last answer when one read fails. */
export function useApi<T>(path: string, every: number): T | null {
  const [v, set] = useState<T | null>(null);
  useEffect(() => {
    let over = false;
    const load = async () => { try { const r = await fetch(path); if (r.ok && !over) set(await r.json()); } catch {} };
    void load();
    const id = setInterval(load, every);
    return () => { over = true; clearInterval(id); };
  }, [path, every]);
  return v;
}

export async function send(path: string, method: string, body?: unknown): Promise<number> {
  try { return (await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined })).status; } catch { return 0; }
}
export const decimals = (tick: string) => (tick.split(".")[1] ?? "").length;
export const price = (v: number | undefined, tick: string) => v == null ? "–" : v.toLocaleString("en-US", { minimumFractionDigits: decimals(tick), maximumFractionDigits: decimals(tick) });
export const pct = (v: number | undefined, d = 2) => v == null ? "–" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%`;
export const compact = (v: number | undefined) => v == null ? "–" : v.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 });
export const usd = (v: number | null | undefined, d = 2) => v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(d)}`;
export const auto = (v: number | null | undefined) => v == null ? "–" : v.toLocaleString("en-US", { maximumSignificantDigits: 6 });
export const when = (s: number | string | null) => s == null ? "–" : new Date(typeof s === "number" ? s * 1000 : s).toLocaleString("en-GB", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
