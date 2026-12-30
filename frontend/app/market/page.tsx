"use client";
import { useRef, useState } from "react";
import { Chart } from "@/components/Chart";
import { MarketTable, Rules } from "@/components/Markets";
import { useT } from "@/lib/i18n";
import { useLive, type EngineName, type Market } from "@/lib/live";

const points = (w: Market[EngineName]) => (w?.reliable ? (w.direction !== "NONE" ? 1 : 0) + w.met.length / w.total : 0);
const rank = (m: Market) => points(m.wyckoff) + points(m.swing) + points(m.news);

export default function Page() {
  const { t } = useT();
  const { markets: rows, browser } = useLive().data!;
  const [pick, setPick] = useState(""), [engine, setEngine] = useState<EngineName>("wyckoff");
  const detail = useRef<HTMLDivElement>(null);
  const sorted = [...rows].sort((a, b) => rank(b) - rank(a) || b.score - a.score);
  const m = rows.find((x) => x.symbol === pick) ?? sorted[0];
  const select = (s: string) => { setPick(s); if (innerWidth < 768) detail.current?.scrollIntoView(); };
  return <><h1 className="text-3xl font-semibold">{t("market")}</h1><p className="text-dim mb-5 mt-1 max-w-3xl">{t("top10_note")}</p>
    {!m ? <p className="panel p-10 text-center text-dim">{t("waiting")}</p> : <div className="grid gap-4">
      <div ref={detail} className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px] scroll-mt-4">
        <section className="panel p-4 min-w-0"><h2 className="text-xl font-semibold mb-1">{m.symbol}</h2><Chart key={engine} m={m} engine={engine} /></section>
        <section className="panel p-5"><div className="grid grid-flow-col auto-cols-fr gap-1 mb-3 rounded-lg bg-bg p-1">{(["wyckoff", "swing", "news"] as const).filter((k) => !(browser && k === "news")).map((k) => <button key={k} aria-pressed={engine === k} onClick={() => setEngine(k)} className={`min-h-11 rounded-md font-medium cursor-pointer ${engine === k ? "bg-raise" : "text-dim hover:text-ink"}`}>{t(k === "news" ? "newsE" : k)}</button>)}</div><h2 className="text-dim">{t(engine === "wyckoff" ? "closed_only" : engine === "swing" ? "closed_swing" : "closed_news")}</h2><Rules m={m} engine={engine} /></section>
      </div>
      <MarketTable rows={sorted} selected={m.symbol} onSelect={select} news={!browser} />
    </div>}</>;
}
