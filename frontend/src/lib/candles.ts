// Candlestick chart: uPlot draws the SMA and Bollinger lines, and a draw hook paints
// each candle's wick (high-low) and body (open-close), green when it closed up.

import uPlot, { type Options } from "uplot";
import "uplot/dist/uPlot.min.css";
import type { Candle } from "../api";

const MIN_HEIGHT = 160;

/** Y range spanning every wick, padded 5% of the span (or ±1 when flat). */
export function priceRange(lows: (number | null)[], highs: (number | null)[]): [number, number] {
  const lo = Math.min(...lows.filter((v): v is number => v !== null));
  const hi = Math.max(...highs.filter((v): v is number => v !== null));
  const pad = hi > lo ? (hi - lo) * 0.05 : 1;
  return [lo - pad, hi + pad];
}

export class CandleChart {
  private plot: uPlot;
  private host: HTMLElement;
  private rows: Candle[] = [];
  private resizer: ResizeObserver;
  private redraw = () => this.plot.redraw();

  constructor(host: HTMLElement) {
    this.host = host;
    const line = (color: string, dash?: number[]) => ({ stroke: color, width: 1.2, dash, points: { show: false } });
    const opts: Options = {
      width: 1,
      height: 1,
      cursor: { show: false },
      legend: { show: false },
      scales: {
        x: { time: true },
        y: { range: () => (this.rows.length ? priceRange(this.rows.map((r) => r.low), this.rows.map((r) => r.high)) : [0, 1]) },
      },
      axes: [
        { stroke: () => cssVar("--fg-muted"), grid: { stroke: () => cssVar("--grid") } },
        { stroke: () => cssVar("--fg-muted"), grid: { stroke: () => cssVar("--grid") }, size: 60 },
      ],
      series: [
        {},
        line("#4c8dff"), // SMA 20
        line("#f5a524"), // SMA 50
        line("rgba(160,160,180,0.6)", [4, 4]), // Bollinger upper
        line("rgba(160,160,180,0.6)", [4, 4]), // Bollinger lower
      ],
      hooks: { draw: [(u) => this.drawCandles(u)] },
    };
    this.plot = new uPlot(opts, [[], [], [], [], []], host);
    requestAnimationFrame(() => requestAnimationFrame(() => this.syncSize()));
    this.resizer = new ResizeObserver(() => this.syncSize());
    this.resizer.observe(host);
    window.addEventListener("themechange", this.redraw);
  }

  update(rows: Candle[]): void {
    this.rows = rows;
    this.plot.setData([
      rows.map((r) => r.t),
      rows.map((r) => r.sma20),
      rows.map((r) => r.sma50),
      rows.map((r) => r.bb_upper),
      rows.map((r) => r.bb_lower),
    ]);
  }

  destroy(): void {
    this.resizer.disconnect();
    window.removeEventListener("themechange", this.redraw);
    this.plot.destroy();
  }

  private drawCandles(u: uPlot): void {
    const { ctx } = u;
    const width = this.rows.length > 1 ? Math.max(1, (u.bbox.width / this.rows.length) * 0.6) : 6;
    ctx.save();
    for (const r of this.rows) {
      const x = u.valToPos(r.t, "x", true);
      const [open, close, high, low] = [r.open, r.close, r.high, r.low].map((v) => u.valToPos(v, "y", true));
      ctx.strokeStyle = ctx.fillStyle = cssVar(r.close >= r.open ? "--trend-up" : "--trend-down");
      ctx.beginPath();
      ctx.moveTo(x, high);
      ctx.lineTo(x, low);
      ctx.stroke();
      ctx.fillRect(x - width / 2, Math.min(open, close), width, Math.max(1, Math.abs(close - open)));
    }
    ctx.restore();
  }

  private syncSize(): void {
    const rect = this.host.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    this.plot.setSize({ width: Math.floor(rect.width), height: Math.max(MIN_HEIGHT, Math.floor(rect.height)) });
  }
}

function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#8a93a1";
}
