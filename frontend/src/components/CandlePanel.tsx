import { useEffect, useRef, useState } from "react";
import { getCandles, type Candle, type Interval } from "../api";
import { CandleChart } from "../lib/candles";
import { normaliseSymbol, validateOrder } from "../lib/order";

const REFRESH_MS = 60_000;

// Candles for the symbol in your order ticket (or a clicked heatmap tile), with the same
// SMA 20/50 and Bollinger bands the Quant bot trades on.
export function CandlePanel({ symbol }: { symbol: string }) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<CandleChart | null>(null);
  const [interval, setChartInterval] = useState<Interval>("1h");
  const [last, setLast] = useState<Candle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ticker = normaliseSymbol(symbol);
  const valid = validateOrder(ticker, 1) === null;

  useEffect(() => {
    chart.current = new CandleChart(host.current!);
    return () => {
      chart.current?.destroy();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    if (!valid) return;
    let cancelled = false;
    const load = () =>
      getCandles(ticker, interval)
        .then((rows) => {
          if (cancelled) return;
          chart.current?.update(rows);
          setLast(rows.length ? rows[rows.length - 1] : null);
          setError(null);
        })
        .catch((err) => {
          if (!cancelled) setError((err as Error).message);
        });
    load();
    const timer = window.setInterval(load, REFRESH_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [ticker, interval, valid]);

  return (
    <section className="panel" data-kind="candles">
      <header className="candle-head">
        <span className="panel-name">{valid ? ticker : "—"}</span>
        <div className="order-side" role="group" aria-label="Interval">
          {(["5m", "1h", "1d"] as const).map((i) => (
            <button type="button" key={i} aria-pressed={interval === i} onClick={() => setChartInterval(i)}>
              {i}
            </button>
          ))}
        </div>
        <span className="candle-stats">
          {error ??
            (last
              ? `close $${last.close.toFixed(2)} · SMA20 ${fmt(last.sma20)} · SMA50 ${fmt(last.sma50)} · RSI ${last.rsi14 === null ? "—" : last.rsi14.toFixed(0)}`
              : "Loading candles…")}
        </span>
      </header>
      <div className="candle-chart" ref={host} />
    </section>
  );
}

function fmt(v: number | null): string {
  return v === null ? "—" : `$${v.toFixed(2)}`;
}
