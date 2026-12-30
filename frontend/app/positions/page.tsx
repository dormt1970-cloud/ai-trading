"use client";
import { useState } from "react";
import { BookTabs, tone } from "@/components/Books";
import { useT } from "@/lib/i18n";
import { auto, useApi, usd, when, type Position } from "@/lib/live";

export default function Page() {
  const { t } = useT();
  const [book, setBook] = useState("all");
  const rows = useApi<Position[]>("/api/positions", 2000)?.filter((p) => book === "all" || p.book === book);
  return <><h1 className="text-3xl font-semibold mb-4">{t("positions")}</h1><BookTabs value={book} onChange={setBook} />
    {!rows ? <p className="text-dim">{t("loading")}</p> : !rows.length ? <section className="panel px-6 py-16 text-center"><h2 className="text-xl font-semibold mb-1">{t("positions_empty")}</h2><p className="text-dim max-w-md mx-auto">{t("positions_note")}</p></section> :
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{rows.map((p) => <article key={p.id} className="panel p-5">
        <div className="flex justify-between items-baseline"><h2 className="text-lg font-semibold">{p.symbol} <span className={p.side === "LONG" ? "text-up" : "text-down"}>{t(`d_${p.side}`)}</span></h2>{p.status === "open" && <span className={`num text-xl font-semibold ${tone(p.pnl)}`}>{usd(p.pnl)}</span>}</div>
        <p className="text-dim mb-2">{t(`b_${p.book}`)}</p>
        {p.status === "pending" ? <p>{t("waiting_fill")} <span className="num">{auto(p.limit)}</span></p> : null}
        <dl>{([["entry", auto(p.entry)], ["now", auto(p.last)], ["stopc", auto(p.stop)], ["size", `${auto(p.qty)} (${auto(p.qty * (p.last ?? p.limit))} USDT)`], ["lev", `${p.leverage}x`], ["opened", when(p.opened)]] as const).map(([k, v]) => <div key={k} className="flex justify-between gap-3 border-t border-line py-1"><dt className="text-dim">{t(k)}</dt><dd className="num">{v}</dd></div>)}</dl></article>)}</div>}</>;
}
