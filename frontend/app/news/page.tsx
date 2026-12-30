"use client";
import { useT } from "@/lib/i18n";
import { useApi, when } from "@/lib/live";

type Data = { sources: { name: string; ok: boolean; official: boolean; last: number | null; error: string }[]; items: { id: string; at: string; source: string; official: boolean; trust: number; title: string; url: string; score: number; tags: string[] }[] };

export default function Page() {
  const { t } = useT();
  const d = useApi<Data>("/api/news", 15000);
  return <><h1 className="text-3xl font-semibold">{t("news")}</h1><p className="text-dim mt-1 mb-4 max-w-3xl">{t("rules_note")}</p>
    <section className="panel p-5 mb-4"><h2 className="font-semibold mb-2">{t("sources")}</h2><ul className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-3">{d?.sources.map((s) => <li key={s.name} title={s.error} className="flex justify-between py-1 gap-3"><span>{s.name}</span><span className={s.ok ? "text-up" : "text-down"}>{t(s.ok ? "src_ok" : "src_bad")}</span></li>)}</ul></section>
    {!d?.items.length ? <p className="panel p-10 text-center text-dim">{t("news_wait")}</p> : <div className="panel px-5">{d.items.map((n) => <article key={n.id} className="border-t border-line first:border-0 py-3">
      <a href={/^https?:/.test(n.url) ? n.url : undefined} target="_blank" rel="noreferrer noopener" className="font-medium hover:underline block" dir="auto">{n.title}</a>
      <p className="flex flex-wrap gap-x-4 text-dim"><span>{n.source}{n.official && ` · ${t("official")}`}</span><span className="num">{when(n.at)}</span><span>{t("trust")} <span className="num">{Math.round(n.trust * 100)}%</span></span>
        {n.tags.length > 0 && <span className="text-ink">{n.tags.map((x) => (x === "*" ? t("market_wide") : x)).join(", ")}</span>}
        <span className={n.score > 0 ? "text-up" : n.score < 0 ? "text-down" : ""}>{n.score > 0 ? t("d_LONG") : n.score < 0 ? t("d_SHORT") : "–"}</span></p></article>)}</div>}</>;
}
