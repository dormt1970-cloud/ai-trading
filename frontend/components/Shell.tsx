"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useT } from "@/lib/i18n";
import { send, useLive } from "@/lib/live";
import { LoginPage } from "./Login";

const NAV = [["/", "dashboard"], ["/market", "market"], ["/positions", "positions"], ["/news", "news"], ["/history", "history"], ["/settings", "settings"]] as const;
const DOT = { live: "bg-up", stale: "bg-warn", connecting: "bg-warn", down: "bg-down" };

export function Shell({ children }: { children: ReactNode }) {
  const { t, toggle } = useT();
  const { data, online, admin, checkAdmin } = useLive();
  const path = usePathname();
  if (admin === null) return <p className="text-dim py-40 text-center">{t("loading")}</p>;
  if (!admin) return <LoginPage />;
  const nav = NAV.filter(([href]) => !(data?.browser && href === "/news"));
  const state = online ? data?.feed.state ?? "connecting" : "down";
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[208px_minmax(0,1fr)]">
      <nav className="hidden lg:block border-e border-line p-4 sticky top-0 h-dvh">
        <p className="text-lg font-semibold px-3 mb-6">AI Trading</p>
        {nav.map(([href, k]) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined} className={`flex items-center min-h-11 px-3 rounded-lg ${path === href ? "bg-raise text-ink font-medium" : "text-dim hover:text-ink"}`}>{t(k)}</Link>
        ))}
      </nav>
      <div className="min-w-0 pb-24 lg:pb-8">
        {data?.browser && <p className="bg-raise text-center px-4 py-2">{t("browser_only")}</p>}
        {data?.simulated_feed && <p role="alert" className="bg-warn text-bg font-semibold text-center px-4 py-2">{t("simulated")}</p>}
        {!online && <p role="alert" className="bg-down text-bg font-semibold text-center px-4 py-2">{t("lost")}</p>}
        <header className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 lg:px-6 py-3 border-b border-line">
          <span className="rounded-md bg-ice text-bg font-semibold px-2.5 py-0.5">{t("demo")}</span>
          <span className="flex items-center gap-2 text-dim"><i className={`size-2.5 rounded-full ${DOT[state]}`} />{state === "live" && data?.source ? `${data.source} ${t("live_word")}` : t(state === "live" && data?.simulated_feed ? "feed_test" : `feed_${state}`)}{state === "live" && data?.feed.lag_ms != null && <span className="num">{data.feed.lag_ms} ms</span>}</span>
          <span className="ms-auto flex gap-2">
            <button className="btn" onClick={toggle}>{t("lang")}</button>
            {!data?.browser && <button className="btn" onClick={async () => { await send("/api/auth/logout", "POST"); await checkAdmin(); }}>{t("logout")}</button>}
          </span>
          {data?.feed.error && state !== "live" && <p className="basis-full text-down num text-start">{data.feed.error}</p>}
        </header>
        <main className="p-4 lg:p-6 max-w-[1500px]">{data ? children : <p className="text-dim py-20 text-center">{t("loading")}</p>}</main>
      </div>
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-10 bg-panel border-t border-line grid grid-flow-col auto-cols-fr pb-[env(safe-area-inset-bottom)]">
        {nav.map(([href, k]) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined} className={`flex items-center justify-center min-h-14 text-[12px] ${path === href ? "text-ice font-semibold shadow-[inset_0_2px_0_var(--color-ice)]" : "text-dim"}`}>{t(`short_${k}`)}</Link>
        ))}
      </nav>
    </div>
  );
}
