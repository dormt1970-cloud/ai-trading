import { useEffect } from "react";
import { createRoot } from "react-dom/client";
import Home from "@/app/page";
import History from "@/app/history/page";
import Market from "@/app/market/page";
import Positions from "@/app/positions/page";
import Settings from "@/app/settings/page";
import { Shell } from "@/components/Shell";
import { LangProvider } from "@/lib/i18n";
import { LiveProvider } from "@/lib/live";
import { usePathname } from "./nav";

// The screens are the server version's. Here a worker in this page answers instead of a server.
declare const VERSION: string;
const KEY = "ai-trading-page-1", read = () => { try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; } };
try { if (!localStorage.getItem("lang")) localStorage.setItem("lang", "he"); } catch {}
const boot = document.getElementById("boot")!, real = window.fetch.bind(window);
const STEPS = ["", "מוריד את מנוע הבוט (בפעם הראשונה כ-10MB)…", "מפעיל את המנועים…", "קורא מחירים אמיתיים מהבורסה וסורק את השוק. זה לוקח עד דקה…"];

function run() {
  const worker = new Worker(`worker.js?v=${VERSION}&${location.search.slice(1)}`, { type: "module" });
  const open = new Map<number, (v: string) => void>();
  let n = 0, source = "", push: ((s: string) => void) | null = null, shown = false;
  const ask = (path: string, body?: string) => new Promise<string>((done) => { open.set(++n, done); worker.postMessage({ type: "ask", id: n, path, body }); });
  worker.onerror = (e) => { boot.hidden = false; boot.textContent = "הבוט לא נטען: " + e.message; };
  worker.onmessage = ({ data }) => {
    if (data.type === "overview") {
      const o = JSON.parse(data.value);
      if (!shown && !o.markets.length) { if (o.feed.error) boot.textContent = "אין מחירים. " + o.feed.error; return; }
      if (!shown) { shown = true; boot.hidden = true; show(); }
      push?.(JSON.stringify({ ...o, source }));
    } else if (data.type === "answer") { open.get(data.id)?.(data.value); open.delete(data.id); }
    else if (data.type === "save") { try { localStorage.setItem(KEY, data.value); } catch {} }
    else if (data.type === "source") source = data.value;
    else if (data.type === "step") boot.textContent = STEPS[data.value];
    else if (data.type === "fatal") boot.textContent = "הבוט לא נטען: " + data.value;
  };
  window.fetch = async (input, init) => {
    const u = String(input);
    if (!u.startsWith("/api/")) return real(input, init);
    if (u === "/api/auth/me") return new Response('{"admin":true}');
    const { status, body } = JSON.parse(await ask(u.slice(5), init?.body ? String(init.body) : undefined));
    return new Response(JSON.stringify(body), { status });
  };
  class Pipe { onmessage: ((e: { data: string }) => void) | null = null; onclose: (() => void) | null = null; constructor() { push = (s) => this.onmessage?.({ data: s }); } close() { push = null; } }
  (window as unknown as { WebSocket: unknown }).WebSocket = Pipe;
  worker.postMessage({ type: "start", saved: read() });
  // Phones stop hidden pages. On return the prices reconnect, and missed candles are checked.
  let lock: WakeLockSentinel | null = null;
  const awake = async () => { try { if (document.visibilityState === "visible" && (!lock || lock.released)) lock = await navigator.wakeLock?.request("screen"); } catch {} };
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { worker.postMessage({ type: "wake" }); void awake(); } });
  document.addEventListener("click", awake);
  void awake();
}

const PAGES: Record<string, () => React.ReactNode> = { "/": Home, "/market": Market, "/positions": Positions, "/history": History, "/settings": Settings };
function App() {
  const path = usePathname(), Page = PAGES[path] ?? Home;
  useEffect(() => { scrollTo(0, 0); }, [path]);
  return <Shell><Page key={path} /></Shell>;
}
const show = () => createRoot(document.getElementById("root")!).render(<LangProvider><LiveProvider><App /></LiveProvider></LangProvider>);

// Two open tabs would trade on the same saved account, so only one may run.
if (navigator.locks) void navigator.locks.request("ai-trading-bot", { ifAvailable: true }, (l) => { if (!l) { boot.textContent = "הבוט כבר פתוח בלשונית אחרת. סגור אותה ורענן."; return; } run(); return new Promise(() => {}); });
else run();
