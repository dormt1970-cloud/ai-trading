"use client";
import { useEffect, useRef, useState } from "react";
import { useT, type Key } from "@/lib/i18n";
import { pct, useLive, usd, when, type Book, type Test } from "@/lib/live";

const COLOR = { strict: "#9bd3f5", no_news: "#f2c14e", wyckoff: "#35c993", swing: "#d99bf0", fast: "#c4c9cf" };
const tone = (v: number | null) => (v ? (v > 0 ? "text-up" : "text-down") : "");

export function TestProgress({ test }: { test: Test | null }) {
  const { t } = useT();
  if (!test) return <section className="panel p-5"><h2 className="text-lg font-semibold">{t("test")}</h2><p className="text-dim">{t("test_wait")}</p></section>;
  const passed = (test.now - test.started) / 86400, done = passed >= test.days;
  return <section className="panel p-5"><div className="flex flex-wrap justify-between gap-x-6"><h2 className="text-lg font-semibold">{t("test")}</h2><p>{t("test_day")} <span className="num font-semibold">{Math.min(test.days, Math.floor(passed) + 1)}</span> {t("test_of")} <span className="num">{test.days}</span></p></div>
    <div className="h-2.5 rounded-full bg-raise my-3 overflow-hidden"><div className="h-full bg-ice" style={{ width: `${Math.min(100, (passed / test.days) * 100)}%` }} /></div>
    <p className="text-dim">{done ? t("test_done") : <>{t("test_off")}: <span className="num">{(test.offline / 3600).toFixed(1)}</span> {t("hours")}</>}</p></section>;
}

function Curves({ books }: { books: Book[] }) {
  const box = useRef<SVGSVGElement>(null), [w, setW] = useState(600);
  useEffect(() => { const ro = new ResizeObserver(([e]) => setW(e.contentRect.width)); ro.observe(box.current!); return () => ro.disconnect(); }, []);
  const H = 190, all = books.map((b) => [...b.curve, [Date.now() / 1000, b.equity] as [number, number]]);
  const xs = all.flat().map((p) => p[0]), ys = [...all.flat().map((p) => p[1]), 1000];
  const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1), lo = Math.min(...ys) - 1, hi = Math.max(...ys) + 1;
  const x = (v: number) => ((v - x0) / (x1 - x0)) * (w - 56), y = (v: number) => 8 + ((hi - v) / (hi - lo)) * (H - 34);
  return <svg ref={box} width="100%" height={H} direction="ltr" role="img" aria-label="Equity" className="block text-[12px]">
    <path d={`M0 ${y(1000)}H${w - 56}`} stroke="#6b727a" strokeDasharray="3 4" /><text x={w - 50} y={y(1000) + 4} fill="#a3a9b0">1,000</text>
    {all.map((pts, i) => <path key={i} d={"M" + pts.map((p) => `${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("L")} fill="none" stroke={COLOR[books[i].name]} strokeWidth={i ? 1.5 : 3} />)}
    <text x="0" y={H - 4} fill="#a3a9b0">{when(x0)}</text></svg>;
}

export function Books({ books, browser }: { books: Book[]; browser?: boolean }) {
  const { t } = useT();
  return <section className="panel p-5"><h2 className="text-lg font-semibold">{t("books")}</h2><p className="text-dim mb-4 max-w-3xl">{t(browser ? "books_browser" : "books_note")}</p>
    <Curves books={books} />
    <div className="grid gap-x-6 sm:grid-cols-2 xl:grid-cols-[repeat(auto-fit,minmax(200px,1fr))] mt-4">{books.map((b) => <article key={b.name} className="border-t border-line py-3">
      <h3 className="font-semibold flex items-center gap-2"><i className="w-4 h-1 rounded" style={{ background: COLOR[b.name] }} />{t(`b_${b.name}`)}</h3>{b.name === "fast" && <p className="text-dim">{t("fast_note")}</p>}
      <p className="text-xl"><span className={`num ${tone(b.net)}`}>{usd(b.net)} USDT</span></p>
      <dl>{([["trades", String(b.trades)], ["winrate", b.win_rate == null ? "–" : `${(b.win_rate * 100).toFixed(0)}%`], ["pf", b.profit_factor?.toFixed(2) ?? "–"], ["expect", usd(b.expectancy)], ["drawdown", pct(b.drawdown).replace("+", "")], ["fees", b.fees.toFixed(2)], ["funding", b.funding.toFixed(2)]] as [Key, string][]).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-dim">{t(k)}</dt><dd className="num">{v}</dd></div>)}</dl></article>)}</div>
  </section>;
}

export function BookTabs({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { t } = useT(), { data } = useLive();
  return <div className="flex flex-wrap gap-1 mb-4" role="group" aria-label={t("account")}>{["all", "strict", "no_news", "wyckoff", "swing", "fast"].filter((k) => k !== (data?.browser ? "strict" : "fast")).map((k) => <button key={k} aria-pressed={value === k} onClick={() => onChange(k)} className={`btn ${value === k ? "!bg-ice text-bg" : ""}`}>{t((k === "all" ? "all" : `b_${k}`) as Key)}</button>)}</div>;
}

export function Groups({ book }: { book: Book }) {
  const { t } = useT();
  return <div className="grid gap-4 md:grid-cols-2 mb-4">{(["by_symbol", "by_market"] as const).map((k) => <section key={k} className="panel p-5"><h2 className="font-semibold mb-1">{t(k)}</h2>
    {book[k].map((g) => <p key={g.name} className="flex justify-between border-t border-line py-1.5"><span>{k === "by_market" ? t((g.name === "unknown" ? "unknown" : `f_${g.name}`) as Key) : g.name} <span className="text-dim num">{g.wins}/{g.trades}</span></span><span className={`num ${tone(g.pnl)}`}>{usd(g.pnl)}</span></p>)}</section>)}</div>;
}
export { tone };
