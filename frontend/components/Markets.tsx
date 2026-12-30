"use client";
import { useEffect, useRef, useState } from "react";
import { useT, type Key } from "@/lib/i18n";
import { compact, pct, price, usd, type EngineName, type Market, type NewsView, type Swing, type Wyckoff } from "@/lib/live";

const tone = (v: number) => (v > 0 ? "text-up" : v < 0 ? "text-down" : "");

export function Price({ m }: { m: Market }) {
  const prev = useRef(m.last), [f, setF] = useState({ n: 0, c: "" });
  useEffect(() => { if (m.last !== prev.current) { const c = m.last > prev.current ? "text-up" : "text-down"; prev.current = m.last; setF((x) => ({ n: x.n + 1, c })); } }, [m.last]);
  return <span key={f.n} className={`num px-1 ${f.n ? "flash " + f.c : ""}`}>{price(m.last, m.tick)}</span>;
}

export function Watchlist({ rows, selected, onSelect }: { rows: Market[]; selected: string; onSelect: (s: string) => void }) {
  const { t } = useT();
  return <section className="panel p-3">
    <h2 className="text-lg font-semibold px-2 pt-1 pb-2">{t("top10")}</h2>
    {rows.map((m) => <button key={m.symbol} aria-pressed={m.symbol === selected} onClick={() => onSelect(m.symbol)} className={`w-full grid grid-cols-[1fr_auto_74px] items-center gap-2 min-h-11 px-2 rounded-lg cursor-pointer ${m.symbol === selected ? "bg-raise" : "hover:bg-raise/50"}`}>
      <span className="text-start font-medium">{m.base}</span><Price m={m} /><span className={`num text-end ${tone(m.change)}`}>{pct(m.change)}</span></button>)}
  </section>;
}

export function Badge({ w }: { w: Wyckoff | Swing | NewsView | null }) {
  const { t } = useT();
  if (!w) return <span className="text-dim">{t("not_checked")}</span>;
  if (!w.reliable) return <span className="text-warn">{t("unreliable_short")}</span>;
  if (w.direction !== "NONE") return <span className={`rounded-md px-2.5 py-1 font-semibold text-bg ${w.direction === "LONG" ? "bg-up" : "bg-down"}`}>{t(`d_${w.direction}`)}</span>;
  return <span className="inline-flex items-center gap-2"><span className="flex gap-0.5" aria-hidden>{Array.from({ length: w.total }, (_, i) => <i key={i} className={`w-1.5 h-4 rounded-sm ${i < w.met.length ? "bg-ice" : "bg-line"}`} />)}</span><span className="num">{w.met.length}/{w.total}</span>{w.side !== "NONE" && <span className="text-dim">{t(`d_${w.side}`)}</span>}</span>;
}

const RULES = { wyckoff: ["trend", "range", "false_break", "reentry", "volume", "retest", "strength", "fresh"], swing: ["trend_4h", "structure_1h", "room", "breakout", "retest", "timing"], news: ["relevant", "one_sided", "strong", "confirmed"] };
const LABEL = { wyckoff: "c", swing: "s" } as const;
const TF: Record<string, string> = { "240": "4H", "60": "1H", "15": "15M" };

