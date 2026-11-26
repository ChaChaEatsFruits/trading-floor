import { useState } from "react";
import type { Stats, TraderInfo } from "../api";
import { sortRows, type Direction } from "../lib/leaderboard";

type Row = Stats & { name: string; kind: TraderInfo["kind"] };
type Column = { key: keyof Row; label: string; format: (v: Row[keyof Row]) => string };

const pct = (v: unknown) => (v === null ? "—" : `${(v as number).toFixed(1)}%`);
const money = (v: unknown) => (v === null ? "—" : `${(v as number) >= 0 ? "+" : "-"}$${Math.abs(v as number).toFixed(0)}`);

const COLUMNS: Column[] = [
  { key: "name", label: "Trader", format: (v) => String(v) },
  { key: "return_pct", label: "Return", format: pct },
  { key: "max_drawdown_pct", label: "Max drawdown", format: pct },
  { key: "volatility_pct", label: "Volatility", format: pct },
  { key: "trades", label: "Trades", format: (v) => String(v) },
  { key: "win_rate_pct", label: "Win rate", format: pct },
  { key: "best_trade", label: "Best trade", format: money },
  { key: "worst_trade", label: "Worst trade", format: money },
];

// Leaderboard of every trader's performance; click a header to sort by it.
export function AnalyticsTable({ traders, stats }: { traders: TraderInfo[]; stats: Record<string, Stats> }) {
  const [sortKey, setSortKey] = useState<keyof Row>("return_pct");
  const [dir, setDir] = useState<Direction>("desc");

  const rows: Row[] = traders.filter((t) => stats[t.name]).map((t) => ({ ...stats[t.name], name: t.name, kind: t.kind }));

  function sortBy(key: keyof Row) {
    if (key === sortKey) setDir(dir === "asc" ? "desc" : "asc");
    else {
      setSortKey(key);
      setDir(key === "name" || key === "max_drawdown_pct" || key === "volatility_pct" ? "asc" : "desc");
    }
  }

  return (
    <section className="panel analytics" data-kind="analytics">
      <header className="candle-head">
        <span className="panel-name">Leaderboard</span>
        <span className="candle-stats">Returns from $10,000; drawdown and volatility from each account's value history</span>
      </header>
      <table className="analytics-table">
        <thead>
          <tr>
            {COLUMNS.map((c) => (
              <th key={c.key} aria-sort={c.key === sortKey ? (dir === "asc" ? "ascending" : "descending") : "none"}>
                <button type="button" onClick={() => sortBy(c.key)}>
                  {c.label}
                  {c.key === sortKey ? (dir === "asc" ? " ▲" : " ▼") : ""}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortRows(rows, sortKey, dir).map((r) => (
            <tr key={r.name} data-kind={r.kind}>
              {COLUMNS.map((c) => (
                <td key={c.key} data-trend={c.key === "return_pct" ? ((r.return_pct as number) >= 0 ? "up" : "down") : undefined}>
                  {c.format(r[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
