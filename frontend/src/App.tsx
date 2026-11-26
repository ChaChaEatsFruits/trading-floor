import { Fragment, useEffect, useState } from "react";
import { getTraders, type TraderInfo } from "./api";
import type { FiredAlert } from "./api";
import { Alerts } from "./components/Alerts";
import { AnalyticsTable } from "./components/AnalyticsTable";
import { CandlePanel } from "./components/CandlePanel";
import { OrderForm } from "./components/OrderForm";
import { Sidebar } from "./components/Sidebar";
import { TraderPanel } from "./components/TraderPanel";
import { useLiveSnapshot } from "./hooks/useLiveSnapshot";
import { computeReturns } from "./lib/returns";

const NO_ALERTS: FiredAlert[] = [];

export function App() {
  const [traders, setTraders] = useState<TraderInfo[]>([]);
  const [symbol, setSymbol] = useState("AAPL");
  const [view, setView] = useState<"floor" | "leaderboard">("floor");
  const snapshot = useLiveSnapshot();
  const live = snapshot?.traders;

  useEffect(() => {
    getTraders().then(setTraders).catch((err) => console.error("startup failed", err));
  }, []);

  const details = traders.map((t) => live?.[t.name]?.detail).filter((d) => d !== undefined);
  const values = details.map((d) => d.portfolio_value);
  const best = Math.max(...values);
  // Only crown a single clear leader; a tie (e.g. before any trading) highlights nobody.
  const leader = values.filter((v) => v === best).length === 1 ? details.find((d) => d.portfolio_value === best)?.name : undefined;

  return (
    <>
      <Sidebar returns={computeReturns(details)}>
        <div className="view-toggle" role="group" aria-label="View">
          <button type="button" aria-pressed={view === "floor"} onClick={() => setView("floor")}>
            Floor
          </button>
          <button type="button" aria-pressed={view === "leaderboard"} onClick={() => setView("leaderboard")}>
            Leaderboard
          </button>
        </div>
        <Alerts traders={traders} fired={snapshot?.alerts ?? NO_ALERTS} />
      </Sidebar>
      {/* The floor stays mounted while hidden, so charts keep the history they've drawn. */}
      <main className="panels leaderboard" hidden={view !== "leaderboard"}>
        <AnalyticsTable traders={traders} stats={snapshot?.analytics ?? {}} />
      </main>
      <main className="panels" hidden={view !== "floor"}>
        {traders.map((t) => (
          <Fragment key={t.name}>
            <TraderPanel
              info={t}
              detail={live?.[t.name]?.detail ?? null}
              logs={live?.[t.name]?.logs ?? []}
              leader={t.name === leader}
              onSelectSymbol={setSymbol}
            >
              {t.kind === "human" && <OrderForm symbol={symbol} onSymbolChange={setSymbol} />}
            </TraderPanel>
            {/* Candles sit beside your panel, so the ticket and the chart share the first row. */}
            {t.kind === "human" && <CandlePanel symbol={symbol} />}
          </Fragment>
        ))}
      </main>
    </>
  );
}
