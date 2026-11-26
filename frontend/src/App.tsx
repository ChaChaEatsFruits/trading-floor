import { useEffect, useState } from "react";
import { getTraders, type TraderInfo } from "./api";
import { Sidebar } from "./components/Sidebar";
import { TraderPanel } from "./components/TraderPanel";
import { useLiveSnapshot } from "./hooks/useLiveSnapshot";
import { computeReturns } from "./lib/returns";

export function App() {
  const [traders, setTraders] = useState<TraderInfo[]>([]);
  const snapshot = useLiveSnapshot();

  useEffect(() => {
    getTraders().then(setTraders).catch((err) => console.error("startup failed", err));
  }, []);

  const details = traders.map((t) => snapshot?.[t.name]?.detail).filter((d) => d !== undefined);
  const values = details.map((d) => d.portfolio_value);
  const best = Math.max(...values);
  // Only crown a single clear leader; a tie (e.g. before any trading) highlights nobody.
  const leader = values.filter((v) => v === best).length === 1 ? details.find((d) => d.portfolio_value === best)?.name : undefined;

  return (
    <>
      <Sidebar returns={computeReturns(details)} />
      <main className="panels">
        {traders.map((t) => (
          <TraderPanel
            key={t.name}
            info={t}
            detail={snapshot?.[t.name]?.detail ?? null}
            logs={snapshot?.[t.name]?.logs ?? []}
            leader={t.name === leader}
          />
        ))}
      </main>
    </>
  );
}
