import { useRef, useState, type ReactNode } from "react";
import type { LogRow, TraderDetail, TraderInfo } from "../api";
import { formatMoney, formatPnl } from "../lib/format";
import { TraderState } from "../lib/state";
import { ActivityLog } from "./ActivityLog";
import { Heatmap } from "./Heatmap";
import { PortfolioChart } from "./PortfolioChart";
import { Transactions } from "./Transactions";

interface Props {
  info: TraderInfo;
  detail: TraderDetail | null;
  logs: LogRow[];
  leader: boolean;
  onSelectSymbol?: (symbol: string) => void;
  children?: ReactNode; // extra controls, e.g. the order form on your own panel
}

// One trader's quadrant: header with value and profit, chart, heatmap, log and trades.
export function TraderPanel({ info, detail, logs, leader, onSelectSymbol, children }: Props) {
  const [state] = useState(() => new TraderState(info));
  const recorded = useRef<TraderDetail | null>(null);
  // Grow the chart once per new detail (identity changes only when the stream pushes).
  if (detail && detail !== recorded.current) {
    state.recordDetail(detail);
    recorded.current = detail;
  }

  const trend = detail ? (detail.pnl >= 0 ? "up" : "down") : "flat";
  const strategy =
    info.kind === "human"
      ? "Your account: trade against the agents"
      : info.kind === "algo"
        ? "Rules, no LLM: buy when SMA20 crosses above SMA50 unless RSI > 70; sell on the opposite cross unless RSI < 30"
        : (detail?.strategy.trim() ?? "");

  return (
    <section className="panel" data-kind={info.kind} data-leader={leader ? "true" : undefined}>
      <header className="panel-head">
        <span className="panel-name">{info.name}</span>
        <span className="panel-sub">
          {info.model_name} · {info.lastname}
        </span>
        <span className="panel-value" data-trend={trend}>
          {detail ? formatMoney(detail.portfolio_value) : "$0"}
        </span>
        <span className="panel-pnl" data-trend={trend}>
          {detail ? formatPnl(detail.pnl) : ""}
        </span>
        <span className={`panel-strategy${strategy ? "" : " empty"}`} title={strategy}>
          {strategy || "No strategy set yet"}
        </span>
      </header>
      {children}
      <PortfolioChart points={[...state.chart]} />
      <Heatmap holdings={detail?.holdings ?? []} onSelect={onSelectSymbol} />
      <div className="panel-bottom">
        <div className="panel-col">
          <span className="panel-col-label">Activity</span>
          <ActivityLog rows={logs} />
        </div>
        <div className="panel-col">
          <span className="panel-col-label">Recent trades</span>
          <Transactions transactions={detail?.transactions ?? []} />
        </div>
      </div>
    </section>
  );
}
