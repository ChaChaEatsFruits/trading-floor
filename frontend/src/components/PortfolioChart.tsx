import { useEffect, useRef } from "react";
import { PortfolioChart as Chart } from "../lib/chart";
import type { ChartPoint } from "../lib/state";

// React shell around the uPlot wrapper: create on mount, feed points, destroy on unmount.
export function PortfolioChart({ points }: { points: ChartPoint[] }) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<Chart | null>(null);

  useEffect(() => {
    chart.current = new Chart(host.current!);
    return () => {
      chart.current?.destroy();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    chart.current?.update(points);
  }, [points]);

  return <div className="panel-chart" ref={host} />;
}
