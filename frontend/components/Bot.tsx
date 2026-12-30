"use client";
import { useEffect, useState } from "react";
import { useT, type Key } from "@/lib/i18n";
import { send, useApi, useLive, when } from "@/lib/live";

const TONE: Record<string, string> = { running: "text-up", paused: "text-warn", stopped: "text-ink", emergency: "text-down", offline: "text-down" };

export function Bot() {
  const { t } = useT();
  const { data, online, admin, checkAdmin } = useLive();
  const [err, setErr] = useState(false), [busy, setBusy] = useState(false), [sure, setSure] = useState(false);
  useEffect(() => { if (!sure) return; const id = setTimeout(() => setSure(false), 5000); return () => clearTimeout(id); }, [sure]);
  const { desired, actual } = data!.bot;
  const go = (command: string) => async () => { setBusy(true); const code = await send("/api/bot/command", "POST", { command }); setErr(code !== 200); if (code === 401) await checkAdmin(); setBusy(false); };
  const off = !admin || !online || busy, alarm = desired === "emergency";
  return <section className="panel p-5">
    <h2 className="text-dim">{t("bot")}</h2>
    <p className={`text-2xl font-semibold ${TONE[actual]}`}>{t(`s_${actual}` as Key)}</p>
    <p className="text-dim min-h-6 mb-3">{actual !== desired && actual !== "offline" ? t("pending") : actual === "running" ? t("s_running_note") : actual === "paused" || actual === "stopped" ? t("s_paused_note") : ""}</p>
    <div className="grid grid-cols-3 gap-2">
      <button className="btn" disabled={off || alarm || desired === "running"} onClick={go("start")}>{t("start")}</button>
      <button className="btn" disabled={off || alarm || desired !== "running"} onClick={go("pause")}>{t("pause")}</button>
      <button className="btn" disabled={off || alarm || desired === "stopped"} onClick={go("stop")}>{t("stop")}</button>
      {alarm ? <button className="btn col-span-3" disabled={off} onClick={go("clear_emergency")}>{t("clear_emergency")}</button>
        : <button className="btn col-span-3 !bg-down text-bg !font-semibold" disabled={off} onClick={() => { if (sure) { setSure(false); void go("emergency")(); } else setSure(true); }}>{sure ? t("confirm_em") : t("emergency")}</button>}
    </div>
    {err && <p role="alert" className="text-down mt-2">{t("eother")}</p>}
  </section>;
}

type Ev = { id: number; at: string; level: string; source: string; code: string; detail: string };
export function Events() {
  const { t } = useT();
  const rows = useApi<Ev[]>("/api/events", 4000);
  return <section className="panel p-5">
    <h2 className="text-lg font-semibold mb-2">{t("events")}</h2>
    {!rows?.length ? <p className="text-dim">{t("events_none")}</p> :
      <ul className="max-h-72 overflow-y-auto" dir="ltr">{rows.map((e) => <li key={e.id} className="flex gap-3 py-1.5 border-t border-line first:border-0 text-[14px]">
        <time className="num text-dim shrink-0">{when(e.at)}</time>
        <span className="min-w-0 break-words"><span className={e.level === "error" ? "text-down" : e.level === "warn" ? "text-warn" : ""}>{e.code.replaceAll("_", " ")}</span> <span className="text-dim">{e.detail}</span></span></li>)}</ul>}
  </section>;
}