export function Rules({ m, engine }: { m: Market; engine: EngineName }) {
  const { t } = useT();
  const w = m[engine];
  if (!w || !w.reliable || (w.side === "NONE" && engine !== "news")) return <p className="text-dim mt-2">{t(!w ? "not_checked" : !w.reliable ? "unreliable" : "no_range")}</p>;
  const levels = engine === "wyckoff" ? ([["resistance", m.wyckoff!.resistance], ["support", m.wyckoff!.support], ["invalid", m.wyckoff!.invalidation]] as const) : engine === "swing" ? ([["level", m.swing!.level], ["target", m.swing!.target]] as const) : [];
  return <>
    <p className={`text-2xl font-semibold mt-1 ${w.direction === "LONG" ? "text-up" : w.direction === "SHORT" ? "text-down" : ""}`}>{t(`d_${w.direction}`)}</p>
    <p className="text-dim mb-3">{w.direction !== "NONE" ? `${t(engine === "news" ? "newsE" : engine)} ${t("agree")}` : w.side === "NONE" ? "" : `${t("toward")}${t("toward").endsWith("-") ? "" : " "}${t(`d_${w.side}` as Key)}`}</p>
    {engine === "swing" && <dl className="grid grid-cols-3 gap-2 mb-3">{Object.entries(m.swing!.frames).sort((a, b) => Number(b[0]) - Number(a[0])).map(([f, s]) => <div key={f}><dt className="text-dim"><span className="num">{TF[f]}</span></dt><dd className={s.includes("bull") ? "text-up" : s.includes("bear") ? "text-down" : ""}>{t(`f_${s}` as Key)}</dd></div>)}</dl>}
    <ul>{RULES[engine].map((k) => { const ok = w.met.includes(k); return <li key={k} className={`flex gap-3 py-2 border-t border-line ${ok ? "" : "text-dim"}`}><span className={`w-4 shrink-0 ${ok ? "text-up" : "text-down"}`} role="img" aria-label={ok ? "yes" : "no"}>{ok ? "✓" : "×"}</span>{t((engine === "news" ? `n_${k}` : `${LABEL[engine]}_${k}_${w.side}`) as Key)}</li>; })}</ul>
    {engine === "news" && m.news!.stories.length > 0 && <><h3 className="font-semibold mt-4">{t("stories")}</h3><ul dir="ltr">{m.news!.stories.map((x) => <li key={x.title} className="py-2 border-t border-line text-[14px]"><span className={x.value > 0 ? "text-up" : "text-down"}>{usd(x.value)}</span> {x.title} <span className="text-dim">{x.sources.join(", ")}</span></li>)}</ul></>}
    <dl className="mt-3">{levels.map(([k, v]) => v != null && <div key={k} className="flex justify-between py-0.5"><dt className="text-dim">{t(k)}</dt><dd className="num">{price(v, m.tick)}</dd></div>)}</dl>
  </>;
}

export function MarketTable({ rows, selected, onSelect, news = true }: { rows: Market[]; selected: string; onSelect: (s: string) => void; news?: boolean }) {
  const { t } = useT();
  return <>
    <div className="hidden md:block panel overflow-x-auto"><table className="w-full whitespace-nowrap">
      <thead><tr className="text-dim">{(["symbol", "wyckoff", "swing", "newsE", "price", "change", "score", "turnover", "depth", "spread", "range", "funding"] as const).filter((k) => news || k !== "newsE").map((k) => <th key={k} className="text-start font-normal px-3 py-3">{t(k)}</th>)}</tr></thead>
      <tbody>{rows.map((m) => <tr key={m.symbol} onClick={() => onSelect(m.symbol)} className={`border-t border-line cursor-pointer [&>td]:px-3 [&>td]:py-1 ${m.symbol === selected ? "bg-raise" : "hover:bg-raise/50"}`}>
        <td><button aria-pressed={m.symbol === selected} className="font-medium min-h-10 cursor-pointer">{m.symbol}</button></td><td><Badge w={m.wyckoff} /></td><td><Badge w={m.swing} /></td>{news && <td><Badge w={m.news} /></td>}<td><Price m={m} /></td><td><span className={`num ${tone(m.change)}`}>{pct(m.change)}</span></td>
        <td><span className="num">{m.score.toFixed(0)}</span></td><td><span className="num">{compact(m.turnover)}</span></td><td><span className="num">{compact(m.depth)}</span></td><td><span className="num">{m.spread_bps.toFixed(2)}</span></td><td><span className="num">{m.range_pct.toFixed(1)}%</span></td><td><span className="num">{pct(m.funding, 4)}</span></td></tr>)}</tbody>
    </table></div>
    <div className="md:hidden grid gap-2">{rows.map((m) => <button key={m.symbol} aria-pressed={m.symbol === selected} onClick={() => onSelect(m.symbol)} className={`rounded-[10px] p-4 text-start cursor-pointer ${m.symbol === selected ? "bg-raise" : "bg-panel"}`}>
      <span className="flex justify-between text-lg"><b className="font-semibold">{m.symbol}</b><Price m={m} /></span>
      <span className="grid grid-cols-[72px_1fr] gap-y-2 items-center my-2"><span className="text-dim">Wyckoff</span><span><Badge w={m.wyckoff} /></span><span className="text-dim">Swing</span><span><Badge w={m.swing} /></span>{news && <><span className="text-dim">{t("newsE")}</span><span><Badge w={m.news} /></span></>}</span>
      <span className="grid grid-cols-2 gap-x-6 mt-2 text-[14px]">{[[t("change"), pct(m.change)], [t("turnover"), compact(m.turnover)], [t("depth"), compact(m.depth)], [t("spread"), m.spread_bps.toFixed(2)]].map(([k, v]) => <span key={k} className="flex justify-between gap-2"><span className="text-dim">{k}</span><span className="num">{v}</span></span>)}</span></button>)}</div>
  </>;
}
