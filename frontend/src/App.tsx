import { Fragment, useEffect, useState } from "react";
import { getTraders, type TraderInfo } from "./api";
import { CandlePanel } from "./components/CandlePanel";
import { OrderForm } from "./components/OrderForm";
import { Sidebar } from "./components/Sidebar";
import { TraderPanel } from "./components/TraderPanel";
import { useLiveSnapshot } from "./hooks/useLiveSnapshot";
import { computeReturns } from "./lib/returns";

export function App() {
  const [traders, setTraders] = useState<TraderInfo[]>([]);
  const [symbol, setSymbol] = useState("AAPL");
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
      <Sidebar returns={computeReturns(details)} />
      <main className="panels">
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
