"use client";
import { useEffect, useState } from "react";
import { useT } from "@/lib/i18n";
import { send, useLive } from "@/lib/live";

const MAX = { risk_per_trade_usdt: [5, "any", 0.1], max_open_positions: [3, "1", 1], max_leverage: [5, "any", 1], max_margin_pct: [12, "any", 0.1] } as const;
type Risk = Record<keyof typeof MAX, number>;

export default function Page() {
  const { t } = useT();
  const { admin } = useLive();
  const [risk, setRisk] = useState<Risk | null>(null), [msg, setMsg] = useState<"" | "saved" | "eother">("");
  useEffect(() => { if (admin) fetch("/api/settings/risk").then((r) => (r.ok ? r.json() : null)).then(setRisk).catch(() => setMsg("eother")); else setRisk(null); }, [admin]);
  return <><h1 className="text-3xl font-semibold mb-5">{t("settings")}</h1>
    <div className="grid gap-4 lg:grid-cols-2 items-start">
      <section className="panel p-5"><h2 className="text-lg font-semibold">{t("risk_title")}</h2>
        {!risk ? <p className="text-dim">{t("loading")}</p> : <form onSubmit={async (e) => { e.preventDefault(); const f = new FormData(e.currentTarget); setMsg((await send("/api/settings/risk", "PUT", Object.fromEntries(Object.keys(MAX).map((k) => [k, Number(f.get(k))])))) === 200 ? "saved" : "eother"); }}>
          <p className="text-dim mb-4">{t("risk_note")}</p>
          {(Object.keys(MAX) as (keyof Risk)[]).map((k) => <div key={k} className="mb-4"><label htmlFor={k} className="flex justify-between gap-3 mb-1"><span>{t(k)}</span><span className="text-dim">{t("max")} <span className="num">{MAX[k][0]}</span></span></label>
            <input id={k} name={k} type="number" inputMode="decimal" required dir="ltr" min={MAX[k][2]} max={MAX[k][0]} step={MAX[k][1]} defaultValue={risk[k]} onChange={() => setMsg("")} className="field" /></div>)}
          <button className="btn !bg-ice text-bg">{t("save")}</button> <span role="status" className={msg === "saved" ? "text-up" : "text-down"}>{msg && t(msg)}</span></form>}
      </section>
      <section className="panel p-5"><h2 className="text-lg font-semibold">{t("api_title")}</h2><p className="text-dim">{t("api_note")}</p></section>
    </div></>;
}
