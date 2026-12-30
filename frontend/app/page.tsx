"use client";
import { useState } from "react";
import { Books, TestProgress, tone } from "@/components/Books";
import { Bot, Events } from "@/components/Bot";
import { Chart } from "@/components/Chart";
import { Price, Watchlist } from "@/components/Markets";
import { useT } from "@/lib/i18n";
import { pct, useApi, useLive, usd, type Book } from "@/lib/live";

export default function Page() {
  const { t } = useT();
  const { markets, engines, test, browser } = useLive().data!;
  const books = useApi<Book[]>("/api/books", 5000), main = books?.[0];
  const [pick, setPick] = useState("");
  const m = markets.find((x) => x.symbol === pick) ?? markets[0];
  const kpi = main && ([["pnl", usd(main.net), tone(main.net)], ["ret", pct(main.ret), tone(main.net)], ["winrate", main.win_rate == null ? "–" : `${(main.win_rate * 100).toFixed(0)}%`, ""], ["drawdown", pct(main.drawdown).replace("+", ""), ""], ["trades", main.trades, ""], ["open_now", main.open, ""]] as const);
  return <div className="grid gap-4">
    <h1 className="sr-only">{t("dashboard")}</h1>
    <section className="flex flex-wrap gap-x-10 gap-y-4 items-end">
      <div><p className="text-dim">{t("equity")}</p><p className="text-4xl font-semibold"><span className="num inline-block">{main ? main.equity.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "–"} USDT</span></p></div>
      <dl className="flex flex-wrap gap-x-8 gap-y-2">{kpi?.map(([k, v, c]) => <div key={k}><dt className="text-dim">{t(k)}</dt><dd className={`text-xl num text-start ${c}`}>{v}</dd></div>)}</dl>
      <p className="text-dim basis-full -mt-2">{t(browser ? "equity_browser" : "equity_note")} {main && !main.enough && <span className="text-warn">{t("few")}</span>}</p>
    </section>
    <div className="grid gap-4 lg:grid-cols-[330px_minmax(0,1fr)] items-start">
      <Bot />
      <div className="grid gap-4">{!browser && <TestProgress test={test} />}
        <section className="panel p-5"><h2 className="text-lg font-semibold">{t("gate")}</h2><p className="text-dim mb-3">{t(browser ? "gate_browser" : "gate_note")}</p>
          <ol className="grid gap-2 grid-cols-2 sm:grid-cols-4">{(["wyckoff", "swing", "news"] as const).filter((k) => !(browser && k === "news")).map((k) => <li key={k} className={`rounded-lg border p-3 ${engines[k].checked ? "border-ice" : "border-warn"}`}><p className="font-semibold">{t(k === "news" ? "newsE" : k)}</p><p className="text-dim">{t("checked")} <span className="num">{engines[k].checked}/{engines[k].total}</span></p></li>)}
            <li className="rounded-lg border border-ice p-3"><p className="font-semibold">{t("risk")}</p><p className="text-dim">{t("risk_ok")}</p></li></ol></section></div>
    </div>
    {books && <Books books={books} browser={browser} />}
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_330px]">
      <section className="panel p-4 min-w-0">{m ? <><div className="flex flex-wrap items-baseline gap-x-3 mb-1"><h2 className="text-xl font-semibold">{m.symbol}</h2><span className="text-2xl"><Price m={m} /></span><span className={`num ${m.change >= 0 ? "text-up" : "text-down"}`}>{pct(m.change)}</span></div><Chart m={m} /></> : <p className="text-dim text-center py-40">{t("waiting")}</p>}</section>
      <Watchlist rows={markets} selected={m?.symbol ?? ""} onSelect={setPick} />
    </div>
    <Events />
  </div>;
}
