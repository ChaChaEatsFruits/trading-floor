import { useEffect, useRef } from "react";
import type { Holding } from "../api";
import { formatShortMoney } from "../lib/format";

const FLASH_MS = 600;

// Holdings heatmap: one tile per symbol, size by market value, colour by unrealised profit.
// Tiles flash green or red when a symbol's price ticks up or down.
export function Heatmap({ holdings, onSelect }: { holdings: Holding[]; onSelect?: (symbol: string) => void }) {
  const tiles = useRef(new Map<string, HTMLDivElement>());
  const previous = useRef<Record<string, number>>({});

  useEffect(() => {
    for (const h of holdings) {
      const before = previous.current[h.symbol];
      const tile = tiles.current.get(h.symbol);
      if (tile && before !== undefined && before !== h.price) flash(tile, h.price > before ? "up" : "down");
    }
    previous.current = Object.fromEntries(holdings.map((h) => [h.symbol, h.price]));
  }, [holdings]);

  const total = holdings.reduce((sum, h) => sum + h.market_value, 0);

  return (
    <div className="panel-heatmap heatmap" data-empty={holdings.length === 0 ? "true" : undefined}>
      {holdings.map((h) => (
        <div
          key={h.symbol}
          className="heatmap-tile"
          data-pnl={h.unrealized_pnl >= 0 ? "up" : "down"}
          style={{ flexGrow: Math.max(0.05, total > 0 ? h.market_value / total : 1 / holdings.length) }}
          ref={(el) => {
            if (el) tiles.current.set(h.symbol, el);
            else tiles.current.delete(h.symbol);
          }}
          onClick={() => onSelect?.(h.symbol)}
          title={onSelect ? `Show ${h.symbol} candles` : undefined}
        >
          <span className="heatmap-ticker">{h.symbol}</span>
          <span className="heatmap-value">{formatShortMoney(h.market_value)}</span>
        </div>
      ))}
    </div>
  );
}

function flash(tile: HTMLElement, dir: "up" | "down"): void {
  tile.classList.remove("flash-up", "flash-down");
  void tile.offsetWidth; // force reflow so the animation restarts when the direction repeats
  tile.classList.add(dir === "up" ? "flash-up" : "flash-down");
  setTimeout(() => tile.classList.remove("flash-up", "flash-down"), FLASH_MS);
}
