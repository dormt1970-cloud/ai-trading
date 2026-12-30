"use client";
import { useState } from "react";
import { BookTabs, Groups, tone } from "@/components/Books";
import { useT, type Key } from "@/lib/i18n";
import { auto, useApi, usd, when, type Book, type Position } from "@/lib/live";

export default function Page() {
  const { t } = useT();
  const [book, setBook] = useState("all");
  const rows = useApi<Position[]>("/api/trades", 5000)?.filter((p) => book === "all" || p.book === book);
  const stats = useApi<Book[]>("/api/books", 10000)?.find((b) => b.name === book);
  const verdicts = (p: Position) => (["wyckoff", "swing", "news"] as const).map((k) => { const e = p.engines[k], d = e && typeof e === "object" ? e.direction : "NONE"; return <span key={k} className="me-3"><span className="text-dim">{t(k === "news" ? "newsE" : k)}</span> <span className={d === "LONG" ? "text-up" : d === "SHORT" ? "text-down" : "text-dim"}>{d === "NONE" ? "–" : t(`d_${d}` as Key)}</span></span>; });
  return <><h1 className="text-3xl font-semibold mb-4">{t("history")}</h1><BookTabs value={book} onChange={setBook} />
    {stats && stats.trades > 0 && <Groups book={stats} />}
    {!rows ? <p className="text-dim">{t("loading")}</p> : !rows.length ? <section className="panel px-6 py-16 text-center"><h2 className="text-xl font-semibold mb-1">{t("history_empty")}</h2><p className="text-dim max-w-md mx-auto">{t("history_note")}</p></section> :
      <div className="grid gap-2">{rows.map((p) => <article key={p.id} className="panel p-4 grid gap-x-6 gap-y-2 md:grid-cols-[1.2fr_1.6fr_1.4fr_auto] items-center">
        <div><h2 className="font-semibold">{p.symbol} <span className={p.side === "LONG" ? "text-up" : "text-down"}>{t(`d_${p.side}`)}</span></h2><p className="text-dim">{t(`b_${p.book}`)}</p></div>
        <div><p><span className="num">{auto(p.entry)} → {auto(p.exit)}</span></p><p className="text-dim num text-start">{when(p.opened)} – {when(p.closed)}</p></div>
        <div><p>{t(`r_${p.reason}` as Key)}</p><p>{verdicts(p)}</p></div>
        <div className="md:text-end"><p className={`num text-xl font-semibold text-start ${tone(p.pnl)}`}>{usd(p.pnl)}</p><p className="text-dim">{t("fees")} <span className="num">{p.fees.toFixed(2)}</span> · {t("funding")} <span className="num">{p.funding.toFixed(2)}</span></p></div></article>)}</div>}</>;
}
