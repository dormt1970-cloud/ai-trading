"use client";
import { CandlestickSeries, createChart, createSeriesMarkers, HistogramSeries, type IChartApi, type IPriceLine, type ISeriesApi, type ISeriesMarkersPluginApi, type Time, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { useT, type Key } from "@/lib/i18n";
import { decimals, type EngineName, type Market } from "@/lib/live";

type Candle = { time: UTCTimestamp; open: number; high: number; low: number; close: number; volume: number };
const STEPS = { "5": ["5m", 300], "15": ["15m", 900], "60": ["1h", 3600], "240": ["4h", 14400], D: ["1D", 86400] } as const;

const HOME = { wyckoff: "60", swing: "15", news: "15" } as const;

/** `engine` draws what that engine found, on the timeframe where it found it. */
export function Chart({ m, engine }: { m: Market; engine?: EngineName }) {
  const { t } = useT();
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi>(null), series = useRef<ISeriesApi<"Candlestick">>(null), vol = useRef<ISeriesApi<"Histogram">>(null), bar = useRef<Candle>(null), marks = useRef<ISeriesMarkersPluginApi<Time>>(null);
  const [loaded, setLoaded] = useState("");
  const [iv, setIv] = useState<keyof typeof STEPS>(engine ? HOME[engine] : "15");
  const [err, setErr] = useState(false);

  useEffect(() => {
    const c = createChart(el.current!, {
      autoSize: true, layout: { background: { color: "transparent" }, textColor: "#a3a9b0", fontFamily: "IBM Plex Sans, sans-serif", fontSize: 12 },
      grid: { vertLines: { visible: false }, horzLines: { color: "#24272b" } }, rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false, timeVisible: true },
      localization: { locale: "en-GB", timeFormatter: (x: number) => new Date(x * 1000).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" }) },
    });
    series.current = c.addSeries(CandlestickSeries, { upColor: "#35c993", downColor: "#ff6f69", wickUpColor: "#35c993", wickDownColor: "#ff6f69", borderVisible: false });
    marks.current = createSeriesMarkers(series.current, []);
    vol.current = c.addSeries(HistogramSeries, { priceScaleId: "", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    vol.current.priceScale().applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
    chart.current = c;
    return () => { c.remove(); chart.current = null; series.current = null; };
  }, []);

  useEffect(() => {
    let over = false, first = true;
    bar.current = null;
    series.current?.applyOptions({ priceFormat: { type: "price", precision: decimals(m.tick), minMove: Number(m.tick) } });
    const load = async () => {
      try {
        const r = await fetch(`/api/klines?symbol=${m.symbol}&interval=${iv}`);
        if (!r.ok) throw new Error();
        const rows: Candle[] = await r.json();
        if (over || !series.current) return;
        series.current.setData(rows);
        vol.current!.setData(rows.map((c) => ({ time: c.time, value: c.volume, color: c.close >= c.open ? "#35c99344" : "#ff6f6944" })));
        bar.current = rows.at(-1) ?? null;
        if (first) { chart.current!.timeScale().setVisibleLogicalRange({ from: rows.length - 110, to: rows.length + 4 }); first = false; }
        setErr(false);
        setLoaded(`${m.symbol} ${iv}`);
      } catch { if (!over) setErr(true); }
    };
    void load();
    const id = setInterval(load, 15000);
    return () => { over = true; clearInterval(id); };
  }, [m.symbol, m.tick, iv]);

  // Between downloads, the live price moves the last candle.
  useEffect(() => {
    const b = bar.current;
    if (!b || !m.last) return;
    const start = (Math.floor(Date.now() / 1000 / STEPS[iv][1]) * STEPS[iv][1]) as UTCTimestamp;
    if (start < b.time) return;
    bar.current = start > b.time ? { time: start, open: b.close, high: Math.max(b.close, m.last), low: Math.min(b.close, m.last), close: m.last, volume: 0 } : { ...b, close: m.last, high: Math.max(b.high, m.last), low: Math.min(b.low, m.last) };
    series.current?.update(bar.current);
  }, [m.last, iv]);

  const drawKey = JSON.stringify(engine === "wyckoff" ? [m.wyckoff?.side, m.wyckoff?.support, m.wyckoff?.resistance, m.wyckoff?.invalidation, m.wyckoff?.events] : engine === "swing" ? [m.swing?.level, m.swing?.target] : null);
  useEffect(() => {
    const s = series.current;
    if (!s || !marks.current || !engine || engine === "news") return;
    const show = iv === HOME[engine] && loaded === `${m.symbol} ${iv}`, w = m.wyckoff;
    const lines: IPriceLine[] = [];
    const line = (price: number | null | undefined, color: string, title: string) => { if (show && price != null) lines.push(s.createPriceLine({ price, color, title, lineWidth: 1, lineStyle: 2, axisLabelVisible: false })); };
    if (engine === "swing") { line(m.swing?.level, "#9bd3f5", t("level")); line(m.swing?.target, "#f2c14e", t("target")); }
    else { line(w?.resistance, "#9bd3f5", t("resistance")); line(w?.support, "#9bd3f5", t("support")); line(w?.invalidation, "#f2c14e", "X"); }
    const long = w?.side === "LONG";
    marks.current.setMarkers(!show || engine === "swing" || !w ? [] : w.events.map((e) => ({ time: e.time as UTCTimestamp, position: (e.kind === "strength") === long ? "aboveBar" as const : "belowBar" as const, shape: "circle" as const, color: "#f1f2f0", text: t((e.kind === "retest" ? "e_retest" : `e_${e.kind}_${w.side}`) as Key) })));
    return () => { if (series.current) lines.forEach((x) => s.removePriceLine(x)); };
  }, [drawKey, engine, iv, loaded, m.symbol, t]); // eslint-disable-line react-hooks/exhaustive-deps

  return <div>
    <div className="flex gap-1 mb-2" role="group" aria-label={t("chart")} dir="ltr">
      {Object.entries(STEPS).map(([k, [label]]) => <button key={k} aria-pressed={iv === k} onClick={() => setIv(k as typeof iv)} className={`min-h-11 px-3 rounded-lg cursor-pointer ${iv === k ? "bg-raise font-semibold" : "text-dim hover:text-ink"}`}>{label}</button>)}
    </div>
    <div ref={el} dir="ltr" className="h-[320px] lg:h-[440px]" />
    {err && <p role="alert" className="text-warn mt-2">{t("chart_err")}</p>}
  </div>;
}
